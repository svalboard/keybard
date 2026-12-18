// Which switch closes the matrix tester when held (MatrixTester.tsx).
//
// While the tester is open the board's typing is paused, so Esc from the
// Svalboard never reaches the page; Keybard watches the switch instead. It
// looks on the base layer: the tester shows physical switches, and the base
// layer is where a person knows their Esc key to be. The active layer can
// change while they test (layer keys still work during the pause), which
// would move the exit key in the middle of a hold.

const KC_ESC = 0x29;
// Mod-tap (0x2000-0x3FFF) and layer-tap (0x4000-0x4FFF): the low byte is the tap key.
const isTapEsc = (kc: number) => kc >= 0x2000 && kc <= 0x4fff && (kc & 0xff) === KC_ESC;

export const EXIT_HOLD_MS = 2000;

export interface MatrixPos {
    row: number;
    col: number;
}

export interface TesterExitKey {
    /** Holding any one of these switches for EXIT_HOLD_MS closes the tester. */
    keys: MatrixPos[];
    /** How the note names them. */
    name: string;
    /** True when the base layer has no Esc, so only the index-finger center keys close it. */
    fallback: boolean;
}

/**
 * The index-finger center keys (left row 1 col 2, right row 6 col 2 on a Svalboard). Either
 * one, held alone, always closes the tester, whatever the keymap and whichever halves are
 * plugged in: a person with one half connected must be able to leave.
 */
const INDEX_CENTERS: MatrixPos[] = [{ row: 1, col: 2 }, { row: 6, col: 2 }];

export const FALLBACK_EXIT: TesterExitKey = {
    keys: INDEX_CENTERS,
    name: "an index-finger center key",
    fallback: true,
};

/**
 * The exit keys for a keymap (layers of keycodes, row * cols + col): the base layer's Esc,
 * if any, plus both index-finger center keys. A plain KC_ESC wins over a tap-Esc (a mod-tap
 * or layer-tap with Esc on tap); the first in matrix order wins among equals.
 */
export function findTesterExitKey(keymap: number[][] | undefined | null, cols: number, baseLayer = 0): TesterExitKey {
    const layer = keymap?.[baseLayer] ?? keymap?.[0];
    if (!layer || cols <= 0) return FALLBACK_EXIT;
    let esc: number | null = null, tap: number | null = null;
    for (let pos = 0; pos < layer.length && esc === null; pos++) {
        if (layer[pos] === KC_ESC) esc = pos;
        else if (tap === null && isTapEsc(layer[pos])) tap = pos;
    }
    const at = esc ?? tap;
    if (at === null) return FALLBACK_EXIT;
    const e = { row: Math.floor(at / cols), col: at % cols };
    const rest = INDEX_CENTERS.filter((k) => k.row !== e.row || k.col !== e.col);
    return { keys: [e, ...rest], name: "Esc or an index-finger center key", fallback: false };
}

export const isExitHeld = (exit: TesterExitKey, pressed: (row: number, col: number) => boolean) =>
    exit.keys.some((k) => pressed(k.row, k.col));

/**
 * The exit hold, one call per drawn frame. A hold counts only while the tester
 * is live (reading while Keybard is in front of you) and only for a press that
 * started after the fresh reading taken on opening or on coming back: an Esc
 * already down in that reading (held when focus left, or pressed while away)
 * has to go up and down again. Going away (live false) ends any hold.
 */
export class ExitHold {
    private armed = false;
    private start: number | null = null;
    private sync = 0;

    reset(): void {
        this.armed = false;
        this.start = null;
    }

    /**
     * `held`: every exit switch is down; `anyDown`: at least one is. `sync`
     * numbers the fresh reading (TesterEngine.syncs) and `downAtSync` says
     * whether any exit switch was down in it. Returns the ms left in the hold
     * (0 = close now), or null when there is no hold.
     */
    update(live: boolean, held: boolean, anyDown: boolean, now: number, sync = 0, downAtSync = true): number | null {
        if (sync !== this.sync) {
            this.sync = sync;
            this.armed = !downAtSync;
            this.start = null;
        }
        if (!live) {
            // Only the hold ends. Armed stays as the baseline set it: the first
            // live read may land a frame after the baseline, and a press in
            // between is fresh. Going away calls reset(), and each return brings
            // a new sync before live turns true.
            this.start = null;
            return null;
        }
        if (!anyDown) {
            this.armed = true;
            this.start = null;
            return null;
        }
        if (!held || !this.armed) {
            this.start = null;
            return null;
        }
        if (this.start === null) this.start = now;
        return Math.max(0, EXIT_HOLD_MS - (now - this.start));
    }
}
