// Which switch closes the matrix tester when held (MatrixTester.tsx).
//
// While the tester is open the board's typing is paused, so no key from the
// Svalboard reaches the page; Keybard watches the switches instead.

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
}

/**
 * The ring finger's outward key on each half (left row 3 col 4, right row 8 col 1 on a
 * Svalboard). Either one, held alone, closes the tester, whatever the keymap and whichever
 * halves are plugged in: one half connected must be enough to leave.
 */
export const RING_OUT_EXIT: TesterExitKey = {
    keys: [{ row: 3, col: 4 }, { row: 8, col: 1 }],
    name: "either ring finger's outward key",
};

/** The tester's exit keys: the same on every board and keymap. */
export const findTesterExitKey = (): TesterExitKey => RING_OUT_EXIT;

/**
 * The exit hold of one exit key, one call per drawn frame. A hold counts only
 * while the tester is live (reading while Keybard is in front of you) and only
 * for a press that started after the fresh reading taken on opening or on
 * coming back: a key already down in that reading (held when focus left, or
 * pressed while away) has to go up and down again. Going away (live false)
 * ends any hold.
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
     * `down`: the exit key is down. `sync` numbers the fresh reading
     * (TesterEngine.syncs) and `downAtSync` says whether the key was down in
     * it. Returns the ms left in the hold (0 = close now), or null when there
     * is no hold.
     */
    update(live: boolean, down: boolean, now: number, sync = 0, downAtSync = true): number | null {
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
        if (!down) {
            this.armed = true;
            this.start = null;
            return null;
        }
        if (!this.armed) {
            this.start = null;
            return null;
        }
        if (this.start === null) this.start = now;
        return Math.max(0, EXIT_HOLD_MS - (now - this.start));
    }
}

const isDownIn = (rows: ArrayLike<number>, { row, col }: MatrixPos) => (((rows[row] ?? 0) >> col) & 1) === 1;

/**
 * The tester's exit hold over all its exit keys, each armed on its own: a key
 * down in the fresh reading blocks only itself, so the other one still closes
 * the tester. MatrixTester calls update once per drawn frame.
 */
export class ExitHolds {
    private readonly holds: ExitHold[];

    constructor(private readonly exit: TesterExitKey) {
        this.holds = exit.keys.map(() => new ExitHold());
    }

    reset(): void {
        for (const hold of this.holds) hold.reset();
    }

    /**
     * `current` and `baseline` are the matrix rows now and in the fresh reading
     * numbered `sync` (TesterEngine.current, .baseline, .syncs). Returns the key
     * being held and the ms left (0 = close now), or null when no key is held.
     */
    update(live: boolean, current: ArrayLike<number>, baseline: ArrayLike<number>, now: number, sync: number): { key: MatrixPos; left: number } | null {
        let result: { key: MatrixPos; left: number } | null = null;
        this.exit.keys.forEach((key, i) => {
            const left = this.holds[i].update(live, isDownIn(current, key), now, sync, isDownIn(baseline, key));
            if (left !== null && (result === null || left < result.left)) result = { key, left };
        });
        return result;
    }
}
