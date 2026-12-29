# Keybard Overlay for Linux (test build)

Keybard Overlay shows your Svalboard layout as a see-through overlay on your desktop. It follows the layer you're on, so you can glance at it while you type in any app. It sits in the system tray and only reads from the keyboard: it never changes your layout, flashes firmware or records what you type.

This is a **test build** for Linux. Thank you for trying it. Please run through the checklist below and send back your notes and one report file.

## What you need

- A 64-bit x86 PC (x86_64) running a desktop Linux from 2021 or later: Ubuntu 22.04+, Debian 12+, Fedora 36+, Linux Mint 21+, Arch or similar (glibc 2.34 or later).
- An X11 or Wayland desktop session.
- Google Chrome, Microsoft Edge or Chromium, to open Keybard and connect it to the overlay. Firefox has no WebHID.

Python, Qt and everything else come with the package. You don't need pip, and you don't need admin rights to run it. Admin rights are only needed once, for the board permission step below.

## 1. Let your user read the board (once)

Linux lets only root open a keyboard's raw HID interface by default. This udev rule gives the logged-in user access to Svalboards only (USB vendor ID `303a`, product IDs `4044` to `404d`).

From the folder with the files, run:

```sh
sudo ./install-udev-rule.sh
```

Then unplug the board and plug it back in.

<details><summary>Or install the rule by hand</summary>

```sh
sudo cp 60-svalboard.rules /etc/udev/rules.d/
sudo udevadm control --reload
sudo udevadm trigger --subsystem-match=hidraw
```

</details>

## 2. Start Keybard Overlay

Pick **one** of the two downloads. Both contain the same app.

**AppImage** (one file):

```sh
chmod +x KeybardOverlay-x86_64.AppImage
./KeybardOverlay-x86_64.AppImage
```

If it says something about FUSE, run it as `./KeybardOverlay-x86_64.AppImage --appimage-extract-and-run` instead, or use the `.tar.gz`.

**Folder** (`.tar.gz`):

```sh
tar -xzf KeybardOverlay-Linux-x86_64.tar.gz
cd KeybardOverlay
./keybard-overlay
```

The Svalboard icon appears in the system tray, and Keybard opens in your browser at its Overlay dialog. Click **Connect** there. If the browser asks whether the site may access apps on this device, allow it.

To put Keybard Overlay in your app menu, run it once with `--install-desktop-entry`.

### X11 and Wayland

On a Wayland session the overlay runs native Wayland; on X11 it runs X11. If `QT_QPA_PLATFORM` is already set, that wins.

**The tray icon:** on Windows and X11 the overlay shows a tray icon. On Wayland it never does: Qt's Wayland support cannot register tray icons (no StatusNotifierItem), so no bar or extension can show one. Everything - including **Quit** - is in the ⋯ menu of the controls strip.

**To quit:** choose **Quit** in the ⋯ menu of the controls strip (or the tray menu, where a tray exists), or press Ctrl+C in the terminal you started it from. On a desktop without a tray, closing the strip window also quits the overlay. Where a tray exists, closing the strip just hides it, and the tray's **Show controls strip** brings it back.

## 3. Using it

