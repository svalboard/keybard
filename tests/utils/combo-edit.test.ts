import { beforeEach, describe, expect, it } from 'vitest';
import { AltRepeatKeyOptions, ComboOptions, LeaderOptions, type ComboEntry } from '../../src/types/keyboard.types';
import { comboBoardShape, comboForBoard, forgetNewCombos, isBlankCombo, isComboComplete, isNewCombo, offIfIncomplete, settleCombo, startNewAltRepeat, startNewLeader, withComboForBoard } from '../../src/utils/combo-edit';

const ON = ComboOptions.ENABLED;
const combo = (keys: string[], output = 'KC_NO', options = 0): ComboEntry =>
    ({ cmbid: 0, keys, output, options }) as ComboEntry;
const blank = () => combo(['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO']);

describe('combos edited in Keybard', () => {
    it('knows a blank slot', () => {
        expect(isBlankCombo(blank())).toBe(true);
        expect(isBlankCombo(undefined)).toBe(true);
        expect(isBlankCombo(combo(['KC_J', 'KC_NO', 'KC_NO', 'KC_NO']))).toBe(false);
        expect(isBlankCombo(combo(['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_ESC'))).toBe(false);
    });

    it('is complete only with two keys and an output', () => {
        expect(isComboComplete(undefined)).toBe(false);
        expect(isComboComplete(blank())).toBe(false);
        expect(isComboComplete(combo(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO']))).toBe(false);
        expect(isComboComplete(combo(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_PSCR'))).toBe(false);
        expect(isComboComplete(combo(['KC_BTN1', 'KC_BTN3', 'KC_NO', 'KC_NO']))).toBe(false);
        expect(isComboComplete(combo(['KC_BTN3', 'KC_BTN1', 'KC_NO', 'KC_NO'], 'KC_PSCR'))).toBe(true);
        // Blank slots between keys don't matter: the keys are moved up when written.
        expect(isComboComplete(combo(['KC_NO', 'KC_J', 'KC_NO', 'KC_K'], 'KC_ESC'))).toBe(true);
        expect(isComboComplete(combo(['', 'KC_J', 'KC_K'], ''))).toBe(false);
    });

    beforeEach(() => forgetNewCombos());

    // One edit of combo `index` as the editor makes it. Keybard's entry must
    // always be what the board gets: an incomplete combo is off in both.
    const edit = (before: ComboEntry, change: (c: ComboEntry) => void, index = 0): ComboEntry => {
        const after = { ...before, keys: [...before.keys] };
        change(after);
        const settled = settleCombo(before, after, index);
        expect(settled.options).toBe(comboForBoard(settled).options);
        return settled;
    };
    const on = (c: ComboEntry) => (c.options & ON) !== 0;
    const COMPLETE = ['KC_J', 'KC_K', 'KC_NO', 'KC_NO'];

    it('turns a new combo on once it is complete, built over several edits', () => {
        // Mouse 1 into the first slot of a blank combo: it must not go live.
        let c = edit(blank(), (x) => { x.keys[0] = 'KC_BTN1'; });
        expect(on(c)).toBe(false);
        expect(isNewCombo(0, c)).toBe(true);
        c = edit(c, (x) => { x.keys[1] = 'KC_BTN3'; });
        expect(on(c)).toBe(false);
        c = edit(c, (x) => { x.output = 'KC_PSCR'; });
        expect(on(c)).toBe(true);
        expect(isNewCombo(0, c)).toBe(false); // complete: no longer new
    });

    it('turns a new combo on when the output comes first, keeping its combo term', () => {
        let c = edit(combo(['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_NO', 80), (x) => { x.output = 'KC_ESC'; });
        c = edit(c, (x) => { x.keys[2] = 'KC_J'; });
        c = edit(c, (x) => { x.keys[0] = 'KC_K'; });
        expect(c.options).toBe(ON | 80);
    });

    it('keeps a complete combo that is off, off: trash a key, then pick another', () => {
        let c = edit(combo(COMPLETE, 'KC_ESC', 80), (x) => { x.keys[1] = 'KC_NO'; });
        expect(c.options).toBe(80);
        c = edit(c, (x) => { x.keys[1] = 'KC_L'; });
        expect(c.options).toBe(80);
    });

    it('keeps a complete combo that is off, off: clear the output, then pick another', () => {
        let c = edit(combo(COMPLETE, 'KC_ESC', 0), (x) => { x.output = 'KC_NO'; });
        c = edit(c, (x) => { x.output = 'KC_TAB'; });
        expect(on(c)).toBe(false);
    });

    it('keeps a complete combo that is off, off: drag a key out, then another in, then swap', () => {
        let c = edit(combo(COMPLETE, 'KC_ESC', 0), (x) => { x.keys[0] = 'KC_NO'; });
        c = edit(c, (x) => { x.keys[3] = 'KC_M'; });
        expect(on(c)).toBe(false);
        c = edit(c, (x) => { [x.keys[1], x.output] = [x.output, x.keys[1]]; });
        expect(on(c)).toBe(false);
    });

    it('turns a combo that is on off while a key is missing, and leaves it off when it is complete again', () => {
        let c = edit(combo(COMPLETE, 'KC_ESC', ON | 50), (x) => { x.keys[0] = 'KC_NO'; });
        expect(c.options).toBe(50);
        c = edit(c, (x) => { x.keys[0] = 'KC_H'; });
        expect(c.options).toBe(50); // the user switches it back on
    });

    it('counts a combo cleared to blank and built again as new', () => {
        let c = edit(combo(COMPLETE, 'KC_ESC', 0), (x) => { x.keys = ['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO']; x.output = 'KC_NO'; });
        c = edit(c, (x) => { x.keys[0] = 'KC_A'; });
        c = edit(c, (x) => { x.keys[1] = 'KC_B'; });
        c = edit(c, (x) => { x.output = 'KC_C'; });
        expect(on(c)).toBe(true);
    });

    it('keeps the new-combo record per slot, and forgets it on a new session', () => {
        const three = edit(blank(), (x) => { x.keys[0] = 'KC_A'; }, 3);
        const other = edit(combo(['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_C', 0), (x) => { x.keys[1] = 'KC_B'; }, 4);
        expect(on(other)).toBe(false); // slot 4 did not start blank in this session
        expect(isNewCombo(3, three)).toBe(true);
        forgetNewCombos();
        expect(isNewCombo(3, three)).toBe(false);
    });

    it('keeps a new combo new through a drag swap mid-build, and turns it on when complete', () => {
        let c = edit(blank(), (x) => { x.keys[0] = 'KC_A'; }, 2);
        c = edit(c, (x) => { [x.keys[0], x.keys[2]] = [x.keys[2], x.keys[0]]; }, 2); // drag slot 0 onto slot 2
        expect(isNewCombo(2, c)).toBe(true);
        c = edit(c, (x) => { [x.keys[2], x.output] = [x.output, x.keys[2]]; }, 2); // swap a key with the output
        c = edit(c, (x) => { x.keys[1] = 'KC_B'; }, 2);
        c = edit(c, (x) => { x.keys[3] = 'KC_C'; }, 2);
        expect(on(c)).toBe(true);
    });

    // Slot 3 holds a complete combo that is off. Trashed down to blank and a key
    // picked, it is new; then something other than an edit puts the old combo
    // back. It is no longer new: a later swap keeps it off.
    it.each([
        ['undo (each step restores the entry as it was)', (entries: ComboEntry[]) => structuredClone(entries[0])],
        ['Discard (back to the board as loaded)', () => combo(COMPLETE, 'KC_X', 0)],
        ['an import of a file with the same combo', () => ({ cmbid: 3, keys: ['KC_J', 'KC_K', 'KC_NO', 'KC_NO'], output: 'KC_X', options: 0 })],
    ] as const)('forgets a new combo when %s replaces it', (_name, replace) => {
        const entries: ComboEntry[] = [combo(COMPLETE, 'KC_X', 0)];
        let c = entries[0];
        for (const change of [(x: ComboEntry) => { x.keys[0] = 'KC_NO'; }, (x: ComboEntry) => { x.keys[1] = 'KC_NO'; }, (x: ComboEntry) => { x.output = 'KC_NO'; }, (x: ComboEntry) => { x.keys[0] = 'KC_A'; }]) {
            c = edit(c, change, 3);
            entries.push(c);
        }
        expect(isNewCombo(3, c)).toBe(true);
        c = replace(entries);
        expect(isNewCombo(3, c)).toBe(false);
        c = edit(c, (x) => { x.keys[1] = 'KC_NO'; }, 3);
        c = edit(c, (x) => { x.keys[1] = 'KC_L'; }, 3);
        expect(on(c)).toBe(false);
    });

    it('leaves a complete combo that stays complete as it was, off or on', () => {
        const before = combo(['KC_J', 'KC_K', 'KC_NO', 'KC_NO'], 'KC_ESC', 0);
        expect(settleCombo(before, combo(['KC_J', 'KC_L', 'KC_NO', 'KC_NO'], 'KC_ESC', 0), 0).options).toBe(0);
        expect(settleCombo(before, combo(['KC_J', 'KC_L', 'KC_NO', 'KC_NO'], 'KC_ESC', ON), 0).options).toBe(ON);
    });

    it('does nothing when the slot stays blank (clearing an empty slot)', () => {
        expect(settleCombo(blank(), blank(), 0).options).toBe(0);
    });

    it('shows an incomplete combo off, as the board holds it', () => {
        const half = combo(['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_B', ON | 30);
        expect(offIfIncomplete(half).options).toBe(30);
        const whole = combo(COMPLETE, 'KC_B', ON);
        expect(offIfIncomplete(whole)).toBe(whole);
    });

    it('compares a combo read from the board as it stands: a gap between keys is a difference', () => {
        const code = (k: unknown) => (k === 'KC_NO' ? 0 : String(k).length + String(k).charCodeAt(3));
        const gapped = combo(['KC_A', 'KC_NO', 'KC_B', 'KC_NO'], 'KC_C', ON);
        expect(comboBoardShape(gapped, code, false)).not.toEqual(comboBoardShape(combo(['KC_A', 'KC_B', 'KC_NO', 'KC_NO'], 'KC_C', ON), code));
        expect(comboBoardShape(combo(['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_C', ON), code, false)[2]).toBe(ON);
    });

    it('compares combos as the board will hold them', () => {
        const code = (k: unknown) => (k === 'KC_NO' ? 0 : String(k).length);
        expect(comboBoardShape(combo(['KC_NO', 'KC_J', 'KC_NO', 'KC_K'], 'KC_ESC', ON), code))
            .toEqual(comboBoardShape(combo(['KC_J', 'KC_K', 'KC_NO', 'KC_NO'], 'KC_ESC', ON), code));
        expect(comboBoardShape(combo(['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_B', ON | 5), code)[2]).toBe(5);
    });

    it('writes an incomplete combo to the board off, with its keys kept', () => {
        const half = combo(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_NO', ON | 40);
        expect(comboForBoard(half)).toEqual({ ...half, options: 40 });
    });

    it('writes a complete combo with its keys moved to the front', () => {
        const gappy = combo(['KC_NO', 'KC_J', 'KC_NO', 'KC_K'], 'KC_ESC', ON);
        expect(comboForBoard(gappy)).toEqual({ ...gappy, keys: ['KC_J', 'KC_K', 'KC_NO', 'KC_NO'], options: ON });
    });

    it('changes only the one combo in the board copy', () => {
        const kb = { combos: [combo(['KC_J', 'KC_K', 'KC_NO', 'KC_NO'], 'KC_ESC', ON), combo(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_NO', ON)] };
        const copy = withComboForBoard(kb, 1);
        expect(copy.combos[0]).toBe(kb.combos[0]);
        expect(copy.combos[1].options & ON).toBe(0);
        expect(kb.combos[1].options & ON).toBe(ON); // the caller's keyboard is untouched
    });
});

describe('new leaders and alt-repeat keys start on', () => {
    const NO5 = ['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'];
    const leader = (sequence: string[], output = 'KC_NO', options = 0) => ({ ldrid: 0, sequence, output, options });
    const alt = (keycode: string, alt_keycode = 'KC_NO', options = 0) => ({ arkid: 0, keycode, alt_keycode, allowed_mods: 0, options });

    it('turns a leader on when its first key goes into a blank slot', () => {
        expect(startNewLeader(leader([...NO5]), leader(['KC_A', ...NO5.slice(1)])).options).toBe(LeaderOptions.ENABLED);
    });
    it('keeps a leader with no sequence off: on, the firmware reads it as the fallback', () => {
        expect(startNewLeader(leader([...NO5]), leader([...NO5], 'KC_B')).options).toBe(0);
        expect(startNewLeader(leader([...NO5], 'KC_B'), leader(['KC_A', ...NO5.slice(1)], 'KC_B')).options).toBe(LeaderOptions.ENABLED);
        expect(startNewLeader(leader(['KC_A'], 'KC_B', LeaderOptions.ENABLED), leader([], 'KC_B', LeaderOptions.ENABLED)).options).toBe(0);
    });
    it('leaves a leader that had keys as it was, and a blank one that stays blank', () => {
        expect(startNewLeader(leader(['KC_A', ...NO5.slice(1)]), leader(['KC_A', 'KC_B', 'KC_NO', 'KC_NO', 'KC_NO'])).options).toBe(0);
        expect(startNewLeader(leader([...NO5]), leader([...NO5])).options).toBe(0);
    });
    it('turns an alt-repeat key on when its first key goes into a blank slot, keeping its other options', () => {
        expect(startNewAltRepeat(alt('KC_NO', 'KC_NO', AltRepeatKeyOptions.BIDIRECTIONAL), alt('KC_A', 'KC_NO', AltRepeatKeyOptions.BIDIRECTIONAL)).options)
            .toBe(AltRepeatKeyOptions.ENABLED | AltRepeatKeyOptions.BIDIRECTIONAL);
        expect(startNewAltRepeat(alt('KC_NO'), alt('KC_NO', 'KC_B')).options).toBe(AltRepeatKeyOptions.ENABLED);
    });
    it('leaves an alt-repeat key that had keys as it was', () => {
        expect(startNewAltRepeat(alt('KC_A', 'KC_B'), alt('KC_A', 'KC_C')).options).toBe(0);
    });
});
