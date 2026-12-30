# Keybard Overlay — Windows, and Linux for testers

Keybard Overlay shows your Svalboard layout as a transparent overlay on your desktop. It follows the layer you're on, so you can glance at it while you type in any app. You set it up in the **Overlay** panel of [Keybard](https://keybard.svalboard.com).

This release is a portable ZIP for 64-bit Windows 10 and 11, not a signed installer, and a test build for Linux.

## New in x4.6.13

Goes with Svalboard firmware x4.6.13, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Matrix Tester:** hold either ring finger's outward key for 2 seconds to leave, so it works with one half plugged in.
- **Combos:** a combo stays off until it has two keys and an output, so a half-made one can't take over a key such as a mouse button.
- **Combos:** the on/off switch and Clear work from the keyboard (Tab, then Space).
- **Key names:** mouse buttons, Page Up/Down, Caps Lock, Print Screen and other long names show in full in the combo, tap dance, override, leader, Alt-Repeat and macro lists and editors.
- **Key names:** the Key Inspector, printed layers, previews and Leader fallback legends name keys the way the keyboard does, in your chosen key legends.

## New in x4.6.12

Goes with Svalboard firmware x4.6.12, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Leader editing:** clearing a key in a sequence closes the gap, so the entry keeps working.
- **Leader imports:** leftover empty entries are turned off, a timeout of 0 becomes the 1-second default, and a timeout over 5 seconds is held at 5.
- **Sniper and Boost pills:** right as soon as the Overlay shows again after being hidden.
- **GNOME on Linux:** `keybard-overlay --install-gnome-extension` works, and the Overlay's memory no longer grows while App Layers is off.
- **GNOME on Linux:** only the Keybard extension can tell the Overlay which window is in front.
- **Support reports:** `--diagnose` shows the right AT-SPI state.
- **Key legends, Swedish / Finnish and Norwegian:** new choices, and Automatic picks them.
- **Key legends list:** sorted A–Z after English (US) and English (UK).

## New in x4.6.11

Goes with Svalboard firmware x4.6.11, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Lighter on the computer:** the Overlay uses about a third of the processor it did while idle, and no longer freezes while it looks for boards.
- **Pointing devices:** trackballs draw smoothly and appear right after the board connects.
- **One hand shown:** only that hand's trackball and its Boost pill are drawn.
- **Velocity Scroll, one hand shown:** it follows only the hand on show.
- **Layout imports:** a file with more combos, macros or other entries than the board holds imports up to the board's limit, and the review lists what was left out.
- **Ball looks:** each trackball keeps its own look; changing one no longer changes the other.
- **New Windows Overlay, test build:** a smaller, faster Keybard Overlay for Windows. Install it to try it; it takes over from the current Overlay and keeps your settings, and starting the current Overlay again switches back.

## New in x4.6.10

Goes with Svalboard firmware x4.6.10, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Leader fallback:** set it in the Leaders panel, and Leader keys show the fallback character.
- **App Layers on GNOME (Wayland), test feature:** turn it on from the Overlay's menu or Keybard's App Layers panel, then log out and back in once.
- **Mac test build:** a separate Keybard Overlay for macOS, unsigned, for testers; see README-MAC.md for how to open it.

## New in x4.6.9

Goes with Svalboard firmware x4.6.9, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **App Layers:** add rules for programs and websites under App Layers, on the left. Keybard Overlay tells the keyboard which one is in front, on Windows and on the Linux test build, where website rules work in Firefox and Chrome-based browsers.
- **Device Status:** see your keyboard's firmware and settings in Settings › About, and copy them for support.
- **Imports:** a large import or restore no longer stops partway while the keyboard is saving.
- **Sniper and Boost:** their badges stay at both trackballs while on, instead of jumping to the one you move.
- **Reload button:** next to minimize, it brings back the overlay; the overlay also no longer goes blank after sleep.
- **Mac test build:** a separate Keybard Overlay for macOS, unsigned, for testers; see README-MAC.md for how to open it.
- **Left rail:** Combos, Leaders, Overrides, Alt-Repeat and App Layers each have their own button.

