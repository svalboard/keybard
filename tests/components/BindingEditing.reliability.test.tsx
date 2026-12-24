import { act, fireEvent, render } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { forgetNewCombos } from '../../src/utils/combo-edit';
import { ChangesProvider, useChanges } from '@/contexts/ChangesContext';
import MacroEditor from '@/layout/SecondarySidebar/components/BindingEditor/MacroEditor';
import ComboEditor from '@/layout/SecondarySidebar/components/BindingEditor/ComboEditor';
import OverrideEditor from '@/layout/SecondarySidebar/components/BindingEditor/OverrideEditor';
import { ComboOptions } from '@/types/keyboard.types';

const state = vi.hoisted(() => ({
    board: {} as any, setKeyboard: vi.fn(),
    binding: { selectedTarget: null as any, selectMacroKey: vi.fn(), selectComboKey: vi.fn(), selectOverrideKey: vi.fn(), clearSelection: vi.fn() },
    panels: { itemToEdit: 0, initialEditorSlot: null, setPanelToGoBack: vi.fn(), setAlternativeHeader: vi.fn() },
    service: { updateMacros: vi.fn(async () => {}), saveSvil: vi.fn(async () => {}), updateCombo: vi.fn(async () => {}), updateKeyoverride: vi.fn(async () => {}) },
}));
vi.mock('@/contexts/KeyboardContext', () => ({ useKeyboard: () => ({ keyboard: state.board, setKeyboard: state.setKeyboard, getKeyboardSnapshot: () => state.board }) }));
vi.mock('@/contexts/KeyBindingContext', () => ({ useKeyBinding: () => state.binding }));
vi.mock('@/contexts/PanelsContext', () => ({ usePanels: () => state.panels }));
vi.mock('@/contexts/LayoutSettingsContext', () => ({ useLayoutSettings: () => ({ layoutMode: 'sidebar' }) }));
vi.mock('@/contexts/SettingsContext', () => ({ useSettings: () => ({ getSetting: () => false, updateSetting: vi.fn() }) }));
vi.mock('@/services/keyboard.service', () => ({ keyboardService: state.service }));
vi.mock('@/layout/SecondarySidebar/components/BindingEditor/MacroEditorKey', () => ({ default: ({ onDelete }: { onDelete: () => void }) => <button onClick={onDelete}>Delete action</button> }));
vi.mock('@/layout/SecondarySidebar/components/BindingEditor/MacroEditorText', () => ({ default: () => <div /> }));
vi.mock('@/layout/SecondarySidebar/components/BindingEditor/EditorKey', () => ({
    default: ({ editorType, editorSlot, onDrop }: { editorType?: string; editorSlot?: number; onDrop?: (item: any) => void }) => editorType === 'combo'
        ? <button onClick={() => onDrop?.({ keycode: 'KC_J' })}>{`Drop on slot ${editorSlot}`}</button>
        : <div />,
}));
vi.mock('@/layout/SecondarySidebar/components/BindingEditor/OverrideModifierSelector', () => ({ default: () => <div /> }));
let changes: ReturnType<typeof useChanges>;
function Capture() { changes = useChanges(); return null; }

