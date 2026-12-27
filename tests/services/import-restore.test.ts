/**
 * Restoring a .svil onto a board that was reset to defaults: everything the file
 * holds must reach the board, and only what differs is written.
 */
import { describe, it, expect, vi } from 'vitest';
import { prepareImport } from '../../src/services/import-preflight';
import { ImportService } from '../../src/services/import.service';
import { fileService } from '../../src/services/file.service';
import type { KeyboardInfo } from '../../src/types/keyboard.types';
import { createKbinfoWithFragments, createFragmentState, FRAGMENT_IDS, FRAGMENT_NAMES } from '../fixtures/fragments.fixture';

const LAYERS = 4;
const menus = [{
    label: 'Layer colors',
    content: Array.from({ length: LAYERS }, (_, layer) => ({ label: String(layer), type: 'color', content: [`id_layer${layer}_color`, 0, 32 + layer] })),
}] as any;

/** A board as Keybard loads it on connect. Both positions detect the 5-key cluster. */
function connected(settings: { selections: [number, number][]; oneShot: { timeout: number; tap_toggle: number }; colors: Array<[number, number]> }): KeyboardInfo {
    const kb = createKbinfoWithFragments({
        layers: LAYERS,
        fragmentState: createFragmentState({
            hwDetection: [[0, FRAGMENT_IDS.FINGER_5KEY], [1, FRAGMENT_IDS.FINGER_5KEY]],
            eepromSelections: settings.selections,
        }),
    });
    kb.kbid = 'a1b2c3d4e5f60718';
    kb.macros = [{ mid: 0, actions: [['tap', 'KC_A'], ['text', 'hi']] }];
    kb.macro_count = 1;
    kb.macros_size = 256;
    kb.svil_proto = 3;
    kb.menus = menus;
    kb.one_shot = settings.oneShot;
    kb.settings = { 5: settings.oneShot.tap_toggle, 6: settings.oneShot.timeout };
    kb.layer_colors = settings.colors.map(([hue, sat]) => ({ hue, sat, val: 255 }));
    kb.custom_values = settings.colors.map(([hue, sat], layer) => ({ key: `id_layer${layer}_color`, channel: 0, valueId: 32 + layer, data: [hue, sat] }));
    return kb;
}

const configured = () => connected({
    selections: [[0, 1]], // left_finger: the 6-key option, chosen by the user
    oneShot: { timeout: 3000, tap_toggle: 3 },
    colors: [[0, 255], [85, 255], [170, 128], [0, 0]],
});
const reset = () => connected({ selections: [], oneShot: { timeout: 5000, tap_toggle: 5 }, colors: [[0, 0], [0, 0], [0, 0], [0, 0]] });

const reload = (kb: KeyboardInfo) => fileService.svilToKBINFO(JSON.parse(fileService.kbinfoToSvil(kb)));

function services() {
    return {
        keyboardService: {
            saveSvil: vi.fn().mockResolvedValue(undefined),
            updateKey: vi.fn().mockResolvedValue(undefined),
            updateQMKSetting: vi.fn().mockResolvedValue(undefined),
            updateFragmentSelection: vi.fn().mockResolvedValue(true),
        },
    };
}

async function sync(next: KeyboardInfo, current: KeyboardInfo, svc = services()) {
    const keys: string[] = [];
    const writes: Array<() => Promise<void>> = [];
    await new ImportService().syncWithKeyboard(next, current, async (_desc, cb, metadata) => { keys.push(metadata?.writeKey ?? ''); writes.push(cb); }, svc);
    return { keys, writes, svc };
}