- **Place it:** drag the move grip on the controls strip (the row of buttons above the overlay). **Size it:** drag the resize grip next to it. **Collapse it:** the button beside the grips.
- **Where the strip sits:** the ⋯ menu's **Strip position** chooses top left, top right (the default), center, bottom left or bottom right relative to the overlay. Center sits in the open band between the board's finger cluster and its thumb cluster, so it never covers a key. The choice is saved with the other settings.
- Clicks anywhere else on the overlay, keys included, pass through to the window underneath.
- **Hyprland only:** the pass-through needs one line in the Hyprland config, because Hyprland ignores the input region the overlay uses for it (hyprwm/Hyprland#11834):

  ```
  windowrule = nofocus, title:^(Keybard · Overlay)$
  ```

  then reload the config (`hyprctl reload`). The move grip still works on Hyprland: a click-through window cannot be grabbed for a pointer move, so the grip asks the compositor to shift the window instead (Hyprland 0.57+; on older builds the grip reports that it cannot move the window). KDE, GNOME, niri and Sway need nothing.

  If a Glassy/blur option is on (Omarchy's Appearance, or any `decoration:blur` in the config), the compositor backdrop-blurs the desktop through the transparent overlay and it looks like a frosted panel behind the keys. Keep the overlay clear with two more rules:

  ```
  windowrule = no_blur, title:^(Keybard · Overlay)$
  windowrule = no_blur, title:^(Keybard · Overlay controls)$
  ```

- **Hyprland only:** the overlay and its controls strip always share a workspace. If you move one of them to another workspace (a window menu, a hotkey), the Host notices within a second and brings the other over — the side that moved leads. On older Hyprland builds (no Lua API) each window moves independently.
- The **⋯** menu beside the grips, and the tray menu, choose the board, style, colors and highlights.

## 4. What to check

Please note down your setup first:

| | |
|---|---|
| Distribution and version (e.g. Ubuntu 24.04) | |
| Desktop environment (GNOME, KDE Plasma, Xfce, Cinnamon, …) | |
| Session type (`echo $XDG_SESSION_TYPE`: x11 or wayland) | |
| Which download (AppImage or .tar.gz) | |
| Browser | |
| Displays (how many, scaling) | |

Then check each item, and add a note for anything that doesn't work:

| # | Check | Works? | Notes |
|---|---|---|---|
| 1 | Keybard Overlay starts with no error, and the tray icon appears | | |
| 2 | The board connects (Keybard's Overlay dialog, **Connect**) | | |
| 3 | The overlay shows your layout | | |
| 4 | It follows layer changes as you switch layers on the board | | |
| 5 | Held keys light up while you hold them | | |
| 6 | Clicks pass through the overlay to the window underneath | | |
| 7 | Clicking the overlay doesn't take focus from the app you're typing in | | |
| 8 | It stays on top of other windows, including after you click another window | | |
| 9 | The move and resize grips work | | |
| 10 | The tray icon's menu works: show and hide, Open Keybard, Quit | | |
| 11 | Quitting and starting again keeps your settings and position | | |
| 12 | On Wayland: the default start (through XWayland) does all of the above | | |
| 13 | On Wayland: `--wayland` (native) — note which of 6, 7, 8 and 9 work | | |
| 14 | If you can, log into the other session type (X11 or Wayland) and repeat | | |

### App Layers website rules

Only if your board's firmware has App Layers. In Keybard, add a rule for a website you use (for example `wikipedia.org`) that turns on a layer, and a program rule for your browser that doesn't. Start Keybard Overlay from a terminal with `--log-app-rules`: each time the rule sent to the board changes, it prints one line naming the site rule or program (never the address or a page title).

Keybard Overlay reads the browser's address bar through AT-SPI, the desktop's accessibility service. While a board has a website rule it turns the desktop's accessibility on, and off again when you quit. **Restart Chrome, Chromium, Brave or Edge once** after adding your first website rule: they only look for accessibility when they start. Firefox needs no restart.

### App Layers on GNOME (Wayland)

GNOME on Wayland doesn't tell other apps which window is in front, so Keybard Overlay brings its own small GNOME extension. Turn it on once: **Turn on App Layers for GNOME** in Keybard Overlay's ⋯ menu (or tray menu), or **Turn on** in Keybard's App Layers panel. Then log out and back in once. The extension shares only the front window's app ID, title and process ID with Keybard Overlay; it reads no keys and uses no network. Keybard Overlay updates it by itself when a newer one comes with an update.

If the menu doesn't work, run `./keybard-overlay --install-gnome-extension` (it runs `gnome-extensions install` and `gnome-extensions enable`, as you, no root), then log out and back in.

`./keybard-overlay --probe-sites` checks this without a board: bring a browser to the front within 5 seconds, and it prints the host name it read and how long it took.

| # | Check | Works? | Notes |
|---|---|---|---|
| 15 | `--probe-sites` with Firefox in front prints the site's host name | | |
| 16 | `--probe-sites` with Chrome or Chromium in front (restarted once) prints the host name | | |
| 17 | Firefox: the website's tab turns the rule's layer on; another tab or another program turns it off | | |
| 18 | Chrome or Chromium: the same | | |
| 19 | A new tab (Ctrl+T) and typing in the address bar never keep the website's layer on | | |
| 20 | After Quit, the desktop's accessibility setting is back as it was (GNOME: Settings, Accessibility) | | |
| 21 | GNOME on Wayland: Keybard's App Layers panel says the extension is needed; **Turn on** says to log out and back in | | |
| 22 | GNOME on Wayland, after logging back in: program rules and website rules work as in 17 to 19 | | |

## 5. Send back one report

After testing, with the board plugged in, run:

```sh
./keybard-overlay --diagnose
```

(or `./KeybardOverlay-x86_64.AppImage --diagnose`). It writes `keybard-overlay-report.txt` in your home folder. Please send that file with your notes. It contains your system and desktop details, what Keybard Overlay can see of your Svalboards, and the log of its last two runs. It contains nothing you typed.

Every run is also logged to `~/.local/state/keybard-overlay/overlay.log`.

## Troubleshooting

- **The board never connects:** check that you ran step 1 and replugged the board. `--diagnose` shows `CANNOT OPEN` when the permission is missing.
- **No tray icon:** on X11, plain GNOME has no tray - Ubuntu's desktop includes one; on Fedora and others, install the "AppIndicator and KStatusNotifierItem Support" GNOME extension. On Wayland the icon never appears at all: Qt's Wayland support cannot register tray icons, so no bar or extension can show it. The overlay works fully without the tray; everything, including **Quit**, is in the ⋯ menu of the controls strip, and closing the strip window quits.
- **A missing library error** (for example `libnss3` or `libasound`): install your distribution's `nss` and `alsa-lib` (or `libnss3` and `libasound2`) packages, and send the report.
- **Black box behind the keys on X11:** the overlay needs a compositor to be see-through. GNOME, KDE Plasma and Cinnamon always have one; on Xfce turn on Settings > Window Manager Tweaks > Compositor; with i3 and other plain window managers, run a compositor such as picom.
- **Website rules never match:** run `--probe-sites`. "AT-SPI: off" says why (install your distribution's `at-spi2-core` package; on GNOME on Wayland, turn on the GNOME extension above). "none (not-found)" with a Chrome-based browser means it was started before accessibility was on: restart it. Flatpak and Snap browsers are untested.
- **The pointing devices' balls don't appear** on a machine with no usable GPU: the overlay keeps the GPU for WebGL and composites in software, so with no GPU there is nothing to draw the balls with. Start it with an all-software recipe instead:

  ```
  QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader" ./keybard-overlay
  ```
- **Port in use:** if something else uses port 5178, start with `--port 5179`.

## Removing it

Delete the AppImage or the `KeybardOverlay` folder. Settings are under `~/.local/share` and logs under `~/.local/state/keybard-overlay`. To remove the board permission rule: `sudo rm /etc/udev/rules.d/60-svalboard.rules`. To remove the GNOME extension: `gnome-extensions uninstall keybard-overlay-focus@svalboard.com`.
