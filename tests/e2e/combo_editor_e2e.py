"""
Browser tests of the combo editor as a person uses it: the built app, the
?demo=combos layout, no keyboard. Run with `npm run test:e2e`.

  1. Name a combo: open Combos, open an unnamed combo, "Name this combo",
     type a name; it is the editor title, in the list and in the key readout;
     after a reload it is still there.
  2. Rename a combo, then clear its name.
  3. One line: at the side panel's width (light and dark; Normal, Medium and
     Small keys), the combo editor's row (four keys, output, on/off, delete)
     and the Modifiers row each sit on one line; nothing wraps alone.
  4. The review link ?demo=combos&theme=light&edit=combo:0 lands in the editor
     with the combo's name as the title.
  5. A half-made combo stays off: with unused slots off, as a board reports
     them, a new combo turns on only once it has two keys and an output, and
     says so meanwhile. A combo turned off stays off when its keys change, also
     when a key is cleared with its trash button and another picked. One that
     is on goes off when a key is cleared, and stays off when another is picked.
  6. Rename a combo (nothing else), then change its keys and reload without
     keeping that change: the old keys come back with the new name.
  7. The same rule for leaders and alt-repeat keys: the first key in an unused
     slot turns it on.
  8. Mouse buttons in a combo's slots and list row keep their mouse icon (they
     look as on the keyboard, not like the number keys), a one-key combo loaded
     from the board is left as it is, and its on/off and clear are reached and
     used with Tab, Space and Enter.

Scroll bars are drawn, as in a desktop browser: a hidden scroll bar gives the
panel ~15px it does not have on a real screen.

It builds the app (vite build, base /keybard-e2e/) into .e2e-dist and serves it
with vite preview. Set E2E_URL to test a server that is already running (its
full base URL, e.g. https://morganvenable.github.io/keybard-test/), and
E2E_SKIP_BUILD=1 to reuse .e2e-dist. Needs Python Playwright with Chromium:
  pip install playwright && python -m playwright install chromium
Exits 1 when a check fails.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager

from playwright.sync_api import Page, expect, sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE_PATH = "/keybard-e2e/"
# At the repo root, not under vite's root (src/), where source scans would find it.
OUT_DIR = os.path.join(ROOT, ".e2e-dist")
# The side panel editor, whatever this build's default placement is.
REVIEW = "comboEditor=panel&demo=combos"
SIZES = ["default", "medium", "small"]  # Normal, Medium, Small
NPX = shutil.which("npx") or "npx"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def app_url():
    if os.environ.get("E2E_URL"):
        yield os.environ["E2E_URL"].rstrip("/") + "/"
        return
    if not os.environ.get("E2E_SKIP_BUILD"):
        subprocess.run([NPX, "vite", "build", f"--base={BASE_PATH}", f"--outDir={OUT_DIR}", "--emptyOutDir"],
                       cwd=ROOT, check=True)
    port = free_port()
    server = subprocess.Popen(
        [NPX, "vite", "preview", f"--base={BASE_PATH}", f"--outDir={OUT_DIR}", "--host", "127.0.0.1",
         "--port", str(port), "--strictPort"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}{BASE_PATH}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(url, timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError(f"vite preview did not start at {url}")
        yield url
    finally:
        # The whole tree on Windows (npx -> cmd -> node -> esbuild), as fake_board_e2e.stop_server does.
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


def open_app(browser, url: str, query: str, theme: str = "light", storage=None):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=theme,
                                  reduced_motion="reduce", storage_state=storage)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{url}?{REVIEW}&theme={theme}{'&' + query if query else ''}")
    page.locator("[data-keycap]:visible").first.wait_for(timeout=20000)
    return context, page, errors


def title(page: Page):
    return page.locator("aside.detail-panel [data-combo-editor-title]:visible").first


def open_combos(page: Page):
    page.get_by_role("button", name="Combos", exact=True).first.click()
    expect(page.locator("[data-binding-row='0']").first).to_be_visible()


def open_combo(page: Page, index: int):
    page.locator(f"[data-binding-row='{index}']").first.click()
    expect(title(page)).to_be_visible()


def go_back(page: Page):
    page.locator("[data-binding-editor-back]:visible").first.click()
    expect(page.locator("[data-binding-row='0']").first).to_be_visible()


def rename(page: Page, opener, name: str):
    opener.click()
    field = page.get_by_role("textbox", name="Name of Combo", exact=False)
    expect(field).to_be_focused()
    field.fill(name)
    field.press("Enter")
    expect(field).to_have_count(0)


def list_name(page: Page, index: int):
    return page.locator(f"[data-combo-row='{index}'] [data-combo-row-name]")


def hover_readout_names(page: Page, key_label: str):
    """Hover a key on the keyboard and return the combo names its readout lists."""
    box = page.evaluate("""label => {
        const canvas = document.querySelector('[aria-label="Keyboard canvas"]');
        const key = [...canvas.querySelectorAll('[data-keycap]')].find(k => k.offsetParent && k.innerText.trim() === label);
        if (!key) return null;
        const r = key.getBoundingClientRect();
        return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    }""", key_label)
    assert box, f"no {key_label} key on the keyboard"
    page.mouse.move(box["x"], box["y"])
    page.wait_for_timeout(400)
    return page.locator("[data-combo-readout] [data-readout-combo-name]").all_inner_texts()


def flow_name_a_combo(browser, url):
    context, page, errors = open_app(browser, url, "")
    open_combos(page)
    expect(list_name(page, 1)).to_have_count(0)
    open_combo(page, 1)
    t = title(page)
    expect(t.get_by_role("heading", level=2)).to_have_text("Combo 1")
    prompt = t.get_by_role("button", name="Name this combo")
    expect(prompt).to_be_visible()
    rename(page, prompt, "Submit form")
    expect(t.get_by_role("heading", level=2)).to_have_text("Submit form")
    expect(t.locator("[data-combo-number]")).to_have_text("Combo 1")
    expect(prompt).to_have_count(0)
    go_back(page)
    expect(list_name(page, 1)).to_have_text("Submit form")
    assert "Submit form" in hover_readout_names(page, "J"), "the key readout shows the new name"
    storage = context.storage_state()
    page.reload()
    page.locator("[data-keycap]:visible").first.wait_for(timeout=20000)
    open_combos(page)
    expect(list_name(page, 1)).to_have_text("Submit form")
    open_combo(page, 1)
    expect(title(page).get_by_role("heading", level=2)).to_have_text("Submit form")
    assert not errors, errors
    context.close()
    return storage


def flow_rename_and_clear(browser, url):
    context, page, errors = open_app(browser, url, "")
    open_combos(page)
    open_combo(page, 0)
    t = title(page)
    expect(t.get_by_role("heading", level=2)).to_have_text("Quick escape")
    rename(page, t.get_by_role("button", name="Quick escape, rename Combo 0"), "Escape hatch")
    expect(t.get_by_role("heading", level=2)).to_have_text("Escape hatch")
    # Escape cancels a rename.
    t.get_by_role("button", name="Escape hatch, rename Combo 0").click()
    field = page.get_by_role("textbox", name="Name of Combo 0")
    field.fill("Not this")
    field.press("Escape")
    expect(t.get_by_role("heading", level=2)).to_have_text("Escape hatch")
    expect(page.locator("[data-binding-editor-back]:visible").first).to_be_visible()  # the editor stayed open
    # An empty name removes it.
    rename(page, t.get_by_role("button", name="Escape hatch, rename Combo 0"), "")
    expect(t.get_by_role("heading", level=2)).to_have_text("Combo 0")
    expect(t.get_by_role("button", name="Name this combo")).to_be_visible()
    go_back(page)
    expect(list_name(page, 0)).to_have_count(0)
    page.reload()
    page.locator("[data-keycap]:visible").first.wait_for(timeout=20000)
    open_combos(page)
    expect(list_name(page, 0)).to_have_count(0)  # the demo's example name does not come back
    assert not errors, errors
    context.close()


def combo_on(page: Page):
    """The editor's on/off switch: True when ON is pressed."""
    group = page.get_by_role("group", name="Combo enabled").locator("visible=true").first
    expect(group).to_be_visible()
    return group.get_by_role("button", name="ON", exact=True).get_attribute("aria-pressed") == "true"


