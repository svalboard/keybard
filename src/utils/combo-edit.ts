import { AltRepeatKeyOptions, ComboOptions, LeaderOptions, type AltRepeatKeyEntry, type ComboEntry, type LeaderEntry } from "@/types/keyboard.types";
import { compactLeaderSequence } from "@/constants/leader-fallback";

const isEmptyKey = (kc: unknown) => kc === undefined || kc === null || kc === "" || kc === "KC_NO" || kc === 0;

/** An unused combo slot: no trigger keys and no output. */
export const isBlankCombo = (combo: ComboEntry | undefined): boolean =>
    !combo || ((combo.keys ?? []).every(isEmptyKey) && isEmptyKey(combo.output));

// New leaders, alt-repeat keys and combos start on: a slot the board has
// never used reads back zeroed, which is off.

/** The trigger keys that are set, in slot order. */
const setKeys = (combo: ComboEntry | undefined): string[] => (combo?.keys ?? []).filter((k) => !isEmptyKey(k));

/**
 * A combo the board can run: at least two trigger keys and an output. With
 * fewer keys it would fire on one key alone (Mouse 1 would stop clicking), and
 * with no output it would swallow its keys.
 */
export const isComboComplete = (combo: ComboEntry | undefined): boolean =>
    !!combo && setKeys(combo).length >= 2 && !isEmptyKey(combo.output);

/**
 * New combos being built, maybe over several edits: for each slot, the entry
 * Keybard itself last settled while the combo was new. A slot is new only
 * while it still holds exactly that entry, so anything else that replaces it
 * (undo, Discard, an import or restore, Clear, a reload) ends it by itself.
 * Kept in memory only (never in options, never in a file).
 */
const newCombos = new Map<number, string>();
const entryKey = (c: ComboEntry | undefined) => (c ? JSON.stringify([c.keys ?? [], c.output ?? null, c.options ?? 0]) : "");

/** Whether combo `index`, holding `combo`, is a new combo that turns on once it is complete. */
export const isNewCombo = (index: number, combo: ComboEntry | undefined): boolean =>
    !!combo && newCombos.get(index) === entryKey(combo);

/** Forget which combos are new (a board was loaded, or a test starts). */
export function forgetNewCombos(): void {
    newCombos.clear();
}

/** `combo` with its on bit cleared when it is incomplete: the on/off the board runs. */
export function offIfIncomplete(combo: ComboEntry): ComboEntry {
    return isComboComplete(combo) ? combo : { ...combo, options: (combo.options ?? 0) & ~ComboOptions.ENABLED };
}

/**
 * The on/off of combo `index` after an edit in Keybard. Its options always
 * equal what the board holds: an incomplete combo is off. A combo built from a
 * blank slot turns on when it first becomes complete; any other edit keeps the
 * on/off, so a combo that is off stays off, and one made incomplete goes off
 * and stays off until it is switched on. Mutates and returns `after`.
 */
export function settleCombo(before: ComboEntry | undefined, after: ComboEntry, index: number): ComboEntry {
    const building = !isBlankCombo(after) && (isBlankCombo(before) || isNewCombo(index, before));
    const options = after.options ?? 0;
    if (!isComboComplete(after)) after.options = options & ~ComboOptions.ENABLED;
    else if (building) after.options = options | ComboOptions.ENABLED;
    if (building && !isComboComplete(after)) newCombos.set(index, entryKey(after));
    else newCombos.delete(index);
    return after;
}

/**
 * The entry Keybard writes to the board for a combo. The firmware reads
 * trigger keys up to the first blank slot, so set keys are moved to the
 * front: [A, -, B] is written [A, B, -]. An incomplete combo is written off,
 * also one from a file or an older board, so the board never runs it.
 */
export function comboForBoard(combo: ComboEntry): ComboEntry {
    const keys = setKeys(combo);
    const length = Math.max(4, combo.keys?.length ?? 0);
    const options = isComboComplete(combo) ? combo.options ?? 0 : (combo.options ?? 0) & ~ComboOptions.ENABLED;
    return { ...combo, keys: [...keys, ...Array(length - keys.length).fill("KC_NO")], options };
}

/**
 * A combo for comparing, `code` reading a key name or number as its keycode.
 * Written (the default): as the board will hold it once written
 * (comboForBoard: keys moved to the front, an incomplete combo off). Not
 * written: as it stands, for a combo read from the board, so a gap an older
 * Keybard left between its keys, or an incomplete combo it runs on, shows as
 * a difference and gets written. A blank slot does nothing on or off, so it
 * is always compared as written (layouts ship blank combos marked on).
 */
export function comboBoardShape(combo: ComboEntry, code: (k: unknown) => number, written = true): [number[], number, number] {
    const c = written || isBlankCombo(combo) ? comboForBoard({ ...combo, keys: combo.keys ?? [] }) : combo;
    return [[0, 1, 2, 3].map((i) => code(c.keys?.[i] ?? 0)), code(c.output), (c.options ?? 0) >>> 0];
}

/** A copy of `keyboard` whose combo `index` is what the board should get (comboForBoard). */
export function withComboForBoard<T extends { combos?: ComboEntry[] }>(keyboard: T, index: number): T {
    const entry = keyboard.combos?.[index];
    if (!entry) return keyboard;
    const combos = [...keyboard.combos!];
    combos[index] = comboForBoard(entry);
    return { ...keyboard, combos };
}

/** An unused leader slot: no sequence keys and no output. */
export const isBlankLeader = (leader: LeaderEntry | undefined): boolean =>
    !leader || ((leader.sequence ?? []).every(isEmptyKey) && isEmptyKey(leader.output));

const hasSequence = (leader: LeaderEntry | undefined) => !!leader && (leader.sequence ?? []).some((k) => !isEmptyKey(k));

/**
 * The same rule for leaders: the first sequence key in a slot that had none
 * turns it on. A sequence leader with no sequence is always off: the firmware
 * reads an enabled entry with an empty sequence as the board's fallback
 * (src/constants/leader-fallback.ts). Blank sequence slots are closed up, so a
 * blank key never leaves a gap (the firmware stops a sequence at its first
 * blank). Mutates and returns `after`.
 */
export function startNewLeader(before: LeaderEntry | undefined, after: LeaderEntry): LeaderEntry {
    if (after.sequence) {
        const keys = compactLeaderSequence(after.sequence);
        const length = Math.max(after.sequence.length, keys.length);
        after.sequence = [...keys, ...Array(length - keys.length).fill("KC_NO")];
    }
    if (!hasSequence(after)) after.options = (after.options ?? 0) & ~LeaderOptions.ENABLED;
    else if (!hasSequence(before) && !isBlankLeader(after)) after.options = (after.options ?? 0) | LeaderOptions.ENABLED;
    return after;
}

/** An unused alt-repeat slot: no key and no alternate key. */
export const isBlankAltRepeat = (entry: AltRepeatKeyEntry | undefined): boolean =>
    !entry || (isEmptyKey(entry.keycode) && isEmptyKey(entry.alt_keycode));

/** The same rule for alt-repeat keys. Mutates and returns `after`. */
export function startNewAltRepeat(before: AltRepeatKeyEntry | undefined, after: AltRepeatKeyEntry): AltRepeatKeyEntry {
    if (isBlankAltRepeat(before) && !isBlankAltRepeat(after)) after.options = (after.options ?? 0) | AltRepeatKeyOptions.ENABLED;
    return after;
}
