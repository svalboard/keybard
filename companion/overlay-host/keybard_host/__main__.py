"""Tray-only host; all overlay pixels and controls belong to Keybard's web build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import subprocess
import tempfile
import threading
import time

# Windows: Chromium's GPU path updated the transparent overlay window with partial frames,
# so keys could stay lit or patches go blank until the next change. Software rendering hands
# the window whole frames, and the overlay is small enough that it costs nothing noticeable.
# Must be set before Qt WebEngine starts.
# The last three give WebGL a context, so the overlay draws the pointing devices with the
# same renderer as Keybard; without them WebGL has none under --disable-gpu and only the flat
# stand-in ball is drawn. With them, Qt 6.11 on Windows still runs WebGL on the GPU (ANGLE,
# Direct3D 11), with SwiftShader as the fallback; only compositing stays in software. The
# renderer copies its pixels out with a readback there, since drawImage from WebGL into a
# software canvas took 50-110 ms a frame (see src/components/pointing-viz/webgl/renderer.ts).
# Full GPU compositing measured 60 fps too, but brought back keys left lit (2 in 100 rapid
# taps), so it stays off. The overlay shows only the Host's own Keybard build, which is what
# makes the "unsafe" flag acceptable.
WINDOWS_CHROMIUM_FLAGS = ('--disable-gpu', '--disable-gpu-compositing',
                          '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader')
# Linux: the GPU compositor (Vulkan through the system driver) paints the transparent
# page into an opaque surface, so the window loses its per-pixel alpha and shows as a
# tinted slab. Measured on Hyprland: with full GPU compositing the whole overlay region
# reads as one solid color; with compositing off the background matches the desktop
# pixel for pixel. Only the compositor is disabled, so WebGL keeps the GPU and the
# pointing devices stay smooth. On a machine with no usable GPU the ball may not render:
# add --disable-gpu --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader
# to QTWEBENGINE_CHROMIUM_FLAGS to force the all-software recipe.
LINUX_CHROMIUM_FLAGS = ('--disable-gpu-compositing',)

def merge_chromium_flags(flags):
    """Add the overlay's rendering flags to QTWEBENGINE_CHROMIUM_FLAGS, keeping a value
    already in the environment. Must run before Qt WebEngine starts."""
    existing = os.environ.get('QTWEBENGINE_CHROMIUM_FLAGS', '').split()
    os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = ' '.join(existing + [f for f in flags if f not in existing])

if sys.platform == 'win32':
    merge_chromium_flags(WINDOWS_CHROMIUM_FLAGS)
elif sys.platform.startswith('linux'):
    merge_chromium_flags(LINUX_CHROMIUM_FLAGS)

from PySide6.QtCore import Qt, QTimer, QUrl, Signal, QObject, QStandardPaths, QLockFile, QSize, QPoint, QPointF, QRectF
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget, QToolButton, QHBoxLayout
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings, QWebEngineScript
from .device.protocol import candidates, hid_backend
from .device.worker import DeviceWorker, moving
from .boards import Board, Follower, composite, device_keys, kinds, lent_sides, motion_used
from .state import BALL_NAMES, DEFAULT_BALL, DEFAULTS, EFFECTS, PRESETS, HostState, serialize_profile
from .host_pointing import demo_motion
from .colors import ColorsPanel
from .modifiers import ModifierReader, MODIFIER_NOTE
from .keyboard_layout import ForegroundHook, LayoutReader
from .foreground import app_key, foreground_window
from .address_bar import TimedReader, is_browser
from .site_rules import PENDING, SiteWatcher, choose_id
from .server import REMOTE_ORIGINS, load_paranoid_page, make_server, web_base_problem
from .build import build_info, build_label
from .handoff import hand_off, REFUSED
from .browser import open_contained
from .macos import float_window, hide_dock_icon, is_mac
from . import backdrop, ontop
from .log import log, set_file as set_log_file


class Bridge(QObject):
    command = Signal(object)


class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return url.scheme() in ('http', 'about') and (url.scheme() == 'about' or (url.host() == '127.0.0.1' and url.port() == self.parent().host_port))

    logged = None

    def javaScriptConsoleMessage(self, level, message, line, source):
        """The overlay page's warnings and errors go to the Host's log (log.py); the same one
        repeated within 10 s is logged once."""
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel: return
        now = time.monotonic()
        if self.logged and self.logged[0] == message and now - self.logged[1] < 10: return
        self.logged = (message, now)
        kind = 'error' if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel else 'warning'
        log(f'overlay page {kind}: {message[:300]} ({QUrl(source).path() or "page"}:{line})')


def prepare_overlay_window(widget, platform=None):
    # macOS hides tool windows while their app isn't the active one, and the Host never is.
    if is_mac(platform): widget.setAttribute(Qt.WA_MacAlwaysShowToolWindow)


def overlay_flags(platform=None):
    flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    # Linux: ask for click-through before the first show. Adding it to a shown X11 window
    # unmaps and maps it again, and the window manager then drops its stay-on-top state.
    if (platform or sys.platform).startswith('linux'): flags |= Qt.WindowTransparentForInput
    return flags


class Surface(QWebEngineView):
    geometry_changed = Signal()

    def showEvent(self, event):
        super().showEvent(event)
        float_window(self)

    def moveEvent(self, event):
        super().moveEvent(event)
        self.geometry_changed.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.geometry_changed.emit()

    def __init__(self, port):
        super().__init__()
        self.host_port = port
        self.setWindowTitle('Keybard · Overlay')
        self.setWindowFlags(overlay_flags())
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        prepare_overlay_window(self)
        self.setStyleSheet('background:transparent')
        page = LocalPage(self)
        self.setPage(page)
        # A renderer that crashed or was killed leaves the overlay empty for good: load it again.
        page.renderProcessTerminated.connect(self.renderer_gone)
        self.renderer_losses = []
        page.setBackgroundColor(QColor(Qt.transparent))
        native = QWebEngineScript()
        native.setName('keybard-native-state')
        native.setInjectionPoint(QWebEngineScript.DocumentCreation)
        native.setWorldId(QWebEngineScript.MainWorld)
        native.setRunsOnSubFrames(False)
        native.setSourceCode('window.__keybardNativeState = true;')
        page.scripts().insert(native)
        page.settings().setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, True)
        self.resize(1050, 330)
        self.setUrl(QUrl(f'http://127.0.0.1:{port}/?hostOverlay=1'))

    def renderer_gone(self, status, code):
        """Log it and load the page again, at once the first time, then after a pause if it
        keeps dying (more than 3 in a minute), so a renderer that can't start doesn't spin.
        A normal end is the overlay closing (Quit), never a crash."""
        if status == QWebEnginePage.RenderProcessTerminationStatus.NormalTerminationStatus: return
        now = time.monotonic()
        self.renderer_losses = [t for t in self.renderer_losses if now - t < 60] + [now]
        delay = 0 if len(self.renderer_losses) <= 3 else 30000
        log(f'overlay renderer ended ({getattr(status, "name", status)}, exit code {code}); reloading the overlay'
            + (f' in {delay // 1000} s' if delay else ''))
        QTimer.singleShot(delay, self.reload)

    def pass_clicks_through(self):
        """Every click on the overlay reaches the window underneath; only the handle moves it."""
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        for child in self.findChildren(QObject):
            if hasattr(child, 'setAttribute'): child.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        if not self.windowFlags() & Qt.WindowTransparentForInput:
            visible = self.isVisible()
            self.setWindowFlag(Qt.WindowTransparentForInput, True)
            if visible: self.show()


def overlay_control_icon(kind):
    # Draw at 2x resolution rather than relying on platform-specific font glyphs.
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2, 2)
    painter.setPen(QPen(QColor('#eeeeee'), 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if kind == 'move':
        for x1, y1, x2, y2 in ((8,1,8,15), (1,8,15,8), (6.4,2.6,8,1), (8,1,9.6,2.6), (6.4,13.4,8,15), (8,15,9.6,13.4), (2.6,6.4,1,8), (1,8,2.6,9.6), (13.4,6.4,15,8), (15,8,13.4,9.6)):
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    elif kind == 'resize':
        for x1, y1, x2, y2 in ((2,14,14,2), (9,2,14,2), (14,2,14,7), (2,9,2,14), (2,14,7,14)):
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    elif kind == 'collapse':
        painter.drawLine(QPointF(3, 12), QPointF(13, 12))
    elif kind == 'expand':
        painter.drawRect(3, 3, 10, 10)
    elif kind == 'reload':
        # A circular arrow, open at the upper right, its head turning clockwise.
        painter.drawArc(QRectF(3, 3, 10, 10), 0, -300 * 16)
        painter.setPen(Qt.NoPen); painter.setBrush(QColor('#eeeeee'))
        end, tangent, normal = QPointF(10.5, 3.67), QPointF(.866, .5), QPointF(.5, -.866)
        painter.drawPolygon(QPolygonF([end + tangent * 2.6, end + normal * 2.3, end - normal * 2.3]))
    else:
        painter.setPen(Qt.NoPen); painter.setBrush(QColor('#eeeeee'))
        for x in (3, 8, 13): painter.drawEllipse(QPointF(x, 8), 1.2, 1.2)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def taskbar_is_light():
    """Whether the taskbar/tray (Windows) or the app theme (elsewhere) is light."""
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
                return bool(winreg.QueryValueEx(key, 'SystemUsesLightTheme')[0])
        except OSError:
            return False  # no setting: the taskbar is dark
    return QApplication.styleHints().colorScheme() != Qt.ColorScheme.Dark


def host_icon(light_background):
    """The Svalboard glyph in whichever color contrasts with the taskbar or tray."""
    name = 'svalboard.png' if light_background else 'svalboard-light.png'
    return QIcon(str(Path(__file__).parent / 'assets' / name))


def hyprland_enabled():
    """True when we can ask Hyprland to move the window for us (its Lua API is the only way:
    a nofocus click-through window can't be grabbed for a pointer move by any client). Tests
    patch this, so keep it a plain lookup."""
    return bool(os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'))


def tray_is_reachable(platform=None):
    """Can the user actually get to the tray icon? If not, the controls strip is the only
    window that reaches the Host, and closing it must quit rather than hide.

    - Windows/macOS: yes - the tray (or menu bar) is a platform guarantee.
    - X11: Qt's own answer - it talks to the XEmbed tray manager directly.
    - Wayland: the icon exists only as a StatusNotifierItem on the session bus, and this
      build of Qt reports the tray as available even when the item was never registered
      (no bar shows it), so check the bus for this process's own item. Checked at close
      time, not at startup: registration, when it happens, is async. Without busctl
      (no systemd) the answer is no - closing ends the Host, never the reverse, which
      would orphan the overlay with its only interactive window hidden."""
    platform = platform or sys.platform
    if not platform.startswith('linux'):
        return True
    if os.environ.get('XDG_SESSION_TYPE', '') == 'wayland':
        try:
            out = subprocess.run(['busctl', '--user', 'list'], capture_output=True, text=True, timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return ('org.kde.StatusNotifierItem-%d-' % os.getpid()) in out.stdout
    return QSystemTrayIcon.isSystemTrayAvailable()


def hyprland_move(dx, dy):
    """Shift the overlay and its controls strip by (dx, dy) through Hyprland's Lua API (hyprctl
    eval), keeping the strip pinned to the overlay. Best effort: a failed call is logged once,
    since a machine without hyprctl/Lua (older Hyprland) must not lose the rest of its grip.
    Returns True when the move was sent."""
    if not dx and not dy:
        return True
    # '^Keybard ' (capital K, trailing space) matches exactly the two overlay windows; a
    # Keybard website tab in the browser is 'keybard.svalboard.com' or 'KeyBard - ...'.
    lua = (
        'for _, win in ipairs(hl.get_windows()) do '
        "if win.title:match('^Keybard ') then "
        'hl.dispatch(hl.dsp.window.move({ x = %d, y = %d, relative = true, window = win })) '
        'end end' % (dx, dy)
    )
    try:
        result = subprocess.run(['hyprctl', 'eval', lua], capture_output=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        if not getattr(hyprland_move, '_warned', False):
            log.warning('hyprctl is not available; the drag handle cannot move the overlay here')
            hyprland_move._warned = True
        return False
    if result.returncode != 0:
        text = (result.stderr or result.stdout).decode(errors='replace').strip()
        if not getattr(hyprland_move, '_warned', False):
            log.warning('Hyprland refused the overlay move: %s', text.splitlines()[0][:200] if text else 'unknown error')
            hyprland_move._warned = True
        return False
    return True


def _lua_quote(value):
    """A Lua double-quoted string literal for value (a title pattern or workspace name from our
    own config)."""
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"') + '"'


def hyprland_window_state():
    """One line per window, overlay first: '<workspace> <x> <y>', or '-' for a hidden window
    (a collapsed overlay has no surface). None when Hyprland/hyprctl can't be asked. A single
    call reads both, because Host checks workspaces and the strip's anchor once a second.

    The probe path is embedded in the Lua itself: hyprctl's eval context sees only a
    sanitized environment (no custom variables, and not always TMPDIR), so both sides must
    agree on the name. It is derived from the instance signature, which is present in both."""
    probe = Path(tempfile.gettempdir()) / f'keybard-host-ws-{os.environ["HYPRLAND_INSTANCE_SIGNATURE"]}'
    lua = (
        f"local out = io.open({_lua_quote(str(probe))}, 'w') "
        "local o, s = '-', '-' "
        'for _, win in ipairs(hl.get_windows()) do '
        "if win.title:match('^Keybard ') then "
        "local line = win.workspace.name .. ' ' .. win.at.x .. ' ' .. win.at.y "
        "if win.title:find('controls') then s = line else o = line end "
        'end end '
        "out:write(o .. '\\n' .. s) out:close()"
    )
    try:
        result = subprocess.run(['hyprctl', 'eval', lua], capture_output=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    try:
        lines = probe.read_text(encoding='ascii', errors='replace').splitlines()
    except OSError:
        return None
    if len(lines) != 2:
        return None
    return lines[0].strip(), lines[1].strip()


def _parse_hyprland_window_line(line):
    """A state line: 'Mon A:2 100 200' -> ('Mon A:2', (100, 200)); '-' (a hidden window) -> ('', None)."""
    if line == '-':
        return '', None
    ws, x, y = line.rsplit(' ', 2)
    return ws, (int(x), int(y))


def hyprland_workspaces():
    """The Hyprland workspace names of the overlay and its controls strip, or None when
    Hyprland/hyprctl can't be asked. A hidden window reports an empty name: both windows must
    share a workspace, so Host re-checks this now and then and brings the laggard over."""
    pair = hyprland_window_state()
    if pair is None:
        return None
    return _parse_hyprland_window_line(pair[0])[0], _parse_hyprland_window_line(pair[1])[0]


def hyprland_positions():
    """(overlay (x, y), strip (x, y)) as Hyprland sees them, or None when Hyprland can't be
    asked or a window is hidden. Qt never hears when the compositor moves a window, so this is
    how the Host finds out the strip drifted from the overlay's corner."""
    pair = hyprland_window_state()
    if pair is None:
        return None
    overlay, strip = _parse_hyprland_window_line(pair[0]), _parse_hyprland_window_line(pair[1])
    if overlay[1] is None or strip[1] is None:
        return None
    return overlay[1], strip[1]