def click_layout_key(page: Page, label: str):
    """Click a key on the keyboard canvas, which puts it in the editor's selected slot."""
    box = page.evaluate("""label => {
        const canvas = document.querySelector('[aria-label="Keyboard canvas"]');
        const key = [...canvas.querySelectorAll('[data-keycap]')].find(k => k.offsetParent && k.innerText.trim() === label);
        if (!key) return null;
        const r = key.getBoundingClientRect();
        return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    }""", label)
    assert box, f"no {label} key on the keyboard"
    page.mouse.click(box["x"], box["y"])


def empty_combos_off(route):
    """Unused combo slots read back from a board as off (the firmware stores them zeroed)."""
    response = route.fetch()
    try:
        data = json.loads(response.text())
    except ValueError:  # the dev server's module for the ?url import, not the file
        route.fulfill(response=response)
        return
    for combo in data.get("combo", []):
        if all(k in ("KC_NO", "", None) for k in combo.get("keys", [])) and combo.get("output") in ("KC_NO", "", None):
            combo["on"] = False
    route.fulfill(response=response, body=json.dumps(data))


def open_board_like(browser, url: str):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light", reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/sval-default*.svil*", empty_combos_off)
    page.goto(f"{url}?{REVIEW}&theme=light")
    page.locator("[data-keycap]:visible").first.wait_for(timeout=20000)
    return context, page, errors