describe('restoring a .svil after a settings reset', () => {
    it('restores one-shot settings, layer colors and hardware positions', async () => {
        const board = reset();
        const review = prepareImport(reload(configured()), board);
        expect(review.errors).toEqual([]);
        expect(review.warnings.join(' ')).not.toMatch(/kept from the keyboard|not supported/);

        expect(review.keyboard.one_shot).toEqual({ timeout: 3000, tap_toggle: 3 });
        expect(review.keyboard.layer_colors?.map(c => [c.hue, c.sat])).toEqual([[0, 255], [85, 255], [170, 128], [0, 0]]);
        expect(review.keyboard.fragmentState?.eepromSelections.get(0)).toBe(1);
        expect(review.keyboard.fragmentState?.eepromSelections.has(1)).toBe(false);

        const { keys, writes, svc } = await sync(review.keyboard, board);
        // Layer 3 already matches the defaults; right_finger is fixed by its detected hardware.
        expect(keys).toEqual(['fragment:0', 'setting:5', 'setting:6', 'custom:id_layer0_color', 'custom:id_layer1_color', 'custom:id_layer2_color', 'custom-save:0', 'save-svil']);
        await writes[0]();
        expect(svc.keyboardService.updateFragmentSelection).toHaveBeenCalledExactlyOnceWith(review.keyboard, 0, 1);
    });

    it('writes nothing when the board already matches the file', async () => {
        const board = configured();
        const review = prepareImport(reload(board), board);
        expect(review.errors).toEqual([]);
        const { keys } = await sync(review.keyboard, board);
        expect(keys).toEqual([]);
    });

    it('clears a saved selection that the detected hardware already provides', async () => {
        const board = connected({ selections: [[0, 1]], oneShot: { timeout: 0, tap_toggle: 0 }, colors: [] });
        const file = reload(board);
        file.fragmentState!.userSelections.set('left_finger', FRAGMENT_NAMES.FINGER_5KEY);
        const review = prepareImport(file, board);
        expect(review.keyboard.fragmentState?.eepromSelections.has(0)).toBe(false);
        const { keys, writes, svc } = await sync(review.keyboard, board);
        expect(keys).toEqual(['fragment:0', 'save-svil']);
        await writes[0]();
        expect(svc.keyboardService.updateFragmentSelection).toHaveBeenCalledExactlyOnceWith(review.keyboard, 0, 0xff);
    });

    it('keeps a hardware-fixed position and says so', () => {
        const board = reset();
        const file = reload(board);
        file.fragmentState!.userSelections.set('right_finger', FRAGMENT_NAMES.FINGER_6KEY);
        const review = prepareImport(file, board);
        expect(review.warnings.join(' ')).toMatch(/right_finger is fixed by the detected hardware/);
        expect(review.keyboard.fragmentState?.eepromSelections.has(1)).toBe(false);
    });

    it('takes one-shot settings from QMK settings 5 and 6 over an older one-shot block', () => {
        const file = reload(configured());
        file.one_shot = { timeout: 0, tap_toggle: 0 }; // the separate block older firmware read
        const review = prepareImport(file, reset());
        expect(review.keyboard.settings).toMatchObject({ 5: 3, 6: 3000 });
        expect(review.keyboard.one_shot).toEqual({ timeout: 3000, tap_toggle: 3 });
    });
});