def hyprland_nudge(match, dx, dy):
    """Shift one of the overlay windows (by a Lua title pattern) by (dx, dy) through the Lua
    API, leaving the other where it is. Best effort, like hyprland_move."""
    if not dx and not dy:
        return True
    lua = (
        'for _, win in ipairs(hl.get_windows()) do '
        f"if win.title:match('^Keybard ') and win.title:match({_lua_quote(match)}) then "
        f'hl.dispatch(hl.dsp.window.move({{ x = {dx}, y = {dy}, relative = true, window = win }})) '
        'end end'
    )
    try:
        result = subprocess.run(['hyprctl', 'eval', lua], capture_output=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        if not getattr(hyprland_nudge, '_warned', False):
            log.warning('hyprctl is not available; the controls strip cannot be re-anchored here')
            hyprland_nudge._warned = True
        return False
    if result.returncode != 0:
        text = (result.stderr or result.stdout).decode(errors='replace').strip()
        if not getattr(hyprland_nudge, '_warned', False):
            log.warning('Hyprland refused the controls move: %s', text.splitlines()[0][:200] if text else 'unknown error')
            hyprland_nudge._warned = True
        return False
    return True


def hyprland_move_window(match, workspace):
    """Move one of the overlay windows (by a Lua title pattern) to a workspace (by its full
    name, as hl.get_windows() reports it) through the Lua API. Best effort, like hyprland_move:
    a machine without hyprctl/Lua must not lose the rest of its behaviour."""
    lua = (
        'for _, win in ipairs(hl.get_windows()) do '
        f"if win.title:match('^Keybard ') and win.title:match({_lua_quote(match)}) then "
        f'hl.dispatch(hl.dsp.window.move({{ workspace = {_lua_quote(workspace)}, window = win }})) '
        'end end'
    )
    try:
        result = subprocess.run(['hyprctl', 'eval', lua], capture_output=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        if not getattr(hyprland_move_window, '_warned', False):
            log.warning('hyprctl is not available; the overlay cannot follow the controls between workspaces here')
            hyprland_move_window._warned = True
        return False
    if result.returncode != 0:
        text = (result.stderr or result.stdout).decode(errors='replace').strip()
        if not getattr(hyprland_move_window, '_warned', False):
            log.warning('Hyprland refused the workspace move: %s', text.splitlines()[0][:200] if text else 'unknown error')
            hyprland_move_window._warned = True
        return False
    return True


class DragHandle(QToolButton):
    def __init__(self, surface, parent):
        super().__init__(parent)
        self.surface = surface
        self.offset = None
        self._last = None
        self._pending = QPoint(0, 0)
        self._last_flush = 0.0
        self._mode = None
        self.setIcon(overlay_control_icon('move'))
        self.setIconSize(QSize(20, 20))
        self.setToolTip('Drag overlay')
        self.setAccessibleName('Drag overlay')
        self.setCursor(Qt.SizeAllCursor)

    def target(self):
        """The window the grip drags: the overlay, or while it's collapsed (hidden) the controls
        themselves, which carry the hidden overlay along. A hidden window moves without telling
        anyone, so dragging it left the controls behind until the overlay jumped on expand."""
        return self.window() if getattr(self.window(), 'collapsed', False) else self.surface

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._last = event.globalPosition().toPoint()
            self._pending = QPoint(0, 0)
            self._last_flush = 0.0
            if hyprland_enabled():
                # The nofocus click-through rule keeps the compositor from grabbing the surface
                # for a pointer move, so it is shifted in steps through the Lua API instead.
                self._mode = 'hyprland'
                self.offset = None
            else:
                target = self.target()
                if target.windowHandle() and target.windowHandle().startSystemMove():
                    self._mode = 'system'
                    self.offset = None
                else:
                    self._mode = 'offset'
                    self.offset = event.globalPosition().toPoint() - target.pos()
            event.accept()

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton):
            return
        if self._mode == 'offset':
            self.target().move(event.globalPosition().toPoint() - self.offset)
            event.accept()
            return
        if self._mode != 'hyprland':
            return
        # Hyprland: ask the compositor to move the surface, in small coalesced steps.
        delta = event.globalPosition().toPoint() - self._last
        self._last = event.globalPosition().toPoint()
        if not (delta.x() or delta.y()):
            return
        self._pending += delta
        now = time.monotonic()
        if now - self._last_flush >= 0.033:
            hyprland_move(self._pending.x(), self._pending.y())
            self._pending = QPoint(0, 0)
            self._last_flush = now
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._mode == 'hyprland' and (self._pending.x() or self._pending.y()):
            hyprland_move(self._pending.x(), self._pending.y())
        self.offset = None
        self._pending = QPoint(0, 0)
        self._mode = None
        event.accept()


class ResizeHandle(QToolButton):
    """Drag up and right to grow the overlay, down and left to shrink it; the bottom-left corner stays put."""
    def __init__(self, surface, parent, get_scale, set_scale):
        super().__init__(parent)
        self.surface, self.get_scale, self.set_scale = surface, get_scale, set_scale
        self.start = None
        self.setIcon(overlay_control_icon('resize'))
        self.setIconSize(QSize(16, 16))
        self.setToolTip('Drag to resize overlay')
        self.setAccessibleName('Resize overlay')
        self.setCursor(Qt.SizeBDiagCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = (event.globalPosition().toPoint(), self.get_scale(), self.surface.width(), self.surface.height())
            self.scale = self.start[1]
            event.accept()

    def scale_at(self, point):
        origin, scale, width, height = self.start
        delta = point - origin
        # Follow whichever direction the pointer moved further, relative to the overlay's size.
        grow = max((width + delta.x()) / width, (height - delta.y()) / height, key=lambda f: abs(f - 1))
        return max(SCALE_MIN, min(SCALE_MAX, round(scale * grow)))

    def mouseMoveEvent(self, event):
        if self.start is not None and event.buttons() & Qt.LeftButton:
            scale = self.scale_at(event.globalPosition().toPoint())
            if scale != self.scale: self.scale = scale; self.set_scale(scale, False)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self.start is not None:
            self.start = None
            self.set_scale(self.scale, True)
        event.accept()


SCALE_MIN, SCALE_MAX = 50, 150

# Display names for the strip position choices, in menu order (values: state.STRIP_POSITIONS).
STRIP_POSITION_NAMES = {'Top left': 'topleft', 'Top right': 'topright', 'Center': 'center', 'Bottom left': 'bottomleft', 'Bottom right': 'bottomright'}


class OverlayControls(QWidget):
    """A separate input window: the handle moves the overlay while the keyboard passes clicks through."""
    def __init__(self, surface, open_controls, get_scale=lambda: 100, set_scale=lambda scale, final: None, get_position=lambda: 'topright', get_center_y=lambda: None, set_capitals=lambda value: None, set_adaptive=lambda value: None, place=lambda: None, reload=lambda: None, add_settings=lambda menu: None, quit=lambda: None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.surface = surface
        self.get_position = get_position
        self.get_center_y = get_center_y
        self.quit = quit
        self.setWindowTitle('Keybard · Overlay controls')
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        prepare_overlay_window(self)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet('QToolButton {color:#eee;background:#303436;border:1px solid #666;border-radius:2px;padding:0;} QToolButton:hover {background:#505456;} QToolButton::menu-indicator {image:none;width:0;height:0;}')
        layout = QHBoxLayout(self); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(4)
        self.handle = DragHandle(surface, self)
        self.resizer = ResizeHandle(surface, self, get_scale, set_scale)
        # Reads the board layout again, as Reload board layout in the menu does.
        self.refresher = QToolButton(self); self.refresher.setIcon(overlay_control_icon('reload')); self.refresher.setIconSize(QSize(16, 16))
        self.refresher.setToolTip('Reload'); self.refresher.setAccessibleName('Reload board layout')
        self.refresher.clicked.connect(lambda: reload())
        self.collapser = QToolButton(self); self.collapser.setIconSize(QSize(16, 16))
        self.collapser.clicked.connect(lambda: self.set_collapsed(not self.collapsed))
        self.more = QToolButton(self); self.more.setIcon(overlay_control_icon('more')); self.more.setIconSize(QSize(16, 16)); self.more.setToolTip('Overlay controls'); self.more.setAccessibleName('Overlay controls')
        self.more.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.more)
        menu.addAction('Open Keybard', open_controls)
        menu.addSeparator()
        add_settings(menu)
        self.capitals = menu.addAction('Capital letters'); self.capitals.setCheckable(True)
        self.capitals.triggered.connect(set_capitals)
        self.adaptive = menu.addAction('Adaptive contrast'); self.adaptive.setCheckable(True)
        self.adaptive.setToolTip('Restyle each key for the background around it')
        self.adaptive.triggered.connect(set_adaptive)
        self.adaptive.setVisible(backdrop.supported())
        menu.addSeparator()
        # Also in the tray menu; here too for desktops without a tray.
        menu.addAction('Place at bottom', place)
        menu.addAction('Reload board layout', reload)
        menu.addSeparator(); menu.addAction('Quit Keybard Overlay', quit)
        self.more.setMenu(menu)
        buttons = (self.handle, self.resizer, self.refresher, self.collapser, self.more)
        for button in buttons:
            button.setFixedSize(24, 24); layout.addWidget(button)
        # Its own window, sized for every button whatever the overlay's size.
        self.setFixedSize(len(buttons) * 24 + (len(buttons) - 1) * layout.spacing(), 24)
        self.collapsed = False
        self.set_collapsed(False, apply=False)
        surface.geometry_changed.connect(self.reposition)
        self.reposition()

    def set_collapsed(self, value, apply=True):
        """Collapsed: only these controls show. The overlay's window is hidden; the move grip
        still moves it and the controls stay put above its corner.

        Never use window opacity here: on Windows it moves the transparent overlay onto a
        slower update path where the screen kept showing stale frames (a key stuck lit until
        the overlay was moved)."""
        self.collapsed = value
        if apply: self.surface.setVisible(not value)
        self.resizer.setEnabled(not value)
        label = 'Expand overlay' if value else 'Collapse overlay'
        self.collapser.setIcon(overlay_control_icon('expand' if value else 'collapse'))
        self.collapser.setToolTip(label); self.collapser.setAccessibleName(label)

    def closeEvent(self, event):
        super().closeEvent(event)
        # Where the tray icon can't be reached (Wayland builds of Qt register no tray icon
        # at all), the strip is the only window that reaches the Host, so closing it must end
        # it: without this the overlay keeps running with its only interactive window hidden.
        # Where a tray can bring the strip back, closing it just hides it, as before.
        if not tray_is_reachable():
            self.quit()
        event.accept()

    def showEvent(self, event):
        super().showEvent(event)
        float_window(self)

    def moveEvent(self, event):
        super().moveEvent(event)
        # Collapsed, the controls are what moves: keep the hidden overlay under them, where
        # reposition() would put the controls for it, so expanding shows it right there.
        if getattr(self, 'collapsed', False):
            self.surface.move(self.x() + self.width() - self.surface.width(), self.y() + self.height() + 4)

    def anchor(self):
        """Where the controls belong: at the overlay's chosen position, kept on its screen.
        Center sits in the open band between the board's finger and thumb clusters (get_center_y),
        so it does not cover keys; without a board it falls back to a low center."""
        screen = self.surface.screen() or QApplication.primaryScreen()
        if screen is None: return self.pos()  # displays mid-change: stay put until one is back
        area = screen.availableGeometry()
        s, position = self.surface, self.get_position()
        if position == 'topleft': x, y = s.x(), s.y() - self.height() - 4
        elif position == 'bottomright': x, y = s.x() + s.width() - self.width(), s.y() + s.height() + 4
        elif position == 'bottomleft': x, y = s.x(), s.y() + s.height() + 4
        elif position == 'center':
            center = self.get_center_y()
            if center is None: center = s.y() + s.height() * 0.7
            x, y = s.x() + s.width() // 2 - self.width() // 2, center - self.height() // 2
        else: x, y = s.x() + s.width() - self.width(), s.y() - self.height() - 4   # topright
        return QPoint(max(area.left(), min(x, area.right() - self.width() + 1)),
                      max(area.top(), min(y, area.bottom() - self.height() + 1)))

    def reposition(self):
        target = self.anchor()
        if self.pos() != target: self.move(target)

    def keep_anchored(self):
        """Put the controls back over the overlay if something else moved them. Windows moves
        each window on its own when displays change (a monitor waking or reconnecting), so the
        small controls window could land elsewhere while the overlay stayed put, and only a move
        of the overlay (Place at bottom) brought them back. Collapsed, the controls lead instead."""
        if self.collapsed or self.pos() == self.anchor(): return False
        self.reposition()
        return True


class Host(QObject):
    # Site rules: the address bar was read (on its own thread); decide the app again at once.
    site_read = Signal()
    gnome_done = Signal(bool, str)
    # Looking for boards (scan): the HID list, read on its own thread; or the error.
    scan_done = Signal(object)

    def __init__(self, app, assets, state, port, remote_origins=(), paranoid=False, page=None, log_app_rules=False, only_boards=None):
        super().__init__()
        # Testing: the serial numbers of the only boards to use (--only-board); None: every board.
        self.only_boards = frozenset(only_boards) if only_boards else None
        self.app, self.state = app, state
        self.auto_connect = True
        self.devices = {}
        # Every connected Svalboard, by id, each with its own reader (see boards.py).
        self.boards = {}
        self.board_order = 0
        self.retiring = []      # readers told to stop, kept until their thread ends
        self.paused = None      # Disconnect: the ids present then; None while connecting
        self.follower = Follower((state.remembered or {}).get('serial'), state.pinned)
        self.shown_signature = None
        self.demo = False
        self.demo_at = 0.0
        self.bridge = Bridge()
        # Pointing: motion waiting to go to the overlay.
        self.pointing_pending = None
        self.pointing_source = None
        self.pointing_sides = {}
        self.pointing_sent = 0.0
        self.demo_pointing = None
        self.bridge.command.connect(self.command)
        # Paranoid mode trusts no website, only the Keybard this host serves itself.
        self.paranoid = paranoid
        self.keybard_url = KEYBARD_URL
        from . import gnome
        self.gnome_session = gnome.is_gnome_wayland()
        self.server = make_server(state, assets, self.bridge.command.emit, port, set() if paranoid else REMOTE_ORIGINS | set(remote_origins), paranoid, page,
                                  gnome_install=self.install_gnome if self.gnome_session else None)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/'
        self.surface = Surface(self.server.server_port)
        self.published_layout = -1
        self.published_state = None
        self.last_publish = 0
        self.surface.loadFinished.connect(self.renderer_loaded)
        self.surface.show()
        self.surface.pass_clicks_through()
        self.place()
        self.build_settings_menus()
        self.controls = OverlayControls(self.surface, self.open_controls,
            lambda: self.state.config['scale'], self.resize_overlay,
            lambda: self.state.config['stripPosition'], self.strip_center_y, self.set_capitals, self.set_adaptive,
            self.place, lambda: self.command(dict(op='reload')), self.add_settings, self.app.quit)
        self.controls.capitals.setChecked(self.state.config['capitalAlphas'])
        self.controls.adaptive.setChecked(self.state.config['adaptiveContrast'])
        # Expanding shows the overlay's adapted colors at once rather than at the next sample.
        self.controls.collapser.clicked.connect(lambda: QTimer.singleShot(0, self.sample_backdrop))
        # Adaptive contrast samples the screen under the overlay this often (ms).
        self.sampling = False
        self.backdrop_timer = QTimer(self); self.backdrop_timer.timeout.connect(self.sample_backdrop); self.backdrop_timer.start(500)
        # Windows can stack the overlay under ordinary windows despite its always-on-top style; check and fix.
        self.ontop_timer = QTimer(self); self.ontop_timer.timeout.connect(self.keep_overlay); self.ontop_timer.start(1000)
        self._ws_seen = None    # last (overlay, strip) Hyprland workspace names, for keep_same_workspace
        self.controls.show()
        self.icon_light_background = taskbar_is_light()
        icon = host_icon(self.icon_light_background)
        app.setWindowIcon(icon); self.surface.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        # Follow light/dark changes. Windows sends no Qt signal for the taskbar's own setting, so check it.
        app.styleHints().colorSchemeChanged.connect(lambda _scheme: self.update_icon())
        self.icon_timer = QTimer(self); self.icon_timer.timeout.connect(self.update_icon); self.icon_timer.start(3000)
        menu = QMenu()
        self.build_action = menu.addAction(build_label(build_info())); self.build_action.setEnabled(False)
        self.status_action = menu.addAction('Keybard Overlay · waiting for board'); self.status_action.setEnabled(False)
        self.firmware_action = menu.addAction(MODIFIER_NOTE); self.firmware_action.setEnabled(False); self.firmware_action.setVisible(False)
        menu.addSeparator(); menu.addAction('Open Keybard', self.open_controls)
        self.show_action = QAction('Show overlay', menu, checkable=True, checked=True)
        self.show_action.triggered.connect(lambda value: self.command(dict(op='show', value=value)))
        menu.addAction(self.show_action)
        # Where a tray exists, closing the strip hides it rather than quitting (the tray is the
        # way back); where it doesn't, closing quits. This brings a closed strip back.
        self.show_controls_action = QAction('Show controls strip', menu)
        self.show_controls_action.triggered.connect(self.show_controls_strip)
        menu.addAction(self.show_controls_action)
        menu.addSeparator()
        self.add_settings(menu)
        menu.addAction(self.controls.capitals); menu.addAction(self.controls.adaptive)
        menu.addSeparator()
        menu.addAction('Place at bottom', self.place)
        menu.addSeparator(); menu.addAction('Reload board layout', lambda: self.command(dict(op='reload')))
        if self.gnome_session:
            # GNOME on Wayland says which window is in front only through Keybard Overlay's own extension.
            from .gnome import MENU_ITEM
            menu.addAction(MENU_ITEM, self.turn_on_gnome)
            self.controls.more.menu().addSeparator()
            self.controls.more.menu().addAction(MENU_ITEM, self.turn_on_gnome)
            self.gnome_done.connect(self.gnome_result)
            threading.Thread(target=self.check_gnome, daemon=True).start()
        menu.addAction('Quit Keybard Overlay', app.quit)
        self.tray.setContextMenu(menu); info = build_info(); self.tray.setToolTip(build_label(info))
        self.tray.activated.connect(lambda reason: self.open_controls() if reason == QSystemTrayIcon.DoubleClick else None)
        self.tray.show()
        # Firmware that reports Shift and Caps Lock (GET_INFO second feature byte,
        # bit 2) is used alone; older firmware falls back to the computer's state.
        self.modifier_reader = ModifierReader()
        self.modifier_timer = QTimer(self); self.modifier_timer.timeout.connect(self.read_modifiers); self.modifier_timer.start(16)
        # Key legends: Automatic. The window in front's keyboard layout: read when another window comes to
        # the front (Windows), and 4 times a second while the overlay is on screen, a visible Keybard tab
        # waits on /api/host/layout, or a page read the state in the last second (a layout switch inside one
        # app sends no event to other apps). Nothing while no one looks.
        self.layout_reader = LayoutReader()
        self.layout_hook = ForegroundHook(lambda: self.read_layout())
        self.layout_timer = QTimer(self); self.layout_timer.timeout.connect(self.read_layout); self.layout_timer.start(250)
        self.read_layout(force=True)
        # App rules: which app is in front, for boards that run rules (each worker sends it).
        # Read 4 times a second and when another window comes to the front (Windows), only
        # while a connected board takes it.
        self.foreground_id = None
        # Site rules: a browser's address bar is read only while a connected board has a site
        # rule, off this thread; the host name is matched and dropped (site_rules.py).
        self.log_app_rules, self.logged_app = log_app_rules, None
        # macOS asks the browser through Apple Events: slower, and no tab title to notice a tab change.
        timing = dict(timeout=0.6, reread=1.0) if sys.platform == 'darwin' else {}
        # Linux: the browser's address comes through AT-SPI, which browsers only serve while the
        # desktop's accessibility is on: turned on only while a board has a website rule (atspi.py).
        self.accessibility = None
        if sys.platform.startswith('linux'):
            from .atspi import Accessibility
            try: self.accessibility = Accessibility()
            except Exception: self.accessibility = None  # noqa: BLE001 - website rules then use the program
        self.site_watcher = SiteWatcher(lambda done: TimedReader(done=done), notify=self.site_read.emit,
                                        wanted_hook=self.want_sites, **timing)
        self.site_read.connect(self.poll_foreground)
        self.foreground_hook = ForegroundHook(lambda: self.poll_foreground())
        self.foreground_timer = QTimer(self); self.foreground_timer.timeout.connect(self.poll_foreground); self.foreground_timer.start(250)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(100)
        # Listing HID devices takes about 0.1 s, and a device that doesn't answer (seen after the
        # computer wakes) can hold it up for seconds or more: never on this thread (request_scan).
        self.scanning = self.scan_again = False
        self.scan_started = 0.0
        self.scan_slow_logged = False
        self.scan_done.connect(self.scan_finished)
        self.scan_timer = QTimer(self); self.scan_timer.timeout.connect(self.request_scan); self.scan_timer.start(2500)
        QTimer.singleShot(0, self.request_scan)
        from . import watchdog
        self.watchdog = watchdog.start(self)
        self.surface.windowHandle().screenChanged.connect(lambda screen: QTimer.singleShot(0, self.size_surface))
        app.aboutToQuit.connect(self.shutdown)

    def keep_overlay(self):
        """Once a second: the controls over the overlay, both above ordinary windows, and both
        in the same Hyprland workspace."""
        ontop.keep_on_top((self.surface, self.controls))
        self.controls.keep_anchored()
        self.keep_hyprland_anchor()
        self.keep_same_workspace()

    def keep_same_workspace(self):
        """Hyprland only: keep the overlay and its controls strip in one workspace. A window
        menu or hotkey moves just one of them and leaves the other behind, so when the two
        disagree the side that just moved leads and the other is brought over. The strip is
        where the user acts, so a first sighting (nothing seen before to compare with) follows
        the strip. A hidden window (collapsed overlay) reports no workspace and is skipped: it
        re-maps to the focused workspace, the strip's, on expand."""
        if not hyprland_enabled(): return
        pair = hyprland_workspaces()
        if pair is None:
            self._ws_seen = None
            return
        overlay_ws, strip_ws = pair
        seen = self._ws_seen
        self._ws_seen = (overlay_ws, strip_ws)
        if not (overlay_ws and strip_ws and overlay_ws != strip_ws): return
        if seen is not None and overlay_ws != seen[0] and strip_ws == seen[1]:
            hyprland_move_window('controls$', overlay_ws)   # the overlay moved; bring the strip over
        else:
            # '.*' for the middle dot: it is two bytes, and a Lua '.' matches one byte.
            hyprland_move_window('^Keybard .* Overlay$', strip_ws)   # the strip moved: follow it
        self._ws_seen = None    # re-decide from a clean slate on the next tick
        self.controls.reposition()

    def keep_hyprland_anchor(self):
        """Hyprland only: Qt never hears when the compositor moves one of the windows (a window
        menu, a hotkey, a display change), so pos() can still insist the strip sits at its
        anchor while Hyprland sees it elsewhere. Measure the strip's offset from the overlay as
        Hyprland sees it, compare it with the chosen anchor's offset, and nudge the strip (not
        the overlay) back when they disagree. A grip drag moves both windows together, so its
        offset never drifts and is never fought."""
        if not hyprland_enabled() or self.controls.collapsed: return
        pair = hyprland_positions()
        if pair is None: return
        (ox, oy), (sx, sy) = pair
        s = self.surface
        anchor = self.controls.anchor()
        want = (anchor.x() - s.x(), anchor.y() - s.y())
        if abs(sx - ox - want[0]) > 2 or abs(sy - oy - want[1]) > 2:
            hyprland_nudge('controls$', want[0] - (sx - ox), want[1] - (sy - oy))

    def shown_board(self):
        return self.boards.get(self.follower.shown)

    def read_modifiers(self):
        shown = self.shown_board()
        if shown is None or not shown.ready or shown.modifiers is not None: return
        value = self.modifier_reader.read()
        with self.state.lock:
            if value == self.state.modifiers: return
            self.state.modifiers = value
        self.publish_state()

    def read_layout(self, force=False):
        if not force and not (self.surface_shown() or self.state.layout_waiters or time.monotonic() - self.state.read_at < 1): return
        value = self.layout_reader.read()
        if value is None or not self.state.set_os_layout(value): return
        if not force: self.publish_state()

    def renderer_loaded(self, ok):
        self.published_layout = -1
        self.published_state = None
        self.pointing_idle = None  # a new page has no motion state: send the next report whatever it is
        if ok: self.publish_state()
        else: log('overlay page did not load')

    def publish_state(self):
        # Native delivery avoids browser timer throttling and a second polling cycle.
        snapshot = self.state.snapshot(self.published_layout)
        encoded = json.dumps(snapshot, separators=(',', ':'))
        if encoded == self.published_state:
            if time.monotonic() - self.last_publish < .25: return
            script = "window.dispatchEvent(new Event('keybard-host-heartbeat'))"
        else:
            self.published_state = encoded
            self.published_layout = snapshot['layoutRevision']
            script = "window.dispatchEvent(new CustomEvent('keybard-host-state',{detail:" + encoded + "}))"
        self.last_publish = time.monotonic()
        self.surface.page().runJavaScript(script)

    def update_icon(self):
        light = taskbar_is_light()
        if light == self.icon_light_background: return
        self.icon_light_background = light
        icon = host_icon(light)
        self.app.setWindowIcon(icon); self.surface.setWindowIcon(icon); self.tray.setIcon(icon)

    def open_controls(self):
        if self.paranoid: return open_paranoid(self.url)
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(controls_url(False, self.url, self.keybard_url)))

    def resize_overlay(self, scale, final):
        """The resize handle: follow the pointer live, then save the size as the overlay preference."""
        self.size_surface(scale)
        if not final: return
        with self.state.lock:
            if self.state.config['scale'] == scale: return
            config = dict(self.state.config, scale=scale)
            try: self.state.configure(config, self.state.revision)
            except (OSError, RuntimeError, ValueError): return self.size_surface()
        self.publish_state()

    def set_config(self, **fields):
        """A menu choice, saved with the Host's settings; held-key tracking and the size follow."""
        with self.state.lock:
            changed = {k: v for k, v in fields.items() if self.state.config.get(k) != v}
            if changed:
                try: self.state.configure(dict(self.state.config, **changed), self.state.revision)
                except (OSError, RuntimeError, ValueError): changed = {}
        if changed: self.command(dict(op='configure'))
        self.sync_menu()
        self.publish_state()

    def set_flag(self, name, value): self.set_config(**{name: value})

    def build_settings_menus(self):
        """The overlay's settings, shared by its ⋯ menu and the tray menu."""
        self.board_menu = QMenu('Board')
        self.board_menu.aboutToShow.connect(self.fill_board_menu)

        def choices(title, names, apply):
            menu = QMenu(title); group = QActionGroup(menu); actions = {}
            for name in names:
                action = menu.addAction(name); action.setCheckable(True); group.addAction(action)
                action.triggered.connect(lambda _checked=False, n=name: apply(n))
                actions[name] = action
            return menu, actions
        # A style sets the colors; the outline shadow (halo) is its own toggle and survives a style change.
        self.style_menu, self.style_actions = choices('Style', PRESETS,
            lambda n: self.set_config(appearance=dict(PRESETS[n], halo=self.state.config['appearance']['halo'])))
        self.halo_action = QAction('Outline shadow', self, checkable=True)
        self.halo_action.setToolTip('A contrasting shadow around legends and key outlines, readable on any background')
        self.halo_action.triggered.connect(lambda value: self.set_config(appearance=dict(self.state.config['appearance'], halo=value)))
        self.colors_action = QAction('Colors…', self)
        self.colors_action.triggered.connect(self.open_colors)
        self.colors_panel = None
        self.highlight_menu, self.highlight_actions = choices('Layer highlight', EFFECTS, lambda n: self.set_config(**EFFECTS[n]))
        self.hands_menu, self.hands_actions = choices('Hands', ('Both', 'Left', 'Right'), lambda n: self.set_config(hands=n))
        self.held_action = QAction('Highlight held keys', self, checkable=True)
        self.held_action.triggered.connect(lambda value: self.set_config(highlightPressed=value))
        # Pointing devices: drawn in the overlay (off), sniper and boost pills (on).
        self.pointing_menu = QMenu('Pointing devices')
        self.pointing_show_action = self.pointing_menu.addAction('Show pointing devices'); self.pointing_show_action.setCheckable(True)
        self.pointing_show_action.setToolTip('Draw trackballs and touchpads in the overlay')
        self.pointing_show_action.triggered.connect(lambda value: self.set_config(showPointing=value))
        self.pointing_pills_action = self.pointing_menu.addAction('Show sniper and boost'); self.pointing_pills_action.setCheckable(True)
        self.pointing_pills_action.setToolTip('The sniper and boost pills, even with the devices hidden')
        self.pointing_pills_action.triggered.connect(lambda value: self.set_config(pointingPills=value))
        # Which ball each trackball of the board on show has: Keybard's balls, kept per board.
        self.pointing_menu.addSeparator()
        self.ball_menus = {}
        for side, title in (('left', 'Left trackball'), ('right', 'Right trackball')):
            menu = self.pointing_menu.addMenu(title); group = QActionGroup(menu); actions = {}
            for ball, name in BALL_NAMES.items():
                action = menu.addAction(name); action.setCheckable(True); group.addAction(action)
                action.triggered.connect(lambda _checked=False, s=side, b=ball: self.set_ball(s, b))
                actions[ball] = action
            self.ball_menus[side] = (menu, actions)
        self.pointing_menu.aboutToShow.connect(self.sync_balls)
        self.sync_balls()
        # Where the controls strip sits over the overlay window.
        self.strip_menu, self.strip_actions = choices('Strip position', tuple(STRIP_POSITION_NAMES), self.set_strip_position)

    def sync_balls(self):
        """Show a ball choice for each hand of the board on show that has a trackball, checked at its ball."""
        with self.state.lock:
            board = self.state.board
            look = self.state.pointing_look()
        pointing = (board or {}).get('pointing') or {}
        for side, (menu, actions) in self.ball_menus.items():
            menu.menuAction().setVisible(pointing.get(side) == 'trackball')
            for ball, action in actions.items(): action.setChecked(ball == look.get(side, DEFAULT_BALL))

    def set_ball(self, side, ball):
        """A ball chosen in the Overlay: kept for the board on show until it or Keybard chooses again."""
        serial = self.state.shown_serial
        if not serial: return
        self.state.set_board_ball(serial, side, ball)
        self.sync_balls()
        self.publish_state()

    def add_settings(self, menu):
        menu.addMenu(self.board_menu)
        menu.addSeparator()
        for item in (self.style_menu, self.halo_action, self.colors_action, self.highlight_menu, self.held_action, self.hands_menu, self.pointing_menu, self.strip_menu):
            menu.addAction(item) if isinstance(item, QAction) else menu.addMenu(item)

    def set_strip_position(self, name):
        self.set_flag('stripPosition', STRIP_POSITION_NAMES[name])
        self.controls.reposition()

    def strip_center_y(self):
        """The overlay's y where a centered strip can sit in the open band between the board's
        finger cluster and its thumb cluster, without covering keys. None when the board is
        unknown or all its keys sit on one side of the split, in which case the anchor falls
        back to a fixed low center. Keybard's own split: the thumb cluster is layout.y >= 5.
        The page's viewBox (OverlaySurface.tsx) is -4 -4 (w*40+8) (h*40+8) over the keys in
        view, meet-centered, so the band's center maps through the same scale and padding."""
        board = self.state.board
        layout = list(board['keylayout'].values()) if board else []
        if not layout: return None
        hands = self.state.config['hands']
        if hands != 'Both': layout = [k for k in layout if (k['row'] < 5) == (hands == 'Left')]
        if not layout: return None
        finger = [k for k in layout if k['y'] < 5]
        thumb = [k for k in layout if k['y'] >= 5]
        if not finger or not thumb: return None
        s = self.surface
        view_w = (max(k['x'] + k['w'] for k in layout) - min(k['x'] for k in layout)) * 40 + 8
        view_h = (max(k['y'] + k['h'] for k in layout) - min(k['y'] for k in layout)) * 40 + 8
        scale = min(s.width() / view_w, s.height() / view_h)
        mid = (max(k['y'] + k['h'] for k in finger) + min(k['y'] for k in thumb)) / 2
        y_min = min(k['y'] for k in layout)
        return s.y() + (s.height() - view_h * scale) / 2 + (mid - y_min) * 40 * scale

    def open_colors(self):
        """The color setup panel, beside the overlay's controls."""
        if self.colors_panel is None:
            self.colors_panel = ColorsPanel(lambda: dict(self.state.config['appearance']),
                                            lambda appearance: self.set_config(appearance=appearance), DEFAULTS['appearance'])
        self.colors_panel.refresh()
        self.colors_panel.adjustSize()
        corner = self.controls.geometry()
        area = (self.controls.screen() or self.app.primaryScreen()).availableGeometry()
        x = min(max(area.left(), corner.right() - self.colors_panel.width()), area.right() - self.colors_panel.width())
        y = corner.top() - self.colors_panel.height() - 8
        if y < area.top(): y = corner.bottom() + 8
        self.colors_panel.move(x, y)
        self.colors_panel.show(); self.colors_panel.raise_(); self.colors_panel.activateWindow()

    def fill_board_menu(self):
        """Automatic (follow the board in use), or one board only; read when the menu opens so new boards show up."""
        self.board_menu.clear()
        group = QActionGroup(self.board_menu)
        automatic = self.board_menu.addAction('Follow the board in use'); automatic.setCheckable(True); group.addAction(automatic)
        automatic.setToolTip('Show whichever Svalboard you type on or point with')
        automatic.setChecked(self.state.pinned is None)
        automatic.triggered.connect(lambda _checked=False: self.command(dict(op='connect', id='auto')))
        self.board_menu.addSeparator()
        devices = list(self.state.devices)
        names = [d['name'] for d in devices]
        for d in devices:
            label = d['name'] if names.count(d['name']) == 1 else f"{d['name']} ({d['serial'][-4:]})"
            if self.state.pinned is None and d['id'] == self.state.selected_device: label += ' · showing'
            action = self.board_menu.addAction(label); action.setCheckable(True); group.addAction(action)
            action.setToolTip('Show this board only')
            action.setChecked(self.state.pinned is not None and self.state.pinned in (d['serial'], d['id']))
            action.triggered.connect(lambda _checked=False, key=d['id']: self.command(dict(op='connect', id=key)))
        if not devices:
            self.board_menu.addAction('No Svalboard found').setEnabled(False)
        self.board_menu.addSeparator()
        disconnect = self.board_menu.addAction('Disconnect', lambda: self.command(dict(op='disconnect')))
        disconnect.setEnabled(bool(self.boards))

    def set_capitals(self, value): self.set_flag('capitalAlphas', value)

    def set_adaptive(self, value):
        self.set_flag('adaptiveContrast', value)
        self.sample_backdrop()

    def sync_menu(self):
        """Keep the menus' check marks in step with the settings, however they changed."""
        self.controls.capitals.setChecked(self.state.config['capitalAlphas'])
        self.controls.adaptive.setChecked(self.state.config['adaptiveContrast'])
        config = self.state.config
        colors = {k: v for k, v in config['appearance'].items() if k != 'halo'}
        for name, action in self.style_actions.items(): action.setChecked(colors == {k: v for k, v in PRESETS[name].items() if k != 'halo'})
        self.halo_action.setChecked(config['appearance']['halo'])
        if getattr(self, 'colors_panel', None) is not None and self.colors_panel.isVisible(): self.colors_panel.refresh()
        for name, action in self.highlight_actions.items(): action.setChecked(config['effect'] == EFFECTS[name]['effect'])
        for name, action in self.hands_actions.items(): action.setChecked(config['hands'] == name)
        self.held_action.setChecked(config['highlightPressed'])
        for name, key in (('pointing_show_action', 'showPointing'), ('pointing_pills_action', 'pointingPills')):
            action = getattr(self, name, None)
            if action is not None: action.setChecked(config[key])
        for name, action in getattr(self, 'strip_actions', {}).items(): action.setChecked(STRIP_POSITION_NAMES[name] == config.get('stripPosition', 'topright'))

    def sample_backdrop(self):
        """Adaptive contrast: send the overlay what's on screen under it; tell it to stop when off."""
        active = (backdrop.supported() and self.state.config['adaptiveContrast'] and self.state.visible and not self.controls.collapsed
                  and self.state.valid and self.state.board is not None)
        if active != self.sampling:
            self.sampling = active
            if not active: self.surface.page().runJavaScript("window.dispatchEvent(new CustomEvent('keybard-host-backdrop',{detail:null}))")
        if not active: return
        grid = backdrop.sample(self.surface, exclude=[self.controls.geometry()])
        if grid: self.surface.page().runJavaScript("window.dispatchEvent(new CustomEvent('keybard-host-backdrop',{detail:" + json.dumps(grid) + "}))")

    def size_surface(self, scale=None):
        """Size the overlay for the scale, hands and layout, keeping its bottom edge put and on screen."""
        screen = self.surface.screen() or self.app.primaryScreen()
        area = screen.availableGeometry()
        bottom = self.surface.geometry().bottom()
        width = min(int(1050 * (scale or self.state.config['scale']) / 100), area.width() - 32)
        board = self.state.board
        layout = list(board['keylayout'].values()) if board else []
        hands = self.state.config['hands']
        if hands != 'Both': layout = [k for k in layout if (k['row'] < 5) == (hands == 'Left')]
        if layout:
            ratio = (max(k['y'] + k['h'] for k in layout) - min(k['y'] for k in layout) + .2) / (max(k['x'] + k['w'] for k in layout) - min(k['x'] for k in layout) + .2)
        else: ratio = .3
        height = int(width * ratio)
        if height > area.height() - 40:
            height = area.height() - 40; width = int(height / ratio)
        self.surface.setFixedSize(max(100, width), max(80, height))
        self.surface.move(self.surface.x(), max(area.top(), min(bottom, area.bottom()) - self.surface.height() + 1))

    def place(self):
        self.size_surface()
        area = (self.surface.screen() or self.app.primaryScreen()).availableGeometry()
        self.surface.move(area.x() + (area.width() - self.surface.width()) // 2, area.bottom() - self.surface.height() - 25)

    def show_controls_strip(self):
        """Bring back a controls strip that was hidden by closing it: on a desktop with a tray,
        closing hides rather than quits (the tray is the way back), and this is that way back."""
        self.controls.show()
        self.controls.reposition()

    # The reader class for each board; tests swap in a fake.
    Worker = DeviceWorker

    # A scan running longer than this is logged once, with where it is stuck.
    SCAN_SLOW = 10.0

    def request_scan(self):
        """Look for boards on a thread of its own; scan_finished() takes the result here.
        One at a time: a request during a scan runs once that scan ends."""
        if self.scanning:
            self.scan_again = True
            slow = time.monotonic() - self.scan_started
            if slow > self.SCAN_SLOW and not self.scan_slow_logged:
                self.scan_slow_logged = True
                from .watchdog import stacks
                log(f'Looking for boards has taken {slow:.0f} s: listing HID devices is held up '
                    f'(a device not answering). Where:\n{stacks(only="board-scan")}')
            return
        self.scanning, self.scan_again = True, False
        self.scan_started, self.scan_slow_logged = time.monotonic(), False

        def look():
            try: found = candidates(hid_backend())
            except Exception as e: found = e  # noqa: BLE001 - reported by scan()
            self.scan_done.emit(found)
        threading.Thread(target=look, name='board-scan', daemon=True).start()

    def scan_finished(self, found):
        self.scanning = False
        if self.scan_slow_logged: log(f'Looking for boards answered again after {time.monotonic() - self.scan_started:.0f} s')
        self.scan(found)
        if self.scan_again: self.request_scan()

    def scan(self, found=None):
        """Start a reader for each Svalboard found (the HID list from request_scan's thread;
        read here when not given), let go of the ones unplugged."""
        try:
            if found is None: found = candidates(hid_backend())
            if isinstance(found, BaseException): raise found
            only = getattr(self, 'only_boards', None)
            if only is not None: found = [d for d in found if d.get('serial_number') in only]
            self.devices = device_keys(found)
        except (OSError, ValueError, ImportError) as e:
            with self.state.lock: self.state.status = f'Could not enumerate boards: {e}'
            return
        for key in [k for k in self.boards if k not in self.devices]:
            self.retire(self.boards.pop(key).worker)
        if self.paused is not None:
            # Paused by Disconnect until a board arrives: a new one, or one back after a firmware update.
            self.paused &= set(self.devices)
            if any(key not in self.paused for key in self.devices): self.paused = None
        if self.paused is None and self.auto_connect:
            for key, device in self.devices.items():
                board = self.boards.get(key)
                if board is None:
                    self.board_order += 1
                    board = self.boards[key] = Board(key, device, order=self.board_order)
                board.device = device
                # A board without a serial can't be found again after a drop: its reader ends; start another.
                if board.worker is None or board.worker.isFinished(): self.start(board)
        with self.state.lock:
            self.state.devices = [dict(id=key, name=d.get('product_string') or 'Svalboard', serial=d.get('serial_number') or '') for key, d in self.devices.items()]
        self.follow()

    def start(self, board):
        if board.worker is not None: self.retire(board.worker)
        board.worker = worker = self.Worker(board.device)
        board.ready = board.valid = board.loading = False
        board.poll_plan = None
        self.track_polling(board)
        worker.profile.connect(self.profile)
        worker.state.connect(self.layers)
        worker.pressed.connect(self.pressed)
        worker.status.connect(self.status)
        worker.pointing.connect(self.pointing_motion)
        self.track_pointing(board)
        worker.start()

    def retire(self, worker):
        """Stop a reader without waiting; reaped once its thread ends."""
        if worker is None: return
        worker.stop()
        self.retiring.append(worker)

    def reap(self):
        for worker in [w for w in self.retiring if w.isFinished()]:
            self.retiring.remove(worker); worker.deleteLater()

    def board_of(self, worker):
        return next((b for b in self.boards.values() if b.worker is worker and worker is not None), None)

    def connect(self, key):
        """Show this board only ('auto': follow the board in use), and end a pause."""
        if key == 'auto': pinned = None
        elif key in self.devices: pinned = self.devices[key].get('serial_number') or key
        else: return
        self.state.pinned = self.follower.pinned = pinned
        try: self.state.save()
        except OSError: pass
        if self.paused is not None:
            self.paused = None
            self.scan(list(self.devices.values()))  # the boards last found; no HID listing here
        self.follow()

    def disconnect(self):
        """Let go of every board (Keybard asks this before a firmware update), until a board
        arrives or one is chosen in the Board menu. Waits briefly for the readers to close."""
        workers = [b.worker for b in self.boards.values() if b.worker is not None]
        for worker in workers: worker.stop()
        deadline = time.monotonic() + 1.6
        stopped = all([worker.wait(max(0, int((deadline - time.monotonic()) * 1000))) for worker in workers])
        for worker in workers: self.retire(worker)
        self.boards.clear()
        self.paused = set(self.devices)
        with self.state.lock: self.state.session = secrets.token_hex(12)
        self.follow()
        return stopped

    def follow(self, now=None):
        """Pick the board on show (boards.py) and put its state where the overlay reads it."""
        if self.demo: return
        now = time.monotonic() if now is None else now
        shown_key, lender_key = self.follower.choose(self.boards, now)
        shown, lender = self.boards.get(shown_key), self.boards.get(lender_key)
        signature = (shown.key, shown.revision, lender.key if lender else None, lender.revision if lender else 0) if shown else None
        changed = signature != self.shown_signature
        with self.state.lock:
            state = self.state
            if changed:
                self.shown_signature = signature
                state.board = composite(shown, lender)
                state.layout_revision += 1
            state.selected_device = shown.key if shown else None
            state.shown_serial = (shown.serial or shown.key) if shown else None
            state.pointing_device = lender.key if lender else None
            pinned = self.follower.pinned_board(self.boards) if state.pinned is not None else None
            state.follow = 'auto' if state.pinned is None else (pinned.key if pinned else state.pinned)
            state.paused = self.paused is not None
            state.boards = [b.summary() for b in sorted(self.boards.values(), key=lambda b: b.order)]
            if shown is not None:
                state.active, state.default, state.valid = shown.active, shown.default, shown.valid
                state.matrix_available = shown.matrix_available
                state.pressed = list(shown.pressed) if state.config['highlightPressed'] else []
                if shown.modifiers is not None: state.modifiers = shown.modifiers
                state.modifiers_reported = shown.modifiers_reported
                state.status = shown.status if len(self.boards) < 2 else f'{shown.name} · {shown.status}'
            else:
                state.active, state.default, state.valid, state.pressed, state.matrix_available = 0, None, False, [], None
                state.modifiers_reported = None
                state.status = ('Disconnected by user' if self.paused is not None
                    else 'Waiting for the chosen board' if state.pinned is not None
                    else next((b.status for b in self.boards.values()), 'Waiting for a Svalboard'))
            # Remembered when chosen by use, not when it stands in for a board unplugged.
            if changed and shown is not None and shown.used and shown.keyed and shown.serial and shown.board.get('uid'):
                remembered = dict(serial=shown.serial, uid=shown.board['uid'])
                if remembered != state.remembered:
                    state.remembered = remembered; self.follower.preferred = shown.serial
                    try: state.save()
                    except OSError: pass
        if changed:
            self.pointing_pending = None; self.pointing_sides = {}; self.pointing_idle = None
            for board in self.boards.values(): self.track_pointing(board); self.track_polling(board)
            self.size_surface()
            self.publish_state()

    def profile(self, profile):
        board = self.board_of(self.sender())
        if board is None: return
        board.board = serialize_profile(profile)
        board.board['name'] = board.device.get('product_string') or profile.name
        board.ready, board.loading = True, False
        board.revision += 1
        self.track_pointing(board)
        self.follow()
        self.publish_state()

    def layers(self, snapshot):
        board = self.board_of(self.sender())
        if board is None or not board.ready or board.loading: return
        board.last_state = time.monotonic()
        board.active, board.default = snapshot.active, snapshot.default
        # Shift and Caps Lock come from this board alone when it reports them.
        board.modifiers = snapshot.modifiers
        board.modifiers_reported = snapshot.modifiers is not None
        mask = snapshot.active | (snapshot.default if snapshot.default is not None else self.state.config['manualDefault'])
        board.valid = not (mask >> len(board.board['keymap']))
        if not board.valid: board.status = 'Board refers to an unknown layer; reload the layout'
        if board.key == self.follower.shown:
            self.follow()
            self.publish_state()

    def pressed(self, snapshot):
        board = self.board_of(self.sender())
        if board is None: return
        generation, positions, sampled_at = snapshot
        if generation != board.generation: return
        board.matrix_available = positions is not None
        board.pressed = [row * 6 + col for row, col in positions] if positions is not None and board.valid and time.monotonic() - sampled_at <= .5 else []
        board.last_press = sampled_at
        if positions and board.ready: board.used = sampled_at
        shown = self.follower.shown
        self.follow()
        if board.key in (shown, self.follower.shown): self.publish_state()

    def status(self, status):
        board = self.board_of(self.sender())
        if board is None: return
        board.status = status
        if not status.startswith('Connected'):
            board.valid = False; board.pressed = []
            if status.startswith(('Connecting', 'Disconnected', 'Stopped')):
                board.ready = False; board.default = None
                self.follow()

    def want_sites(self, on):
        """SiteWatcher's hook: a board has a website rule now (on), or none has (off)."""
        if not sys.platform.startswith('linux'): return
        turned_on = self.accessibility.want(on) if self.accessibility is not None else False
        if on: print(f'{time.strftime("%H:%M:%S")} app rules: {linux_sites_line(turned_on)}', flush=True)

    def install_gnome(self):
        """Install and turn on the bundled GNOME extension (gnome.install), as the person: (ok, line)."""
        from . import gnome
        from .foreground import source
        src = source()
        ok, message = gnome.install(focus=src if isinstance(src, gnome.GnomeFocus) else None)
        log(f'app rules: {message}')
        return ok, message

    def turn_on_gnome(self):
        """The menu's Turn on App Layers for GNOME: off this thread, then says how it went."""
        threading.Thread(target=lambda: self.gnome_done.emit(*self.install_gnome()), daemon=True).start()

    def gnome_result(self, ok, message):
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(QMessageBox.Information if ok else QMessageBox.Warning, 'Keybard Overlay', message)
        box.setAttribute(Qt.WA_DeleteOnClose); box.show()
        self.gnome_box = box

    def check_gnome(self):
        """At start on GNOME on Wayland: bring an older copy of the extension up to the bundled one, and
        say in the log when App Layers can't see the window in front."""
        from . import gnome
        from .foreground import source
        try:
            updated = gnome.update_installed()
            if updated: log(f'app rules: {updated}')
            time.sleep(1.0)  # the extension's first FocusChanged
            src = source()
            state = gnome.status(src if isinstance(src, gnome.GnomeFocus) else None)
            if state != 'active': log(f'app rules: {gnome.LINES[state]}')
        except Exception as e: log(f'app rules: GNOME extension check failed: {e!r}')  # noqa: BLE001

    def poll_foreground(self):
        # A board with App Layers off applies no rule: nothing is read or sent for it.
        workers = [b.worker for b in self.boards.values()
                   if b.worker is not None and b.worker.app_rules and getattr(b.worker, 'app_layers_on', True)]
        if not workers:
            self.foreground_id = None
            self.site_watcher.set_wanted(False)
            return
        window, front, title = foreground_window()
        program = front[0] if front else None
        # Site rules: the host name in the browser in front, only if some board has a site rule.
        sites = [site for worker in workers for site in worker.sites]
        self.site_watcher.set_wanted(bool(sites))
        host = self.site_watcher.host_for(window, program, title) if sites and program else None
        if host is PENDING: return  # reading the address bar: the board keeps the app it has, for at most 150 ms
        for worker in workers:
            chosen = choose_id(program, host, worker.sites)
            worker.set_foreground(chosen)
        self.foreground_id = chosen
        if self.log_app_rules:
            # Testing: which rule is sent, never the address or the title.
            site = next((s for s, i in sites if i == chosen), None) if host else None
            line = f'site rule {site}' if site else f'program {program or "none"}'
            if sites and not site and window and is_browser(app_key(program)):
                line += ', the tab matches no site rule' if host else ', no address read'
                if not host and sys.platform.startswith('linux'):
                    line += LINUX_PROBLEMS.get(self.site_watcher.problem(), '')
            elif sites and not site and not window and program and is_browser(app_key(program)):
                line += ', no window to read (this desktop does not say which window is in front)'
            known = sorted({s for s, _ in sites})
            if (line, chosen, known) != self.logged_app:
                self.logged_app = (line, chosen, known)
                print(f'{time.strftime("%H:%M:%S")} app rules: sending {chosen:08X} ({line}); '
                      f'site rules on the board: {", ".join(known) or "none"}', flush=True)

    # Longer than this between ticks (100 ms) is logged: the overlay page pauses itself after 1.2 s without news.
    STALL = 1.0

    def note_stall(self, now):
        """After a gap between ticks (a sleep, or a slow step) the overlay page may have paused and
        dropped its layout: log it, and send the whole layout with the next state."""
        last, self.last_tick = getattr(self, 'last_tick', None), now
        if last is None or now - last <= self.STALL: return False
        log(f'Host was held up {now - last:.1f} s (a sleep, or a slow step); sending the overlay its whole state again')
        self.published_layout = -1
        return True

    def tick(self):
        now = time.monotonic()
        self.note_stall(now)
        for board in self.boards.values():
            if now - board.last_state > .6: board.valid = False; board.pressed = []
            if now - board.last_press > .5: board.pressed = []
        with self.state.lock:
            if self.demo and now - self.demo_at > .6: self.state.valid = False
            if now - self.state.practice_at > 2.5:
                self.state.practice_hidden = []; self.state.practice_target = None
        self.reap()
        self.follow(now)
        # What is on show changes outside follow() too: shown, collapsed, a page polling.
        for board in self.boards.values(): self.track_pointing(board); self.track_polling(board)
        self.status_action.setText(self.state.status[:65])
        self.firmware_action.setVisible(self.state.modifiers_reported is False)
        self.sync_menu()
        self.publish_state()

    def command(self, value):
        op = value['op']
        if op == 'configure':
            for board in self.boards.values():
                board.pressed = []; self.track_pointing(board); self.track_polling(board)
            with self.state.lock: self.state.pressed = []
            self.pointing_idle = None  # pointing may have been turned on: send the next report whatever it is
            self.size_surface()
            self.controls.reposition()   # the strip's position, or its anchor with the new size, may have changed
        elif op == 'show':
            if value['value']: self.controls.set_collapsed(False)
            self.state.visible = value['value']; self.surface.setVisible(value['value']); self.show_action.setChecked(value['value']); self.controls.setVisible(value['value'])
            self.pointing_idle = None  # the page mounts its pointing view again on show: send the next report whatever it is
            for board in self.boards.values(): self.track_pointing(board); self.track_polling(board)
        elif op == 'place': self.place()
        elif op == 'quit': QTimer.singleShot(300, self.app.quit)
        elif op == 'practice':
            with self.state.lock:
                self.state.practice_hidden = value['hidden']; self.state.practice_target = value['target']; self.state.practice_at = time.monotonic()
        elif op == 'scan': self.request_scan()
        elif op == 'connect': self.auto_connect = True; self.connect(value['id'])
        elif op == 'disconnect':
            self.disconnect()
        elif op in ('reload', 'refresh'):
            # The overlay page gets the whole layout with the next state, even if no board answers.
            self.published_layout = -1
            # Keybard doesn't say which board it changed: every board reads its layout again.
            for board in self.boards.values():
                if board.worker is None: continue
                if op == 'refresh' and board.ready:
                    # The current layout stays on show until the new one arrives.
                    board.worker.refresh()
                else:
                    board.valid, board.loading = False, True
                    board.worker.reload()
            self.follow()
        self.publish_state()

    def track_pointing(self, board):
        """Read a board's pointing motion: often while the overlay draws it (the shown board, and
        keyless boards whose devices it may borrow), now and then otherwise, to see it's in use."""
        if board.worker is None: return
        config = self.state.config
        has_module = board.board is None or bool(kinds(board.board))
        drawn = (config['showPointing'] or config['pointingPills']) and self.surface_shown()
        candidate = board.key in (self.follower.shown, self.follower.lender) or (board.board is not None and not board.keyed)
        # Watching motion only tells which board is in use: needed only while following one of several.
        board.worker.set_pointing_tracking(has_module and drawn and candidate, watch=has_module and self.following())

    def surface_shown(self):
        """Whether the overlay is on screen: shown, and not collapsed to its controls."""
        controls = getattr(self, 'controls', None)
        return self.state.visible and not (controls is not None and controls.collapsed)

    def following(self):
        """Whether the board in use picks the board on show: several boards, none pinned."""
        return self.state.pinned is None and len(self.boards) > 1

    # A page drawing the overlay polls /api/host/state with overlay=1 every 80 ms (about once a
    # second in a background tab): one that polled this recently is taken as showing it.
    POLL_SHOWN = 1.5

    def layer_shown(self, now=None):
        """Whether anything shows the shown board's layer: the overlay on screen, or a page
        drawing it (Keybard's ?hostOverlay page) polling the Overlay."""
        now = time.monotonic() if now is None else now
        return self.surface_shown() or now - self.state.polled_at < self.POLL_SHOWN

    def track_polling(self, board):
        """How often a board's reader reads its layer and held keys (device/schedule.py): fast
        while its layer is shown, with the matrix only while held keys are highlighted;
        otherwise slowly, sampling held keys only while they pick the board on show."""
        if board.worker is None: return
        on_show = board.key == self.follower.shown and self.layer_shown()
        held = on_show and self.state.config['highlightPressed']
        plan = (held, not held and self.following(), on_show)
        if plan != board.poll_plan:
            board.poll_plan = plan
            board.generation = board.worker.set_press_tracking(*plan)

    def pointing_motion(self, motion):
        """Motion from a board (or the demo): to the overlay at up to 60 Hz, from the board on
        show and, on its hands, a keyless board whose devices are borrowed."""
        sender = self.sender()
        if sender is not None and sender is self.demo_pointing: return self.forward_pointing(motion)
        board = self.board_of(sender)
        if board is None: return
        if motion_used(motion) and board.ready:
            board.used = board.moved = time.monotonic()
            self.follow()
        shown, lender = self.shown_board(), self.boards.get(self.follower.lender)
        lent = lent_sides(lender)
        if board is shown:
            sides = tuple(side for side in ('left', 'right') if side not in lent)
            if sides: self.forward_pointing(motion, sides, source=board.key)
        elif board is lender and shown is not None:
            self.forward_pointing(motion, lent, modes=not kinds(shown.board), source=board.key)

    def forward_pointing(self, motion, sides=('left', 'right'), modes=True, source=None):
        """Add this motion to what goes to the overlay next: dx and dy add up, the rest is the newest."""
        pending = self.pointing_pending
        if pending is None:
            pending = self.pointing_pending = dict(sniper=motion['sniper'], boost=motion['boost'], elapsedMs=0)
            for side in ('left', 'right'):
                pending[side] = dict(self.pointing_sides.get(side) or motion[side], dx=0, dy=0)
            self.pointing_source = source
        for side in sides:
            for key in ('dx', 'dy'): pending[side][key] += motion[side][key]
            for key in ('valid', 'touchValid', 'touchX', 'touchY', 'fingers', 'scrolling'): pending[side][key] = motion[side][key]
            for key in ('cpi', 'contacts'):  # the newest only: contacts are where the fingers are now
                if key in motion[side]: pending[side][key] = motion[side][key]
                else: pending[side].pop(key, None)
            self.pointing_sides[side] = dict(motion[side], dx=0, dy=0)
        if modes: pending['sniper'], pending['boost'] = motion['sniper'], motion['boost']
        # Velocity Scroll is a mode too: the newest state, and gone when the board stops sending it.
        if modes:
            if 'velocityScroll' in motion: pending['velocityScroll'] = motion['velocityScroll']
            else: pending.pop('velocityScroll', None)
        # The board's own time between reads, from one board only, or the overlay's speeds double.
        if source == self.pointing_source: pending['elapsedMs'] += motion.get('elapsedMs', 0)
        config = self.state.config
        now = time.monotonic()
        if now - self.pointing_sent < .015: return
        self.pointing_pending = None
        # Nothing is drawn while hidden or off, and the page starts its pointing state again on show,
        # so nothing counts as sent: the next report after show goes out.
        if not (self.state.visible and (config['showPointing'] or config['pointingPills'])):
            self.pointing_idle = None
            return
        if idle_motion(pending, getattr(self, 'pointing_idle', None)): return
        self.pointing_idle = idle_key(pending)
        self.pointing_sent = now
        self.surface.page().runJavaScript("window.dispatchEvent(new CustomEvent('keybard-host-pointing',{detail:" + json.dumps(pending, separators=(',', ':')) + "}))")

    def start_demo_pointing(self, velocity=False):
        """--demo-pointing: an illustration board with a left touchpad and a right trackball, rolling, sniper on.
        --demo-velocity: the same board with Velocity Scroll held on the trackball, its offset moving."""
        from dataclasses import replace
        from .device.model import demo_profile
        profile = replace(demo_profile(), pointing=(('left', 'touchpad'), ('right', 'trackball')))
        self.auto_connect = False
        self.disconnect()
        self.demo = True
        with self.state.lock:
            self.state.board = serialize_profile(profile); self.state.layout_revision += 1
            self.state.valid = True; self.state.status = 'Pointing demo (no board)'
        self.size_surface()
        self.demo_pointing = QTimer(self)
        started = time.monotonic()
        last = [started]
        self.demo_at = started

        def step():
            now = time.monotonic()
            self.demo_at = now
            with self.state.lock: self.state.valid = True
            motion = demo_motion(now - started, now - last[0], velocity); last[0] = now
            self.forward_pointing(motion)
        self.demo_pointing.timeout.connect(step)
        self.demo_pointing.start(16)
        self.publish_state()

    def shutdown(self):
        self.modifier_timer.stop(); self.modifier_reader.close()
        self.layout_timer.stop(); self.layout_hook.close(); self.layout_reader.close()
        self.foreground_timer.stop(); self.foreground_hook.close(); self.site_watcher.close()
        if self.demo_pointing is not None: self.demo_pointing.stop()
        self.scan_timer.stop(); self.timer.stop()
        if self.colors_panel is not None: self.colors_panel.close()
        workers = [b.worker for b in self.boards.values() if b.worker is not None] + self.retiring
        for worker in workers: worker.stop()
        for worker in workers: worker.wait(5000)
        self.server.shutdown(); self.server.server_close(); self.controls.close(); self.surface.close(); self.tray.hide()


def idle_key(pending):
    """What a pointing report says apart from its timing, when nothing moves or is touched;
    None for one with motion, a touch or Velocity Scroll held. Modes (sniper, boost, a hand
    set to scroll, Velocity Scroll's settings) are part of what it says."""
    if moving(pending): return None
    return json.dumps({k: v for k, v in pending.items() if k != 'elapsedMs'}, sort_keys=True, separators=(',', ':'))


def idle_motion(pending, last_idle):
    """Whether this report can be left out: nothing moves, nothing is touched, and the overlay
    was last sent exactly this. Boards are read about 60 times a second while the overlay draws
    their pointing devices; sending each still report too woke the overlay page 60 times a second
    for nothing. The first still report after motion is still sent, so the page sees it stop."""
    key = idle_key(pending)
    return key is not None and key == last_idle


LINUX_PROBLEMS = {
    'no-bus': ' (no AT-SPI accessibility bus)',
    'not-found': ' (no address bar on the accessibility bus; a Chrome-based browser started before '
                 'accessibility was on needs a restart)',
}


def linux_sites_line(turned_on=False):
    """One line for the log when a board first has a website rule on Linux: whether addresses can
    be read, and if not, why (browsers then count as their program)."""
    from .foreground import linux_sites
    state, reason = linux_sites()
    if state != 'ready': return f'website rules are off on this desktop: {reason}; browsers count as their program'
    line = "website rules read the browser's address through AT-SPI"
    if turned_on: line += '; accessibility turned on for them (restart Chrome-based browsers already open)'
    return line


def running_mode(url):
    """True/False for a running host's paranoid mode, None if it can't be told."""
    from urllib.request import urlopen
    try:
        with urlopen(url + 'api/host/bootstrap', timeout=2) as r: return json.load(r).get('paranoid') is True
    except (OSError, ValueError): return None


def refuse(message, title='Keybard Overlay (paranoid mode)'):
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.critical(None, title, message)


KEYBARD_URL = 'https://keybard.svalboard.com/#overlay'


def controls_url(paranoid, local_url, keybard_url=KEYBARD_URL):
    """Where Open Keybard goes: the website's Overlay page, or in paranoid mode the
    Keybard Paranoid this host serves itself, since paranoid mode trusts no website."""
    return local_url if paranoid else keybard_url


def open_paranoid(url):
    profile = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / 'paranoid-browser-profile'
    if not open_contained(url, profile):
        refuse('Keybard Paranoid needs Google Chrome or Microsoft Edge, which were not found. Nothing was opened.')


def quit_on_signals(app, platform=None):
    """Linux and macOS: Ctrl+C in the terminal, or a plain kill, quits cleanly. Python only
    sees a signal between bytecodes, so a timer wakes it while Qt's event loop runs."""
    if (platform or sys.platform) == 'win32': return None
    import signal
    # SIGHUP too (a logout): Quit turns accessibility off again if website rules turned it on.
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP): signal.signal(sig, lambda *_: app.quit())
    timer = QTimer(app); timer.timeout.connect(lambda: None); timer.start(300)
    return timer


def instance_name(instance):
    """The Qt application name, which names the settings folder and the lock. A test instance
    gets its own, so it never hands off to, asks to quit, or shares files with the installed one."""
    if instance is None: return 'Keybard Host'
    if not instance or not all(c.isalnum() or c in '-_' for c in instance) or len(instance) > 32:
        raise SystemExit('--instance takes a short name of letters, digits, - and _')
    return f'Keybard Host {instance}'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=5178)
    parser.add_argument('--no-open', action='store_true')
    parser.add_argument('--assets', type=Path, default=Path(__file__).resolve().parent.parent / 'web')
    parser.add_argument('--settings', type=Path)
    parser.add_argument('--allow-origin', action='append', default=[], help='extra hosted Keybard origin allowed to use the host API (testing)')
    parser.add_argument('--paranoid', action='store_true', help='serve Keybard Paranoid and accept no website origins')
    parser.add_argument('--keybard-url', default=KEYBARD_URL, help='Keybard page that Open Keybard opens (testing)')
    parser.add_argument('--demo-pointing', action='store_true', help='review: an illustration board with pointing devices, rolling, sniper on (no board needed)')
    parser.add_argument('--demo-velocity', action='store_true', help='review: --demo-pointing with Velocity Scroll held on the trackball, its offset moving')
    parser.add_argument('--show-pointing', action='store_true', help='review: turn on Show pointing devices for this run, without saving it')
    parser.add_argument('--instance', help='testing: run as a separate Keybard Host with its own settings, lock and browser data '
                        '(under "Keybard Host <name>"), alongside an installed one; use with --port and --no-open')
    parser.add_argument('--only-board', action='append', default=[], metavar='SERIAL', help='testing: use only the board with this serial '
                        'number (sval:...), never any other; repeat for more')
    parser.add_argument('--log-app-rules', action='store_true', help='testing: print each app rule ID sent to the board, with the site rule '
                        'or program it stands for (never an address or a window title)')
    parser.add_argument('--probe-sites', action='store_true', help='Linux: check that website rules can read the browser address '
                        '(prints only the host name), then exit')
    parser.add_argument('--install-gnome-extension', action='store_true', help="GNOME on Wayland: install and turn on Keybard Overlay's "
                        'GNOME extension, which tells it which window is in front for App Layers, then exit')
    parser.add_argument('--diagnose', action='store_true', help='print a report of the system, display session, Qt and the boards it can see, then exit')
    args = parser.parse_args()
    if args.probe_sites:
        from .atspi import probe
        raise SystemExit(probe())
    if args.install_gnome_extension:
        from .gnome import install
        ok, message = install()
        print(message)
        raise SystemExit(0 if ok else 1)
    if args.diagnose:
        from .diagnose import report
        print(report(), end='')
        return
    if args.paranoid:
        if args.allow_origin: parser.error('--paranoid accepts no extra origins')
        if args.assets == parser.get_default('assets'): args.assets = args.assets.parent / 'web-paranoid'
    # 'Keybard Host' is the app's earlier name. It names the settings folder and the lock,
    # so keep it: settings carry over, and an older copy and this one never run at once.
    app = QApplication(sys.argv[:1]); app.setApplicationName(instance_name(args.instance)); app.setQuitOnLastWindowClosed(False)
    hide_dock_icon()  # macOS: a menu bar app, without a Dock icon
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    folder.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(folder / 'host.lock')); lock.setStaleLockTime(0)
    url = f'http://127.0.0.1:{args.port}/'
    if not lock.tryLock(0):
        if args.paranoid:
            # Never hand a paranoid start over to a normal host that trusts websites.
            if running_mode(url) is not True:
                return refuse(f'Another Keybard Overlay is already running and could not be confirmed to be in paranoid mode on port {args.port}. Quit it from the tray icon, then run Start-Paranoid again.')
            return open_paranoid(url)
        # A paranoid host only ever opens in the contained browser profile.
        if running_mode(url) is True: return open_paranoid(url)
        # Another normal Overlay holds the lock: same build, show its controls; another build, ask it to quit.
        outcome = hand_off(url, build_info(), lambda: lock.tryLock(100))
        if outcome.action == 'open':
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(controls_url(False, url, args.keybard_url))); return
        if outcome.action == 'refuse':
            try: print(outcome.message, flush=True)
            except (OSError, UnicodeError): pass
            try: refuse(outcome.message, 'Keybard Overlay')
            except Exception: pass
            sys.exit(REFUSED)
        # 'start': the old one quit and this start now holds the lock.
    if not (args.assets / 'index.html').exists(): raise SystemExit('Build Keybard web assets before starting the host.')
    if not args.paranoid:
        problem = web_base_problem((args.assets / 'index.html').read_text(encoding='utf-8', errors='replace'))
        if problem:
            # A blank overlay with no word why is worse than not starting.
            print(problem, file=sys.stderr)
            return refuse(f'Keybard Overlay will not start: {problem}.', 'Keybard Overlay')
    page = None
    if args.paranoid:
        try: page = load_paranoid_page(args.assets)
        except (OSError, ValueError) as e: return refuse(f'Paranoid mode will not start: {e}.')
    state = HostState(args.settings or folder / 'preferences.json')
    set_log_file(folder / 'overlay.log')
    log(f'Keybard Overlay started: {build_label(build_info())}')
    if sys.platform.startswith('linux') and os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'):
        # Hyprland ignores the empty input region Qt sets for WindowTransparentForInput on
        # top-level windows (hyprwm/Hyprland#11834), so click-through needs a no-focus rule.
        log('Hyprland detected: to let clicks pass through the overlay, add this to the Hyprland '
            'config and reload it:  windowrule = nofocus, title:^(Keybard \u00b7 Overlay)$')
        log('With any Glassy option on (Appearance > Glassy bar/dock/windows) the compositor '
            'backdrop-blurs the desktop through the transparent overlay; keep it clear with: '
            'windowrule = noblur, title:^(Keybard \u00b7 Overlay)$ and windowrule = noblur, '
            'title:^(Keybard \u00b7 Overlay controls)$')
    host = Host(app, args.assets, state, args.port, args.allow_origin, args.paranoid, page, log_app_rules=args.log_app_rules, only_boards=args.only_board)
    host.keybard_url = args.keybard_url
    if args.show_pointing: state.config['showPointing'] = True
    if args.demo_pointing or args.demo_velocity: host.start_demo_pointing(velocity=args.demo_velocity)
    if not args.no_open: host.open_controls()
    quit_on_signals(app)
    sys.exit(app.exec())

if __name__ == '__main__': main()