def editor_slot(page: Page, name: str):
    return page.locator("aside.detail-panel").get_by_role("group", name=name).locator("visible=true").first


EMPTY_COMBO = 10


def flow_new_combo_is_on(browser, url):
    context, page, errors = open_board_like(browser, url)
    open_combos(page)
    open_combo(page, EMPTY_COMBO)
    expect(editor_slot(page, "Trigger key 1")).to_be_visible()
    assert not combo_on(page), "an unused slot reads as off before anything is in it"
    note = page.locator("aside.detail-panel [data-combo-incomplete]:visible")
    switch = page.get_by_role("group", name="Combo enabled").locator("visible=true").first
    click_layout_key(page, "Q")
    expect(editor_slot(page, "Trigger key 1")).to_contain_text("Q", use_inner_text=True)
    assert not combo_on(page), "one key is not a combo: it stays off"
    expect(note).to_have_text("Turns on with two keys and an output.")
    click_layout_key(page, "W")
    expect(editor_slot(page, "Trigger key 2")).to_contain_text("W", use_inner_text=True)
    assert not combo_on(page), "two keys and no output: it stays off"
    # It can't be turned on yet.
    switch.get_by_role("button", name="ON", exact=True).click()
    assert not combo_on(page), "a half-made combo can't be turned on"
    editor_slot(page, "Combo output").locator("div").first.click()
    click_layout_key(page, "E")
    expect(editor_slot(page, "Combo output")).to_contain_text("E", use_inner_text=True)
    expect(switch.get_by_role("button", name="ON", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(note).to_have_count(0)
    # A combo that was turned off stays off when its keys change.
    switch.get_by_role("button", name="OFF", exact=True).click()
    assert not combo_on(page)
    # Clear a key with its trash button: the combo is half-made and says what it needs.
    slot1 = editor_slot(page, "Trigger key 1")
    slot1.hover()
    slot1.get_by_role("button", name="Clear key").click()
    expect(slot1).not_to_contain_text("Q", use_inner_text=True)
    expect(note).to_have_text("Needs two keys and an output.")
    assert not combo_on(page), "clearing a key of a combo that is off leaves it off"
    # Pick another key into that slot: complete again, and still off.
    slot1.locator("div").first.click()
    click_layout_key(page, "T")
    expect(slot1).to_contain_text("T", use_inner_text=True)
    expect(note).to_have_count(0)
    assert not combo_on(page), "a combo switched off stays off when a cleared key is picked again"
    # A combo that is on goes off when a key is cleared (the board must not run it),
    # and stays off when another key is picked: it is switched on again by hand.
    switch.get_by_role("button", name="ON", exact=True).click()
    assert combo_on(page)
    slot1.hover()
    slot1.get_by_role("button", name="Clear key").click()
    expect(note).to_have_text("Needs two keys and an output.")
    assert not combo_on(page), "a half-made combo is off"
    slot1.locator("div").first.click()
    click_layout_key(page, "Y")
    expect(slot1).to_contain_text("Y", use_inner_text=True)
    assert not combo_on(page), "it stays off once complete again"
    editor_slot(page, "Trigger key 3").locator("div").first.click()
    click_layout_key(page, "R")
    expect(editor_slot(page, "Trigger key 3")).to_contain_text("R", use_inner_text=True)
    assert not combo_on(page), "changing an existing combo's keys does not turn it back on"
    assert not errors, errors
    context.close()


MOUSE_COMBO, ONE_KEY_COMBO = 12, 13


def with_mouse_combos(route):
    """Combo 12 is Mouse 3 + Mouse 1 -> Print Screen; combo 13 a one-key Mouse 1 combo, on."""
    response = route.fetch()
    try:
        data = json.loads(response.text())
    except ValueError:
        route.fulfill(response=response)
        return
    combos = data.get("combo", [])
    for combo in combos:
        if all(k in ("KC_NO", "", None) for k in combo.get("keys", [])) and combo.get("output") in ("KC_NO", "", None):
            combo["on"] = False
    combos[MOUSE_COMBO] = {"on": True, "keys": ["KC_BTN3", "KC_BTN1", "KC_NO", "KC_NO"], "output": "KC_PSCR", "combo_term": 0}
    combos[ONE_KEY_COMBO] = {"on": True, "keys": ["KC_BTN1", "KC_NO", "KC_NO", "KC_NO"], "output": "KC_PSCR", "combo_term": 0}
    route.fulfill(response=response, body=json.dumps(data))


# The mouse icon (components/icons/Mouse.tsx), drawn on a key tile.
MOUSE_ICON = "svg[viewBox='0 0 11 18']"


def tile(scope):
    """The key tile itself ([data-keycap]), not the slot's clear button or the row's other icons."""
    keycap = scope.locator("[data-keycap]")
    expect(keycap).to_have_count(1)
    return keycap


def tile_has_mouse_icon(keycap) -> bool:
    return keycap.locator(MOUSE_ICON).count() > 0


def slot_has_icon(page: Page, name: str) -> bool:
    return tile_has_mouse_icon(tile(editor_slot(page, name)))


def flow_mouse_labels_and_keyboard_access(browser, url):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light", reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/sval-default*.svil*", with_mouse_combos)
    page.goto(f"{url}?{REVIEW}&theme=light")
    page.locator("[data-keycap]:visible").first.wait_for(timeout=20000)
    open_combos(page)
    # The list row draws Mouse 3 and Mouse 1 with their mouse icon.
    row = page.locator(f"[data-binding-row='{MOUSE_COMBO}']").first
    expect(row).to_be_visible()
    tiles = row.locator("[data-keycap]")
    expect(tiles).to_have_count(3)  # Mouse 3, Mouse 1, Print Screen
    assert tile_has_mouse_icon(tiles.nth(0)) and tile_has_mouse_icon(tiles.nth(1)), \
        "the list row's mouse buttons lost their icon"
    assert tiles.nth(2).locator("svg").count() == 0, "Print Screen has no icon in the list row"
    open_combo(page, MOUSE_COMBO)
    expect(editor_slot(page, "Trigger key 1")).to_contain_text("3", use_inner_text=True)
    expect(editor_slot(page, "Trigger key 2")).to_contain_text("1", use_inner_text=True)
    assert slot_has_icon(page, "Trigger key 1") and slot_has_icon(page, "Trigger key 2"), \
        "Mouse 3 / Mouse 1 slots must show the mouse icon, not a bare number"
    assert tile(editor_slot(page, "Combo output")).locator("svg").count() == 0, "Print Screen has no icon"
    go_back(page)
    # A one-key combo loaded from the board is left as it is (on) until it is edited.
    open_combo(page, ONE_KEY_COMBO)
    assert combo_on(page), "loaded data is not changed by opening it"
    expect(page.locator("aside.detail-panel [data-combo-incomplete]:visible")).to_have_text("Needs two keys and an output.")
    # Turn it off from the keyboard alone: Tab to OFF, Space.
    off = page.get_by_role("group", name="Combo enabled").locator("visible=true").first.get_by_role("button", name="OFF", exact=True)
    page.mouse.click(5, 5)
    for _ in range(200):
        page.keyboard.press("Tab")
        if off.evaluate("el => el === document.activeElement"):
            break
    else:
        raise AssertionError("Tab never reached the combo's OFF button")
    outline = off.evaluate("el => getComputedStyle(el).outlineStyle + ' ' + getComputedStyle(el).outlineWidth")
    assert outline.startswith("solid") or "auto" in outline, f"no visible focus ring on OFF ({outline})"
    page.keyboard.press("Space")
    assert not combo_on(page), "Space on OFF turns the combo off"
    # Clear it from the keyboard: Tab to Clear, Enter, then Enter on the dialog's Clear.
    clear = page.locator("aside.detail-panel").get_by_role("button", name=re.compile(r"^Clear Combo")).locator("visible=true").first
    for _ in range(60):
        page.keyboard.press("Tab")
        if clear.evaluate("el => el === document.activeElement"):
            break
    else:
        raise AssertionError("Tab never reached the combo's Clear button")
    outline = clear.evaluate("el => getComputedStyle(el).outlineStyle")
    assert outline != "none", "no visible focus ring on Clear"
    page.keyboard.press("Enter")
    confirm = page.get_by_role("dialog").get_by_role("button", name="Clear", exact=True)
    expect(confirm).to_be_visible()
    confirm.focus()
    page.keyboard.press("Enter")
    expect(editor_slot(page, "Trigger key 1")).not_to_contain_text("1", use_inner_text=True)
    assert not errors, errors
    context.close()


def flow_rename_then_edit_keys(browser, url):
    """
    Rename a combo (nothing else), then change its keys and leave without
    keeping that change. The layout comes back with the old keys, which still
    carry the new name. (An offline layout drops unsaved key edits on reload,
    as a board does with edits that were never applied.)
    """
    context, page, errors = open_board_like(browser, url)
    open_combos(page)
    open_combo(page, 1)
    rename(page, title(page).get_by_role("button", name="Name this combo"), "Snap left")
    editor_slot(page, "Trigger key 2").locator("div").first.click()
    click_layout_key(page, "S")
    expect(editor_slot(page, "Trigger key 2")).to_contain_text("S", use_inner_text=True)
    expect(title(page).get_by_role("heading", level=2)).to_have_text("Snap left")
    go_back(page)
    expect(list_name(page, 1)).to_have_text("Snap left")
    page.reload()
    page.locator("[data-keycap]:visible").first.wait_for(timeout=20000)
    open_combos(page)
    expect(list_name(page, 1)).to_have_text("Snap left")
    open_combo(page, 1)
    expect(editor_slot(page, "Trigger key 2")).not_to_contain_text("S", use_inner_text=True)  # the key change was not kept
    assert not errors, errors
    context.close()


def click_picker_key(page: Page, label: str):
    """Click a key in the key picker (not on the keyboard canvas)."""
    box = page.evaluate("""label => {
        const key = [...document.querySelectorAll('[data-keycap]')].find(k => k.offsetParent
            && !k.closest('[aria-label="Keyboard canvas"]') && k.innerText.trim() === label);
        if (!key) return null;
        const r = key.getBoundingClientRect();
        return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    }""", label)
    assert box, f"no {label} key in the picker"
    page.mouse.click(box["x"], box["y"])


def toggle_on(page: Page, label: str):
    group = page.get_by_role("group", name=label).locator("visible=true").first
    expect(group).to_be_visible()
    return group.get_by_role("button", name="ON", exact=True)


def flow_new_leader_and_alt_repeat_are_on(browser, url):
    """The same rule as combos: the first key in an unused leader or alt-repeat slot turns it on."""
    context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light", reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{url}?{REVIEW}&theme=light")
    page.locator("[data-keycap]:visible").first.wait_for(timeout=20000)
    for rail, toggle in [("Leaders", "Leader sequence enabled"), ("Alt-Repeat", "Alt-repeat enabled")]:
        page.get_by_role("button", name=rail, exact=True).first.click()
        page.locator("[data-binding-row='0']").first.click()
        expect(toggle_on(page, toggle)).to_have_attribute("aria-pressed", "false")  # an unused slot reads off
        click_picker_key(page, "Q")  # from the panel's Standard Keys into the selected slot
        expect(toggle_on(page, toggle)).to_have_attribute("aria-pressed", "true")
        page.locator("[data-binding-editor-back]:visible").first.click()
    assert not errors, errors
    context.close()