describe('editing side effects', () => {
    beforeEach(() => {
        forgetNewCombos();
        vi.clearAllMocks();
        state.binding.selectedTarget = null;
        state.board = {
            layers: 3,
            macros: [{ mid: 0, actions: [['tap', 'KC_A'], ['tap', 'KC_B']] }],
            combos: [{ keys: ['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_NO', enabled: false }],
            key_overrides: [{ trigger: 'KC_NO', replacement: 'KC_NO', options: 0, layers: 0, trigger_mods: 0, negative_mod_mask: 0, suppressed_mods: 0 }],
        };
    });
    it.each([['combo', ComboEditor], ['override', OverrideEditor]] as const)('opening an empty %s does not modify or queue anything', async (_kind, Editor) => {
        render(<ChangesProvider><Capture /><Editor /></ChangesProvider>);
        expect(state.setKeyboard).not.toHaveBeenCalled();
        expect(changes.getPendingCount()).toBe(0);
        expect(state.service.updateCombo).not.toHaveBeenCalled();
        expect(state.service.updateKeyoverride).not.toHaveBeenCalled();
    });
    it.each(['Delete', 'Backspace', 'trash'])('%s deletes a macro action through the same Manual queue', async action => {
        state.binding.selectedTarget = { type: 'macro', macroId: 0, macroIndex: 0 };
        const view = render(<ChangesProvider><Capture /><MacroEditor /></ChangesProvider>);
        if (action === 'trash') fireEvent.click(view.getAllByText('Delete action')[0]);
        else fireEvent.keyDown(window, { key: action });
        expect(state.setKeyboard).toHaveBeenCalledWith(expect.objectContaining({ macros: [{ mid: 0, actions: [['tap', 'KC_B']] }] }));
        expect(changes.getPendingCount()).toBe(1);
        expect(state.service.updateMacros).not.toHaveBeenCalled();
        await act(async () => { expect(await changes.commit()).toBe(true); });
        expect(state.service.updateMacros).toHaveBeenCalledOnce();
    });
    it.each([0, 4])('a key dropped into a blank combo (slot %s) keeps it off, on the board too', async slot => {
        state.board.combos = [{ cmbid: 0, keys: ['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_NO', options: 50 }];
        const view = render(<ChangesProvider><Capture /><ComboEditor /></ChangesProvider>);
        await act(async () => { fireEvent.click(view.getAllByText(`Drop on slot ${slot}`)[0]); });
        const edited = state.setKeyboard.mock.calls.at(-1)![0].combos[0];
        expect(edited.options).toBe(50);
        expect(changes.getPendingCount()).toBe(1);
        await act(async () => { expect(await changes.commit()).toBe(true); });
        const written = (state.service.updateCombo.mock.calls.at(-1) as unknown as [any, number])[0].combos[0];
        expect(written.options & ComboOptions.ENABLED).toBe(0);
    });
    it('a combo that is on reaches the board on once its second key completes it', async () => {
        state.board.combos = [{ cmbid: 0, keys: ['KC_NO', 'KC_A', 'KC_NO', 'KC_NO'], output: 'KC_ESC', options: ComboOptions.ENABLED | 50 }];
        const view = render(<ChangesProvider><Capture /><ComboEditor /></ChangesProvider>);
        await act(async () => { fireEvent.click(view.getAllByText('Drop on slot 3')[0]); });
        expect(state.setKeyboard.mock.calls.at(-1)![0].combos[0].options).toBe(ComboOptions.ENABLED | 50);
        await act(async () => { expect(await changes.commit()).toBe(true); });
        const written = (state.service.updateCombo.mock.calls.at(-1) as unknown as [any, number])[0].combos[0];
        expect(written.options).toBe(ComboOptions.ENABLED | 50);
        // The firmware stops at the first blank key, so the keys go to the front.
        expect(written.keys).toEqual(['KC_A', 'KC_J', 'KC_NO', 'KC_NO']);
    });
    it('a new combo built over several drops turns on when complete, on the board too', async () => {
        state.board.combos = [{ cmbid: 0, keys: ['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_NO', options: 0 }];
        let view = render(<ChangesProvider><Capture /><ComboEditor /></ChangesProvider>);
        for (const slot of [0, 4, 1]) {
            await act(async () => { fireEvent.click(view.getAllByText(`Drop on slot ${slot}`)[0]); });
            state.board = { ...state.board, combos: [state.setKeyboard.mock.calls.at(-1)![0].combos[0]] };
            view.unmount();
            view = render(<ChangesProvider><Capture /><ComboEditor /></ChangesProvider>);
        }
        expect(state.board.combos[0].options & ComboOptions.ENABLED).toBe(ComboOptions.ENABLED);
    });
    it('a combo turned off, with a key trashed, stays off when a key is dropped back in', async () => {
        state.board.combos = [{ cmbid: 0, keys: ['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_ESC', options: 50 }];
        const view = render(<ChangesProvider><Capture /><ComboEditor /></ChangesProvider>);
        await act(async () => { fireEvent.click(view.getAllByText('Drop on slot 1')[0]); });
        expect(state.setKeyboard.mock.calls.at(-1)![0].combos[0].options).toBe(50);
        await act(async () => { expect(await changes.commit()).toBe(true); });
        const written = (state.service.updateCombo.mock.calls.at(-1) as unknown as [any, number])[0].combos[0];
        expect(written.options).toBe(50);
    });
    it('a key dropped into a combo that was turned off leaves it off', async () => {
        state.board.combos = [{ cmbid: 0, keys: ['KC_A', 'KC_B', 'KC_NO', 'KC_NO'], output: 'KC_ESC', options: 0 }];
        const view = render(<ChangesProvider><Capture /><ComboEditor /></ChangesProvider>);
        await act(async () => { fireEvent.click(view.getAllByText('Drop on slot 2')[0]); });
        expect(state.setKeyboard.mock.calls.at(-1)![0].combos[0].options).toBe(0);
    });
});
