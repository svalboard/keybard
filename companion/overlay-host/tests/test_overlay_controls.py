"""Native window input boundaries and overlay control actions."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PySide6.QtCore import Qt, QPoint, QPointF
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from keybard_host.__main__ import Surface, OverlayControls
    AVAILABLE = True
except ImportError:
    AVAILABLE = False

@unittest.skipUnless(AVAILABLE, 'Requires the native Qt WebEngine runtime')
class OverlayControlsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.surface = Surface(5178)
        self.calls = []
        self.controls = OverlayControls(self.surface, lambda: self.calls.append('open'))
        # Historical close semantics (hide, no quit) for every test; close-to-quit is
        # covered by its own test. Kept patched through tearDown, which also closes.
        import keybard_host.__main__ as om
        self._reachable = om.tray_is_reachable
        om.tray_is_reachable = lambda platform=None: True

    def tearDown(self):
        self.controls.close(); self.surface.close()
        self.controls.deleteLater(); self.surface.deleteLater()
        self.app.processEvents()
        import keybard_host.__main__ as om
        om.tray_is_reachable = self._reachable

    def test_overlay_passes_every_click_through_and_handle_stays_interactive(self):
        self.surface.pass_clicks_through()
        self.assertTrue(self.surface.windowFlags() & Qt.WindowTransparentForInput)
        self.assertTrue(self.surface.mask().isEmpty())
        self.assertFalse(self.controls.windowFlags() & Qt.WindowTransparentForInput)
        self.assertFalse(self.controls.handle.testAttribute(Qt.WA_TransparentForMouseEvents))

    def test_control_menu_has_open_and_capital_letters(self):
        actions = [a for a in self.controls.more.menu().actions() if not a.isSeparator()]
        self.assertEqual([a.text() for a in actions], ['Open Keybard', 'Capital letters', 'Adaptive contrast', 'Place at bottom', 'Reload board layout', 'Quit Keybard Overlay'])
        from keybard_host import backdrop
        self.assertEqual(self.controls.adaptive.isVisible(), backdrop.supported())
        actions[0].trigger()
        self.assertEqual(self.calls, ['open'])

    def test_capital_letters_is_a_checkable_toggle(self):
        values = []
        controls = OverlayControls(self.surface, lambda: None, set_capitals=lambda v: values.append(v))
        try:
            self.assertTrue(controls.capitals.isCheckable())
            controls.capitals.trigger(); controls.capitals.trigger()
            self.assertEqual(values, [True, False])
        finally:
            controls.close(); controls.deleteLater()

    def test_collapse_leaves_only_the_controls_and_expand_restores(self):
        self.surface.show()
        button = self.controls.collapser
        self.assertEqual(button.accessibleName(), 'Collapse overlay')
        button.click()
        self.assertTrue(self.controls.collapsed)
        self.assertTrue(self.surface.isHidden())
        self.assertFalse(self.controls.resizer.isEnabled())
        self.assertEqual(button.accessibleName(), 'Expand overlay')
        button.click()
        self.assertFalse(self.controls.collapsed)
        self.assertFalse(self.surface.isHidden())
        # Window opacity puts the overlay on a slower Windows update path (stale frames).
        self.assertEqual(self.surface.windowOpacity(), 1)
        self.assertTrue(self.controls.resizer.isEnabled())

    def test_collapsed_overlay_still_moves_with_its_handle(self):
        # Collapsed, the grip drags the visible controls; the hidden overlay follows them, and
        # expanding shows it under the controls where they were dropped, with no jump.
        self.surface.show(); self.controls.show()
        self.surface.resize(400, 200); self.surface.move(200, 300); self.app.processEvents()
        self.controls.set_collapsed(True); self.app.processEvents()
        controls_before = self.controls.pos()
        handle = self.controls.handle
        handle.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(4,4), QPointF(200,200), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        handle.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(24,14), QPointF(220,210), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        self.app.processEvents()
        self.assertEqual(self.controls.pos(), controls_before + QPoint(20,10))
        self.controls.set_collapsed(False); self.app.processEvents()
        self.assertEqual(self.controls.pos(), controls_before + QPoint(20,10))
        self.assertEqual(self.surface.x() + self.surface.width(), self.controls.x() + self.controls.width())
        self.assertEqual(self.surface.y(), self.controls.y() + self.controls.height() + 4)

    def test_controls_moved_away_by_the_system_return_over_the_overlay(self):
        # Windows moves each window on its own when displays change (a monitor waking): the
        # controls landed elsewhere and stayed there until the overlay itself moved.
        from types import SimpleNamespace
        from keybard_host.__main__ import Host
        self.surface.show(); self.controls.show()
        self.surface.resize(400, 200); self.surface.move(200, 300); self.app.processEvents()
        home = self.controls.pos()
        self.assertEqual(home, QPoint(200 + 400 - self.controls.width(), 300 - self.controls.height() - 4))
        self.controls.move(20, 20); self.app.processEvents()
        Host.keep_overlay(SimpleNamespace(surface=self.surface, controls=self.controls, keep_hyprland_anchor=lambda: None, keep_same_workspace=lambda: None))
        self.app.processEvents()
        self.assertEqual(self.controls.pos(), home)
        self.assertFalse(self.controls.keep_anchored())   # in place: nothing to do

    def test_collapsed_controls_are_not_pulled_back(self):
        # Collapsed, the controls lead and the hidden overlay follows them.
        self.surface.show(); self.controls.show()
        self.surface.resize(400, 200); self.surface.move(200, 300); self.app.processEvents()
        self.controls.set_collapsed(True); self.app.processEvents()
        self.controls.move(50, 60); self.app.processEvents()
        self.assertFalse(self.controls.keep_anchored())
        self.assertEqual(self.controls.pos(), QPoint(50, 60))

    def test_strip_position_choices_anchor_the_controls(self):
        # The strip sits at the overlay's corner or, in the center position, at the y the
        # board's finger/thumb gap gives (here: no board, so the fallback low center),
        # horizontally centered.
        self.surface.show(); self.controls.show()
        self.surface.resize(400, 200); self.surface.move(200, 300); self.app.processEvents()
        w, h = self.controls.width(), self.controls.height()
        expected = {
            'topleft': (200, 300 - h - 4),
            'topright': (200 + 400 - w, 300 - h - 4),
            'bottomleft': (200, 300 + 200 + 4),
            'bottomright': (200 + 400 - w, 300 + 200 + 4),
            'center': (200 + 400 // 2 - w // 2, 300 + 200 * 0.7 - h // 2),
        }
        for position, (x, y) in expected.items():
            self.controls.get_position = lambda p=position: p
            self.controls.reposition(); self.app.processEvents()
            self.assertEqual(self.controls.pos(), QPoint(x, y), position)

    def test_strip_center_position_uses_the_board_gap(self):
        self.surface.show(); self.controls.show()
        self.surface.resize(400, 200); self.surface.move(200, 300); self.app.processEvents()
        w, h = self.controls.width(), self.controls.height()
        self.controls.get_position = lambda: 'center'
        self.controls.get_center_y = lambda: 460   # the finger/thumb band's center
        self.controls.reposition(); self.app.processEvents()
        self.assertEqual(self.controls.pos(), QPoint(200 + 400 // 2 - w // 2, 460 - h // 2))

    def test_strip_position_choice_is_saved_and_applied(self):
        from keybard_host.__main__ import Host
        saved, moved = [], []
        host = SimpleNamespace(set_flag=lambda name, value: saved.append((name, value)),
            controls=SimpleNamespace(reposition=lambda: moved.append(1)))
        Host.set_strip_position(host, 'Center')
        self.assertEqual(saved, [('stripPosition', 'center')])
        self.assertEqual(moved, [1])

    def test_closing_the_strip_quits_the_host_where_no_tray_can_rescue_it(self):
        # Where the tray can't be reached, the strip is the only way in, so closing it must
        # end the Host. Where a tray can bring the strip back, closing just hides it.
        import keybard_host.__main__ as om
        quits = []
        saved = om.tray_is_reachable
        try:
            controls = OverlayControls(self.surface, lambda: None, quit=lambda: quits.append(1))
            controls.show(); self.app.processEvents()
            om.tray_is_reachable = lambda platform=None: False
            controls.close(); self.app.processEvents()
            self.assertEqual(quits, [1])
            quits.clear()
            controls2 = OverlayControls(self.surface, lambda: None, quit=lambda: quits.append(1))
            controls2.show(); self.app.processEvents()
            om.tray_is_reachable = lambda platform=None: True
            controls2.close(); self.app.processEvents()
            self.assertEqual(quits, [])
            self.assertFalse(controls2.isVisible())
        finally:
            om.tray_is_reachable = saved
        controls2.deleteLater()

    def test_tray_is_reachable_branches(self):
        import keybard_host.__main__ as om
        om.tray_is_reachable = self._reachable   # setUp patches the module; test the real one
        # Windows/macOS: the tray (or menu bar) is a platform guarantee.
        self.assertTrue(om.tray_is_reachable(platform='win32'))
        self.assertTrue(om.tray_is_reachable(platform='darwin'))
        # Wayland: only when this process has registered a StatusNotifierItem on the session
        # bus - Qt reports the tray as available even when no bar ever shows the icon.
        import subprocess as real_subprocess
        class sub:
            TimeoutExpired = real_subprocess.TimeoutExpired
            def __init__(self, result=None, error=None): self.result, self.error = result, error
            def run(self, *args, **kwargs):
                if self.error: raise self.error
                return self.result
        saved = om.subprocess
        try:
            with patch.dict(os.environ, {'XDG_SESSION_TYPE': 'wayland'}):
                om.subprocess = sub(error=OSError('no busctl'))
                self.assertFalse(om.tray_is_reachable(platform='linux'))   # no busctl
                om.subprocess = sub(result=SimpleNamespace(stdout='org.freedesktop.DBus\n'))
                self.assertFalse(om.tray_is_reachable(platform='linux'))   # no item of ours
                stdout = 'org.kde.StatusNotifierItem-%d-1\n' % os.getpid()
                om.subprocess = sub(result=SimpleNamespace(stdout=stdout))
                self.assertTrue(om.tray_is_reachable(platform='linux'))    # the bar shows it
        finally:
            om.subprocess = saved
        # X11: Qt's own answer (it talks to the XEmbed tray manager directly).
        saved = om.QSystemTrayIcon
        try:
            class fake_tray:
                @staticmethod
                def isSystemTrayAvailable(): return True
            om.QSystemTrayIcon = fake_tray
            with patch.dict(os.environ, {'XDG_SESSION_TYPE': 'x11'}):
                self.assertTrue(om.tray_is_reachable(platform='linux'))
        finally:
            om.QSystemTrayIcon = saved

    def test_the_tray_brings_back_a_closed_controls_strip(self):
        # Where a tray exists, closing the strip hides it; the tray's Show controls strip
        # is the way back.
        import keybard_host.__main__ as om
        from keybard_host.__main__ import Host
        self.surface.show(); self.controls.show(); self.app.processEvents()
        saved = om.tray_is_reachable
        try:
            om.tray_is_reachable = lambda platform=None: True   # closing hides, doesn't quit
            self.controls.close(); self.app.processEvents()
        finally:
            om.tray_is_reachable = saved
        self.assertFalse(self.controls.isVisible())
        Host.show_controls_strip(SimpleNamespace(controls=self.controls))
        self.app.processEvents()
        self.assertTrue(self.controls.isVisible())

    def test_strip_center_y_sits_between_finger_and_thumb_clusters(self):
        # The board's keys in key units: fingers 0..4.5, thumbs 5.5..7.5, x 0..25 - a
        # 1008x308 surface maps the page's viewBox 1:1, so the band's center (5.0u) is at y=200.
        from keybard_host.__main__ import Host
        def key(x, y, row, h=1): return {'row': row, 'col': 0, 'x': x, 'y': y, 'w': 1, 'h': h}
        # Left hand: matrix rows 0-4, right hand 5-9, like a real Svalboard; the thumb
        # clusters of both hands reach y=7.5.
        layout = {str(i): k for i, k in enumerate([
            key(0, 0, 1), key(0, 1, 2), key(0, 2, 3), key(0, 3.5, 4), key(8, 5.5, 0), key(8, 6.5, 1),
            key(24, 0, 6), key(24, 1, 7), key(24, 2, 8), key(24, 3.5, 9), key(17, 5.5, 5), key(17, 6.5, 6)])}
        def host_for(board, hands='Both'):
            return SimpleNamespace(state=SimpleNamespace(board=board, config={'hands': hands}),
                surface=SimpleNamespace(width=lambda: 1008, height=lambda: 308, y=lambda: 50))
        self.assertEqual(Host.strip_center_y(host_for({'keylayout': layout})), 50 + 200)
        # One hand: the viewBox narrows, but the band's y is untouched.
        self.assertEqual(Host.strip_center_y(host_for({'keylayout': layout}, hands='Left')), 50 + 200)
        # No board, or no band: the anchor falls back.
        self.assertIsNone(Host.strip_center_y(host_for(None)))
        self.assertIsNone(Host.strip_center_y(host_for({'keylayout': dict(list(layout.items())[:4])})))

    def test_controls_stay_on_screen_when_the_overlay_is_stranded_below_it(self):
        # A display change can leave the overlay below every screen: its controls stay reachable.
        self.surface.show(); self.controls.show()
        area = self.surface.screen().availableGeometry()
        self.surface.resize(400, 200); self.surface.move(200, area.bottom() + 500); self.app.processEvents()
        self.controls.keep_anchored(); self.app.processEvents()
        self.assertLessEqual(self.controls.geometry().bottom(), area.bottom())

    def test_handle_drags_surface_even_in_click_through(self):
        with patch('keybard_host.__main__.hyprland_enabled', return_value=False):
            self.surface.pass_clicks_through()
            self.surface.move(100, 100)
            before = self.surface.pos()
            handle = self.controls.handle
            handle.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(4,4), QPointF(200,200), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            handle.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(24,14), QPointF(220,210), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
            self.assertEqual(self.surface.pos(), before + QPoint(20,10))
            handle.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(24,14), QPointF(220,210), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
            self.assertIsNone(handle.offset)

    def test_handle_asks_hyprland_to_move_the_overlay(self):
        # A nofocus click-through window can't be grabbed for a pointer move, so on Hyprland the
        # grip asks the compositor to shift the surface; the remainder flushes on release.
        moves = []
        with patch('keybard_host.__main__.hyprland_enabled', return_value=True), \
             patch('keybard_host.__main__.hyprland_move', side_effect=lambda dx, dy: moves.append((dx, dy))):
            self.surface.move(100, 100)
            before = self.surface.pos()
            handle = self.controls.handle
            handle.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(4,4), QPointF(200,200), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
            handle.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(24,14), QPointF(220,210), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
            handle.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, QPointF(30,20), QPointF(226,216), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
            handle.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, QPointF(30,20), QPointF(226,216), Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
        self.assertEqual(sum(dx for dx, _ in moves), 26)
        self.assertEqual(sum(dy for _, dy in moves), 16)
        self.assertEqual(self.surface.pos(), before)  # the grip never moved it via Qt

    def test_keep_same_workspace_brings_the_overlay_to_the_strip(self):
        # The user moves the five-button strip to another workspace: the overlay follows it,
        # and the strip is re-anchored over the overlay afterwards.
        from keybard_host.__main__ import Host
        moved = []
        host = SimpleNamespace(_ws_seen=None,
            controls=SimpleNamespace(reposition=lambda: moved.append('reposition')))
        with (patch('keybard_host.__main__.hyprland_enabled', return_value=True),
              patch('keybard_host.__main__.hyprland_workspaces', return_value=('Mon:1', 'Mon:3')),
              patch('keybard_host.__main__.hyprland_move_window', side_effect=lambda m, ws: moved.append((m, ws)))):
            Host.keep_same_workspace(host)   # first sighting: the strip leads
        self.assertEqual(moved, [('^Keybard .* Overlay$', 'Mon:3'), 'reposition'])

    def test_keep_same_workspace_brings_the_strip_to_a_moved_overlay(self):
        from keybard_host.__main__ import Host
        moved = []
        host = SimpleNamespace(_ws_seen=('Mon:2', 'Mon:2'),
            controls=SimpleNamespace(reposition=lambda: moved.append('reposition')))
        with (patch('keybard_host.__main__.hyprland_enabled', return_value=True),
              patch('keybard_host.__main__.hyprland_workspaces', return_value=('Mon:4', 'Mon:2')),
              patch('keybard_host.__main__.hyprland_move_window', side_effect=lambda m, ws: moved.append((m, ws)))):
            Host.keep_same_workspace(host)
        self.assertEqual(moved, [('controls$', 'Mon:4'), 'reposition'])

    def test_keep_same_workspace_leaves_agreeing_or_hidden_windows_alone(self):
        from keybard_host.__main__ import Host
        for pair in (('Mon:2', 'Mon:2'), ('', 'Mon:2'), ('Mon:2', '')):
            host = SimpleNamespace(_ws_seen=pair, controls=SimpleNamespace(reposition=lambda: None))
            with (patch('keybard_host.__main__.hyprland_enabled', return_value=True),
                  patch('keybard_host.__main__.hyprland_workspaces', return_value=pair),
                  patch('keybard_host.__main__.hyprland_move_window', side_effect=lambda m, ws: self.fail('no move expected'))):
                Host.keep_same_workspace(host)
        # Off Hyprland, or when the compositor can't be asked, nothing happens.
        host = SimpleNamespace(_ws_seen=None, controls=SimpleNamespace(reposition=lambda: None))
        with (patch('keybard_host.__main__.hyprland_enabled', return_value=False),
              patch('keybard_host.__main__.hyprland_workspaces', side_effect=lambda: self.fail('not asked'))):
            Host.keep_same_workspace(host)
        with (patch('keybard_host.__main__.hyprland_enabled', return_value=True),
              patch('keybard_host.__main__.hyprland_workspaces', return_value=None)):
            Host.keep_same_workspace(host)
        self.assertIsNone(host._ws_seen)

    def test_hyprland_workspaces_parses_the_probe(self):
        from keybard_host.__main__ import hyprland_workspaces, hyprland_positions
        import keybard_host.__main__ as m
        probe = Path(tempfile.gettempdir()) / f'keybard-host-ws-{os.environ["HYPRLAND_INSTANCE_SIGNATURE"]}'
        # One line per window, overlay first: '<workspace> <x> <y>'; a hidden window is '-'.
        probe.write_text('Mon A:2 100 200\nMon A:3 140 200', encoding='ascii')
        class R: returncode = 0
        with patch.object(m.subprocess, 'run', return_value=R):
            self.assertEqual(hyprland_workspaces(), ('Mon A:2', 'Mon A:3'))
            self.assertEqual(hyprland_positions(), ((100, 200), (140, 200)))
        probe.write_text('-\nMon A:3 140 200', encoding='ascii')
        with patch.object(m.subprocess, 'run', return_value=R):
            self.assertEqual(hyprland_workspaces(), ('', 'Mon A:3'))
            self.assertIsNone(hyprland_positions())
        probe.write_text('only-one-line', encoding='ascii')
        with patch.object(m.subprocess, 'run', return_value=R):
            self.assertIsNone(hyprland_workspaces())
        with patch.object(m.subprocess, 'run', side_effect=OSError):
            self.assertIsNone(hyprland_workspaces())
        class E: returncode = 1
        with patch.object(m.subprocess, 'run', return_value=E):
            self.assertIsNone(hyprland_workspaces())

    def test_keep_hyprland_anchor_nudges_a_detached_strip(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from keybard_host.__main__ import Host
        def host_for(overlay_at, strip_at, collapsed=False):
            # Surface at Qt (100, 0) with 400x200; the topright anchor puts the 136x24 strip
            # at (364, -28): the expected offset from the overlay is (264, -28).
            return SimpleNamespace(controls=SimpleNamespace(collapsed=collapsed, anchor=lambda: QPoint(364, -28)),
                surface=SimpleNamespace(x=lambda: 100, y=lambda: 0))
        with patch('keybard_host.__main__.hyprland_enabled', return_value=True), \
             patch('keybard_host.__main__.hyprland_positions', return_value=((100, 0), (364, -28))), \
             patch('keybard_host.__main__.hyprland_nudge', return_value=True) as nudge:
            Host.keep_hyprland_anchor(host_for(None, None))
            self.assertEqual(nudge.call_args, None)   # already anchored: left alone
            Host.keep_hyprland_anchor(host_for(None, None, collapsed=True))
            self.assertEqual(nudge.call_args, None)   # collapsed: the controls lead
        with patch('keybard_host.__main__.hyprland_enabled', return_value=True), \
             patch('keybard_host.__main__.hyprland_positions', return_value=None), \
             patch('keybard_host.__main__.hyprland_nudge', return_value=True) as nudge:
            Host.keep_hyprland_anchor(host_for(None, None))
            self.assertEqual(nudge.call_args, None)   # Hyprland unreadable: stay put
        with patch('keybard_host.__main__.hyprland_enabled', return_value=True), \
             patch('keybard_host.__main__.hyprland_positions', return_value=((100, 0), (500, 200))), \
             patch('keybard_host.__main__.hyprland_nudge', return_value=True) as nudge:
            Host.keep_hyprland_anchor(host_for(None, None))
            # Actual offset (400, 200); nudge the strip by the difference, leaving the overlay.
            self.assertEqual(nudge.call_args, (('controls$', -136, -228), {}))

    def test_layer_changes_publish_immediately_without_an_http_poll(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from keybard_host.__main__ import Host
        state = {'layoutRevision': 1, 'active': 0}
        page = SimpleNamespace(runJavaScript=Mock())
        host = SimpleNamespace(state=SimpleNamespace(snapshot=lambda revision: dict(state)),
            surface=SimpleNamespace(page=lambda: page), published_layout=-1, published_state=None, last_publish=0)
        with patch('keybard_host.__main__.time.monotonic', return_value=10):
            Host.publish_state(host)
            Host.publish_state(host)
            self.assertEqual(page.runJavaScript.call_count, 1)
            state['active'] = 4
            Host.publish_state(host)
            self.assertEqual(page.runJavaScript.call_count, 2)
            self.assertIn('"active":4', page.runJavaScript.call_args.args[0])
        with patch('keybard_host.__main__.time.monotonic', return_value=10.3):
            Host.publish_state(host)
            self.assertIn('keybard-host-heartbeat', page.runJavaScript.call_args.args[0])

    def test_resize_handle_scales_from_the_drag_and_saves_on_release(self):
        calls = []
        self.controls.close()
        self.controls = OverlayControls(self.surface, lambda: None, lambda: 100, lambda scale, final: calls.append((scale, final)))
        self.surface.setFixedSize(1000, 300)
        handle = self.controls.resizer
        press = lambda kind, x, y, button, buttons: QMouseEvent(kind, QPointF(4,4), QPointF(x,y), button, buttons, Qt.NoModifier)
        handle.mousePressEvent(press(QMouseEvent.MouseButtonPress, 500, 500, Qt.LeftButton, Qt.LeftButton))
        # 200 px right on a 1000 px overlay: 20% bigger.
        handle.mouseMoveEvent(press(QMouseEvent.MouseMove, 700, 500, Qt.NoButton, Qt.LeftButton))
        # Up grows it too: 150 px on a 300 px overlay, capped at the largest size.
        handle.mouseMoveEvent(press(QMouseEvent.MouseMove, 500, 350, Qt.NoButton, Qt.LeftButton))
        # Down and left shrinks it, no smaller than the smallest size.
        handle.mouseMoveEvent(press(QMouseEvent.MouseMove, 0, 500, Qt.NoButton, Qt.LeftButton))
        handle.mouseReleaseEvent(press(QMouseEvent.MouseButtonRelease, 0, 500, Qt.LeftButton, Qt.NoButton))
        self.assertEqual(calls, [(120, False), (150, False), (50, False), (50, True)])
        self.assertIsNone(handle.start)