ROWS_JS = """() => {
    const lines = el => {
        const tops = [...el.children].filter(c => c.getBoundingClientRect().width > 0)
            .map(c => Math.round(c.getBoundingClientRect().top));
        return [...new Set(tops)].length;
    };
    const bar = document.querySelector('[data-editor-bar-row]');
    const mods = document.querySelector('[data-modifier-buttons]');
    const end = document.querySelector('[data-editor-bar-end]');
    const panel = document.querySelector('aside.detail-panel');
    return {
        bar: bar && lines(bar),
        barOverflow: bar ? Math.round(bar.scrollWidth - bar.clientWidth) : null,
        endInside: !!(bar && end && end.getBoundingClientRect().right <= bar.getBoundingClientRect().right + 0.5),
        modifiers: mods && lines(mods),
        modifierCount: mods && mods.children.length,
        panel: panel && Math.round(panel.getBoundingClientRect().width),
    };
}"""


# Key size lives in Settings > Appearance (stored as "key-size"); the editor
# has no size buttons. Store it as Settings does and reload the same link.
SET_SIZE_JS = """size => {
    const k = 'keyboard-settings';
    let s = {};
    try { s = JSON.parse(localStorage.getItem(k) || '{}') || {}; } catch {}
    s['key-size'] = size;
    localStorage.setItem(k, JSON.stringify(s));
}"""