## New in x4.6.8

Goes with Svalboard firmware x4.6.8, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Install by hand:** says to press RESET twice within 0.6 seconds.

## New in x4.6.7

Goes with Svalboard firmware x4.6.7, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Auto Mouse layers:** choose the layers Auto Mouse works on by clicking them, under Pointing Devices, AutoMouse.

## New in x4.6.6

Goes with Svalboard firmware x4.6.6.

- **Firmware:** carries Svalboard firmware x4.6.6.

## New in x4.6.5

Goes with Svalboard firmware x4.6.5.

- **Firmware:** carries Svalboard firmware x4.6.5.

## New in x4.6.4

Goes with Svalboard firmware x4.6.4, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Faster updates:** Keybard sends one upload for both halves, so firmware updates finish much sooner.

## New in x4.6.3

Goes with Svalboard firmware x4.6.3, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Vial layout import:** keeps its Alt Repeat keys, and converts always-hold tap dances.

## New in x4.6.2

Goes with Svalboard firmware x4.6.2, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Keybard Overlay:** follows the computer's keyboard layout when Key legends is set to Automatic.
- **Key legends:** a new Automatic setting follows the computer's keyboard layout.
- **US-International** key legends, with AltGr symbols.
- **Macro editor:** warns about characters the keyboard can't type.
- **Firmware update:** your settings restore more reliably after an install.

## New in x4.6.1

Goes with Svalboard firmware x4.6.1, and bundles the Keybard that next.keybard.svalboard.com now runs:

- **Keybard Overlay:** shows AltGr and Shift symbols for the key legends language you choose in Keybard.
- **Key pickers:** reorganized, with every key reachable from each picker.
- **Custom keycode:** enter any keycode by number.
- **Pointing Devices:** all pointing settings for each hand in one place, with Scroll speed.
- **Trackball sensor view:** see how each trackball reads its surface.
- **Modifier-wrapped keys** show their full legend.
- **Update chord diagram** shows the correct half.
- **Test builds:** install one over another with the same version number.
- **Install by hand:** downloads the firmware file directly.

## New in x4.5

Goes with Svalboard firmware x4.5. Keybard and Keybard Overlay are unchanged from x4.4.

## New in x4.4

This prerelease bundles the Keybard that next.keybard.svalboard.com now runs, and goes with Svalboard firmware x4.4. What changes for you since v4.3.6:

- **Keybard shows only what your keyboard reports.** When a setting can't be read from the keyboard, Keybard says so instead of showing a made-up value. The sniper and boost labels show a number only when the keyboard reports it.
- **Update steps match your keyboard.** The key chord for updates is shown as key positions on your keyboard, and when Keybard can't tell which half you plug in, the install steps work from either half.
- **Keybard Overlay keeps its controls in place.** After your displays sleep or change, the Overlay's controls stay with the Overlay.

## New in v4.3.6

This release bundles the Keybard that keybard.svalboard.com now runs, and goes with Svalboard firmware v4.3.5. There is no new firmware: a keyboard on v4.3.5 is up to date. What changes for you since v4.3.5:

- **Updates restore your layout to the right board.** With more than one Svalboard plugged in, Keybard reconnects to the board that just updated and restores your layout onto that board.
- **Keybard checks every restore and import.** After an update or an import, Keybard reads the board again and tells you plainly if anything didn't take.
- **The matrix tester stays calm when you come back to it.** Returning to the window no longer flashes keys, and a held Esc no longer closes the tester.
- **Keybard Overlay uses much less CPU.** It checks for changes less often while nothing is happening, especially while it is hidden.

## New in v4.3.5

This release bundles the Keybard that keybard.svalboard.com now runs, and goes with Svalboard firmware v4.3.5. What changes for you since v4.3.4:

- **See every finger on your touchpads.** Keybard's touchpad tuning view shows every finger on each pad as you touch it, with guides for two-finger scroll and two-finger tap.
- **Choose how your touchpads work.** The new **Touchpad mode** setting has two choices. **Automatic**, the default, makes the pads a native touchpad on Windows and Linux, using their Precision Touchpad Protocol, so taps, scrolling and gestures follow your computer's touchpad settings. **Built-in gestures** keeps the pads on their own taps and scrolling everywhere. When Keybard restores your layout after a firmware update, it puts your touchpad mode back too.
- **Palm rejection.** Turn it on and the pads ignore the heel of your hand resting on them. It is off by default.
- **Key events print to the debug console only when you ask.** They appear there only while **Debug console** is on in Keybard's Settings, and it is off every time the board starts.
- **A compact tuning layout on Windows and Linux.** In Automatic, the tuning view shows each pad at its true size beside its list of touches, and only the settings that apply.
- **Update the firmware from Keybard.** A keyboard that runs x4 or later can update to v4.3.5 from Keybard.

The manual's [Touchpad page](https://docs.svalboard.com/keybard/touchpad/) covers every setting.

## New in v4.3.4

This release bundles the Keybard that keybard.svalboard.com now runs, and goes with Svalboard firmware v4.3.4. What changes for you since v4.3.3:

- **Touchpad clicks no longer get stuck.** On Macs and other computers that use the touchpad as a mouse, a tap or press and hold could leave a button held down. The button now always lets go.
- **Touchpad switches.** Tap to click, two-finger tap and press and hold each have their own switch. Press and hold starts after 300 ms by default.
- **Tune your touchpad.** A new touchpad tuning tool, opened from Settings or Pointing Devices, shows each pad live as you touch it and sets the dead zone, tap time, hold time and scroll start. The dead zone is now the same physical size on every build: 1.2 mm by default.
- **Mouse key wheel settings work.** The wheel delay and interval now change how the wheel keys repeat.
- **Settings stay in range.** A setting can no longer wrap around to a broken value: a value past its limit, typed in or stored before, is held at the limit.
- **Update the firmware from Keybard.** A keyboard that runs x4 or later can update to v4.3.4 from Keybard.

## New in v4.3.3