describe('combos from a file or a draft reach the board as it runs them', () => {
    const BLANK = () => ({ cmbid: 0, keys: ['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_NO', options: 0 });
    const withCombos = (kb: KeyboardInfo, combos: any[]) => { kb.combos = combos; kb.combo_count = combos.length; return kb; };
    /** A board whose updateCombo stores what it is sent, as the firmware does. */
    const boardServices = (board: KeyboardInfo) => {
        const svc = services() as any;
        svc.keyboardService.updateCombo = vi.fn(async (kb: KeyboardInfo, i: number) => { board.combos![i] = structuredClone(kb.combos![i]); });
        return svc;
    };
    const comboWrites = (keys: string[]) => keys.filter(k => k.startsWith('combo:'));
    const ON = 0x8000;

    it('a draft with an incomplete combo marked on (a layer move syncs the draft) writes it off', async () => {
        const board = withCombos(configured(), [BLANK(), BLANK()]);
        const draft = structuredClone(board);
        draft.combos![1] = { cmbid: 1, keys: ['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_PSCR', options: ON };
        const svc = boardServices(board);
        const { keys, writes } = await sync(draft, structuredClone(board), svc);
        expect(comboWrites(keys)).toEqual(['combo:1']);
        for (const w of writes) await w();
        expect(svc.keyboardService.updateCombo).toHaveBeenCalledOnce();
        expect(board.combos![1].options & ON).toBe(0);
        // Compared again with the board read back (landLayout, manual Apply's check): no loop.
        expect(comboWrites((await sync(draft, structuredClone(board), svc)).keys)).toEqual([]);
    });

    it('a combo with a gap between its keys lands once: the board holds the keys moved up', async () => {
        const board = withCombos(configured(), [BLANK(), BLANK()]);
        const draft = structuredClone(board);
        draft.combos![0] = { cmbid: 0, keys: ['KC_NO', 'KC_J', 'KC_NO', 'KC_K'], output: 'KC_ESC', options: ON };
        const svc = boardServices(board);
        for (const w of (await sync(draft, structuredClone(board), svc)).writes) await w();
        expect(board.combos![0].keys).toEqual(['KC_J', 'KC_K', 'KC_NO', 'KC_NO']);
        expect(comboWrites((await sync(draft, structuredClone(board), svc)).keys)).toEqual([]);
    });

    it.each([
        ['a .svil with the combo on', (svil: any) => { svil.combo[1].on = true; }],
        ['a .svil with "on" missing', (svil: any) => { delete svil.combo[1].on; }],
    ])('imports a one-key combo from %s off, and lands with no second write', async (_name, edit) => {
        const board = withCombos(configured(), [BLANK(), BLANK()]);
        const fileKb = withCombos(configured(), [BLANK(), { cmbid: 1, keys: ['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_PSCR', options: ON }]);
        const svil = JSON.parse(fileService.kbinfoToSvil(fileKb));
        edit(svil);
        const file = fileService.svilToKBINFO(svil);
        expect(file.combos![1].options & ON).toBe(ON); // the file says on
        const review = prepareImport(file, board);
        expect(review.keyboard.combos![1].options & ON).toBe(0); // shown as the board will run it
        const svc = boardServices(board);
        const first = await sync(review.keyboard, structuredClone(board), svc);
        expect(comboWrites(first.keys)).toEqual(['combo:1']);
        for (const w of first.writes) await w();
        expect(board.combos![1].options & ON).toBe(0);
        // Read back and compared again (landLayout's second pass): nothing left to write.
        const second = await sync(review.keyboard, structuredClone(board), svc);
        expect(comboWrites(second.keys)).toEqual([]);
    });

    it('a .vil combo with one key and an output loads on, and imports off', async () => {
        const board = withCombos(configured(), [BLANK(), BLANK()]);
        const vil = fileService.vilToKBINFO({ combo: [['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], ['KC_A', 'KC_NO', 'KC_NO', 'KC_NO', 'KC_B']] });
        expect(vil.combos![1].options & ON).toBe(ON); // Vial: a combo with keys is on
        const file = withCombos(configured(), vil.combos!);
        const review = prepareImport(file, board);
        expect(review.keyboard.combos![1].options & ON).toBe(0);
        const svc = boardServices(board);
        const { writes } = await sync(review.keyboard, structuredClone(board), svc);
        for (const w of writes) await w();
        expect((await sync(review.keyboard, structuredClone(board), svc)).keys.filter(k => k.startsWith('combo:'))).toEqual([]);
    });

    it('leaves a combo the board already holds as written as it is, and shows it as the board has it', async () => {
        const held = { cmbid: 1, keys: ['KC_A', 'KC_C', 'KC_NO', 'KC_NO'], output: 'KC_B', options: ON | 20 };
        const board = withCombos(configured(), [BLANK(), structuredClone(held)]);
        const file = withCombos(configured(), [BLANK(), { ...structuredClone(held), keys: ['KC_A', 'KC_C'] }]);
        const review = prepareImport(file, board);
        expect(review.keyboard.combos![1]).toEqual(held);
        expect(comboWrites((await sync(review.keyboard, board)).keys)).toEqual([]);
    });

    it('repairs a one-key combo an older board runs on, even when the file has it too', async () => {
        const legacy = { cmbid: 1, keys: ['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_B', options: ON };
        const board = withCombos(configured(), [BLANK(), structuredClone(legacy)]);
        const review = prepareImport(withCombos(configured(), [BLANK(), structuredClone(legacy)]), board);
        expect(review.keyboard.combos![1].options & ON).toBe(0);
        const svc = boardServices(board);
        const first = await sync(review.keyboard, structuredClone(board), svc);
        expect(comboWrites(first.keys)).toEqual(['combo:1']);
        for (const w of first.writes) await w();
        expect(board.combos![1].options & ON).toBe(0);
        expect(comboWrites((await sync(review.keyboard, structuredClone(board), svc)).keys)).toEqual([]);
    });

    it('leaves blank combo slots alone, on or off (layouts ship them on)', async () => {
        const blankOn = () => ({ ...BLANK(), options: ON });
        const board = withCombos(configured(), [blankOn(), BLANK()]);
        const file = withCombos(configured(), [BLANK(), blankOn()]);
        expect(comboWrites((await sync(prepareImport(file, board).keyboard, board)).keys)).toEqual([]);
    });

    it('repairs a gap an older Keybard left between a combo\'s keys on the board', async () => {
        // The firmware stops at the first blank key: [A, -, B] runs as A alone.
        const board = withCombos(configured(), [BLANK(), { cmbid: 1, keys: ['KC_A', 'KC_NO', 'KC_B', 'KC_NO'], output: 'KC_C', options: ON }]);
        const file = withCombos(configured(), [BLANK(), { cmbid: 1, keys: ['KC_A', 'KC_B', 'KC_NO', 'KC_NO'], output: 'KC_C', options: ON }]);
        const review = prepareImport(file, board);
        const svc = boardServices(board);
        const first = await sync(review.keyboard, structuredClone(board), svc);
        expect(comboWrites(first.keys)).toEqual(['combo:1']);
        for (const w of first.writes) await w();
        expect(svc.keyboardService.updateCombo).toHaveBeenCalledOnce();
        expect(board.combos![1].keys).toEqual(['KC_A', 'KC_B', 'KC_NO', 'KC_NO']);
        expect(comboWrites((await sync(review.keyboard, structuredClone(board), svc)).keys)).toEqual([]);
    });

    it('exports an incomplete combo off, whatever its bit says', () => {
        const kb = withCombos(configured(), [
            { cmbid: 0, keys: ['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_B', options: ON | 40 },
            { cmbid: 1, keys: ['KC_A', 'KC_C', 'KC_NO', 'KC_NO'], output: 'KC_B', options: ON | 40 },
        ]);
        const svil = JSON.parse(fileService.kbinfoToSvil(kb));
        expect(svil.combo[0]).toMatchObject({ on: false, combo_term: 40 });
        expect(svil.combo[1]).toMatchObject({ on: true, combo_term: 40 });
    });
});