def flow_one_line(browser, url):
    failures = []
    for theme in ["light", "dark"]:
        for size in SIZES:
            for index in [0, 1, 2]:
                context, page, errors = open_app(browser, url, f"edit=combo:{index}", theme)
                expect(title(page)).to_be_visible()
                page.evaluate(SET_SIZE_JS, size)
                page.reload()
                expect(title(page)).to_be_visible(timeout=20000)
                page.wait_for_timeout(300)
                m = page.evaluate(ROWS_JS)
                tag = f"{theme}/{size}/combo {index}"
                if m["bar"] != 1 or not m["endInside"] or m["barOverflow"] > 0:
                    failures.append(f"{tag}: editor row {m}")
                if m["modifiers"] != 1 or m["modifierCount"] != 5:
                    failures.append(f"{tag}: Modifiers row {m}")
                if errors:
                    failures.append(f"{tag}: page errors {errors}")
                context.close()
    assert not failures, "\n".join(failures)


def flow_review_link(browser, url):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = context.new_page()
    page.goto(f"{url}?demo=combos&theme=light&edit=combo:0")
    t = page.locator("aside.detail-panel [data-combo-editor-title]:visible").first
    expect(t).to_be_visible(timeout=20000)
    expect(t.get_by_role("heading", level=2)).to_have_text("Quick escape")
    expect(t.locator("[data-combo-number]")).to_have_text("Combo 0")
    context.close()