- **Test your keys without typing into other apps.** While Keybard's key tester is open, nothing you press reaches the computer. Typing comes back as soon as you close it. The key tester also responds faster. This needs firmware v4.3.3.
- **See every flicker.** The key tester shows each time a switch changes, even a bounce too short to type, with a count per key you can reset.
- **Debounce switch in Scan Lab.** It is on by default, so typing is unchanged unless you turn it off.
- **Scan timing in microseconds.** Your board keeps the timing it runs now.
- **Auto mouse and idle settings in milliseconds.** The mouse layer timeout is set in milliseconds, up to 2 seconds. The idle settings are listed in the order they happen, each in milliseconds.
- **The leader key works out of the box.** The leader timeout is 300 ms, restarting after each key of a sequence. A timeout of 0, left by an older settings reset or an older layout, becomes 300 ms. The combo term, tapping term, Auto Shift timeout and mouse key interval are never set to 0 either. Settings you chose are kept.
- **Backups has its own section in Settings.**
- **Older layouts and backups load cleanly.** Settings that newer firmware replaced are converted automatically when you load them, and Keybard lists each one.
- **Japanese and other international keys.** Henkan, Muhenkan, Kana, Yen and the other International and Language keys are under **Special Keys > International**.
- **Menus are readable in dark mode.**
- **Manual opens the online docs** at [docs.svalboard.com/keybard](https://docs.svalboard.com/keybard/).
- **The firmware update steps describe the lights as the keyboard shows them.**
- **Update the firmware from Keybard.** A keyboard that runs x4 or later can update to v4.3.3 from Keybard.

## Also new since vLaunch2.3

- **Linux, for testers.** Keybard Overlay for 64-bit Linux comes as `KeybardOverlay-x86_64.AppImage` and `KeybardOverlay-Linux-x86_64.tar.gz`, each with its own Python and Qt, so it needs no installs or admin rights to run. It is a test build that hasn't yet been confirmed on many Linux desktops: `README-LINUX.md` says how to run it, the one-time udev rule (`60-svalboard.rules`) that lets it read the board, and what to check. It needs glibc 2.34 or later (Ubuntu 22.04, Debian 12, Fedora 35 or later). On Wayland it runs through XWayland, so it can stay on top; plain GNOME shows no tray icon without the AppIndicator extension; X11 without a compositor shows a black box behind the keys. Checksums are in `SHA256SUMS-Linux.txt`.

## New in vLaunch2.3

- **Works with bleeding-edge firmware vNext1.** That firmware uses 64-byte reports and shows each hand's pointing module in its layout; Keybard Overlay reads both. Boards on vNext1 need Keybard Overlay vLaunch2.3 or later, and Keybard vLaunch2.3 or later.
- **Trainer is now called Overlay.** The page in Keybard's left panel that sets up the overlay is now **Overlay**.
- **Practice is hidden for now.** The Overlay page no longer shows the Practice tab.
- **Settings live in Keybard Overlay.** The overlay's ⋯ menu and the tray icon now hold its settings: **Board**, **Style**, **Outline shadow**, **Colors…** (a small panel for every color and opacity), **Layer highlight** (Off, Flash, Fade), **Highlight held keys**, **Hands**, **Capital letters**, **Adaptive contrast**, **Place at bottom** and **Reload board layout**. Keybard's Overlay item is now a small dialog: the download and **Connect** (which lets the overlay refresh after edits), or once connected, the board it follows and **Disconnect**.
- **Steadier overlay on Windows.** The overlay could leave a key lit, or patches blank, until the next keypress. It now renders in software, which fixes that with no noticeable cost.
- **Smooth trackballs in the overlay.** Rolling trackballs redraw at the screen's full rate, as in Keybard in the browser.
- **Shift comes from your Svalboard.** Shifted legends follow Shift, Caps Lock and Caps Word on the board the overlay follows, as the board reports them. Shift on another keyboard no longer changes the overlay. This needs firmware vNext1 or later; on older firmware the overlay follows the computer's Shift and Caps Lock, as before.
- **Held keys are highlighted.** **Highlight held keys** is now on by default, and this update turns it on once for everyone, since earlier versions saved it as off on their own. Turn it off with **Highlight held keys** in the overlay's menu; that choice is kept.
- **The Svalboard icon matches your taskbar.** In the tray and taskbar it is a black glyph on a light taskbar and a white one on a dark taskbar, and switches when you change the Windows theme.
- **Resize the overlay where it is.** Drag the new resize grip, between the move grip and the menu above the overlay's corner: up or right makes the overlay bigger, down or left smaller. Its bottom-left corner stays put, and the size is saved.
- **Collapse the overlay out of the way.** The new collapse button, beside the grips above the overlay's corner, hides the overlay and leaves just the grips. Click it again to bring the overlay back; no trip to the tray needed. The move grip still moves it while it's collapsed. It replaces **Hide overlay** in the overlay's menu; the tray's **Show overlay** still hides it completely.
- **Bigger letters and numbers.** Keys that show a single letter or digit draw it half again as large, at every overlay size.
- **Adaptive contrast (Windows).** Turn on **Adaptive contrast** in the overlay's menu and each key restyles itself for the background around it, about twice a second: dark legends over light windows, light ones over dark windows, and a backing plate that gets more opaque the busier the background is. The overlay still shows in screenshots and recordings.
- **Capital letters, if you prefer.** Turn on **Capital letters** in the overlay's menu to show letter keys in capitals.
- **Only the grip moves the overlay.** **Drag by keys** is gone from the Overlay page, the overlay's menu and the tray, so every click on the overlay, keys included, reaches the window underneath.
- **The overlay stays on top.** Windows could leave the overlay, or its grips, underneath other windows; the overlay app now puts them back within a second.
- **Overlay menu changes stick.** A setting saved shortly after you changed Capital letters, adaptive contrast or the overlay size no longer undoes that change.
- **Size changes keep the overlay on screen.** Changing the size from the Overlay page keeps the overlay's bottom edge where it is instead of growing it off the bottom of the screen.
- **A damaged settings file no longer stops the overlay app from starting**; it falls back to the default settings.
- **macOS, for testers.** The ZIP now includes `start-macos.sh`, which runs Keybard Overlay on macOS 13 or later with Python 3.10 or later. Nobody has tried it on a Mac yet; see "macOS" in `README.md` for what to check.

## New in vLaunch2.2

- **Clicks go through the overlay.** The overlay no longer catches clicks anywhere in its rectangle: everything you click reaches the window underneath. Move it with the grip above its top-right corner.
- **Drag by keys, if you want it.** Turn on **Drag by keys** in Trainer, the overlay's menu or the tray to drag the overlay by its keys as well. Only the keys themselves take the click; the space between them still passes through.
- **Trainer's settings stick after the overlay app restarts.** Changing the overlay size or another setting in a Trainer tab opened before Keybard Overlay restarted used to snap back. Trainer now reconnects and saves the change. The Hide overlay button is gone from Trainer: hide the overlay from its handle menu or the tray.

## New in vLaunch2.1

- **Works with Keybard's preview site.** Trainer on [next.keybard.svalboard.com](https://next.keybard.svalboard.com), the bleeding-edge Keybard built from every change, can now connect to Keybard Overlay, as keybard.svalboard.com can.

## New in vLaunch2

- **The overlay keeps up with your edits.** When Keybard saves a change to the keyboard, the overlay updates about a second later, without going blank. Before, you had to choose **Reload layout** from the tray.
- **The bundled Keybard is current:** it can reorder layers by dragging their tabs, shows and sets the default layer, and warns when the keyboard couldn't save a setting.
- **Shows which version you have.** Trainer says which Keybard Overlay is connected and which Keybard it bundles, and points to a newer release when there is one. The tray icon's tooltip shows the same.
- **Made for Svalboard firmware vLaunch2.** It works with older firmware too, but moving or setting the default layer needs vLaunch2.

## Get started

1. Download **KeybardOverlay-Windows.zip** and extract the whole ZIP to a folder you'll keep.
2. Run **Start-Windows.cmd**. The first launch downloads its own copy of Python and Qt, so you need to be online. No admin rights or system changes are needed. Keybard Overlay then sits in your system tray and opens [keybard.svalboard.com](https://keybard.svalboard.com).
3. In Keybard (Chrome or Edge), connect your keyboard, open **Overlay** and click **Connect**. If the browser asks whether the site can access apps on this device, allow it.
4. Set up the overlay from its ⋯ menu or the tray icon. The tray icon also shows, moves or hides it, and quits the overlay app.

## What it does

- Shows your board's layout and follows your active layer, and your default layer on firmware that reports it.
- Keeps up with edits: when Keybard saves a change to the keyboard, the overlay re-reads the layout by itself, showing the old one until the new one is read.
- Uses Keybard's key icons. Shift and Caps Lock change the letters shown.
- Stays on top and lets clicks pass through. Move it with its grip.
- Adjustable color, outline, opacity and halo.
- Highlights layer changes and, optionally, the keys you're holding.

## Paranoid mode

Paranoid mode is a separate way to run Keybard Overlay, for people who want Keybard to have no network access at all.

- **Start-Paranoid.cmd** starts the overlay app with Keybard Paranoid, a single-file build of Keybard that can't reach the network. It ignores all websites, keybard.svalboard.com included, and opens Keybard in a separate browser profile that can only reach your own computer. The overlay works as usual.
- **Open-Paranoid.cmd** opens Keybard Paranoid on its own, without the overlay.

`docs/paranoid.md` in the source explains exactly what it protects.

## Limits

- **Read-only:** Keybard Overlay never changes your layout or flashes firmware. For layout changes made outside Keybard, choose **Reload board layout** from the tray.
- **Unsigned:** Windows may warn you about it. Only run a ZIP you downloaded from this release page.
- **Windows only for now:** macOS is untested, and Wayland has limits.
- **No automatic updates:** to update, quit from the tray, extract the new release to a new folder, and run it. Your settings carry over.

`SHA256SUMS.txt` has the ZIP's checksum.