def main() -> int:
    flows = [
        ("1. name a combo; the name is the title, in the list and readout, and survives a reload", flow_name_a_combo),
        ("2. rename and clear a name", flow_rename_and_clear),
        ("3. editor row and Modifiers row on one line (light/dark, Normal/Medium/Small)", flow_one_line),
        ("4. the review link lands in the editor with the name", flow_review_link),
        ("5. a half-made combo is off; a new one turns on when complete; trash and pick keep off, and turn on off", flow_new_combo_is_on),
        ("6. a renamed combo keeps its name when a later key change is not kept", flow_rename_then_edit_keys),
        ("7. a new leader and a new alt-repeat key start on", flow_new_leader_and_alt_repeat_are_on),
        ("8. mouse buttons keep their icon; a loaded one-key combo is kept; on/off and clear by keyboard", flow_mouse_labels_and_keyboard_access),
    ]
    failed = 0
    with app_url() as url, sync_playwright() as p:
        # Draw scroll bars, as a desktop browser does.
        browser = p.chromium.launch(ignore_default_args=["--hide-scrollbars"])
        print(f"Testing {url}")
        for label, flow in flows:
            try:
                flow(browser, url)
                print(f"PASS {label}")
            except Exception as error:  # noqa: BLE001 - report every flow
                failed += 1
                print(f"FAIL {label}\n     {str(error).strip().splitlines()[0] if str(error).strip() else repr(error)}")
                print("     " + "\n     ".join(str(error).strip().splitlines()[1:12]))
        browser.close()
    print(f"{len(flows) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
