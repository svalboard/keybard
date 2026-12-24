import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import BindingEditorContainer from '@/layout/SecondarySidebar/components/BindingEditor/BindingEditorContainer';
import CombosPanel from '@/layout/SecondarySidebar/Panels/CombosPanel';
import { ComboOptions, type ComboEntry } from '@/types/keyboard.types';
import { forgetNewCombos, settleCombo } from '@/utils/combo-edit';

// A half-made combo stays off and says what it needs; the on/off switch and the
// clear button work from the keyboard, since a broken Mouse 1 can't click them.
const state = vi.hoisted(() => ({
    board: {} as any, setKeyboard: vi.fn(), persist: vi.fn(async () => {}), rename: vi.fn(async () => true),
    binding: { selectedTarget: null as any, selectComboKey: vi.fn(), assignKeycode: vi.fn() },
    panels: {
        itemToEdit: 0, bindingTypeToEdit: 'combos', initialEditorSlot: null, setPanelToGoBack: vi.fn(), setAlternativeHeader: vi.fn(),
        handleCloseEditor: vi.fn(), setItemToEdit: vi.fn(), setBindingTypeToEdit: vi.fn(), setInitialEditorSlot: vi.fn(),
    },
    layout: { layoutMode: 'sidebar' },
}));
vi.mock('@/contexts/KeyboardContext', () => ({ useKeyboard: () => ({ keyboard: state.board, setKeyboard: state.setKeyboard, isConnected: true }) }));
vi.mock('@/contexts/KeyBindingContext', () => ({ useKeyBinding: () => state.binding }));
vi.mock('@/contexts/PanelsContext', () => ({ usePanels: () => state.panels }));
vi.mock('@/contexts/LayoutSettingsContext', () => ({ useLayoutSettings: () => state.layout }));
vi.mock('@/contexts/LayerContext', () => ({ useLayer: () => ({ selectedLayer: 0 }) }));
vi.mock('@/contexts/ChangesContext', () => ({ useChanges: () => ({ queue: vi.fn() }) }));
vi.mock('@/contexts/ComboPreviewContext', () => ({ useComboPreview: () => ({ enabled: false, palette: 'default' }) }));
vi.mock('@/components/combo/ComboPreviewRow', () => ({ ComboPreviewRow: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock('@/hooks/useBindingChanges', () => ({ useBindingChanges: () => state.persist }));
vi.mock('@/hooks/useBindingNames', () => ({ useBindingNames: () => ({ renameBinding: state.rename, nameError: null }) }));
vi.mock('@/components/Key', () => ({ Key: () => <div /> }));
vi.mock('@/layout/SecondarySidebar/components/BindingEditor/EditorKey', () => ({
    default: ({ keycode, onClick }: { keycode: string; onClick: () => void }) => <button type="button" onClick={onClick}>{keycode}</button>,
}));

// Tooltips open on focus and measure themselves.
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as unknown as typeof ResizeObserver;

const ON = ComboOptions.ENABLED;
const NOTE = 'Turns on with two keys and an output.';
const setBoard = (keys: string[], output: string, options: number) => {
    state.board = { combos: [{ cmbid: 0, keys, output, options }] };
};

describe('a half-made combo in the editor', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        state.layout.layoutMode = 'sidebar';
    });

    it.each([
        ['sidebar', {}],
        ['bottombar', {}],
        ['sidebar', { inline: true, compact: true }],
        ['sidebar', { inline: true, bar: true }],
    ] as const)('says what it needs (%s %o)', (mode, props) => {
        state.layout.layoutMode = mode;
        // A blank slot: a new combo, which turns on once it is complete.
        setBoard(['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_NO', 0);
        const view = render(<BindingEditorContainer {...props} />);
        expect(screen.getByRole('status')).toHaveTextContent(NOTE);
        // Complete, the line goes away.
        setBoard(['KC_BTN3', 'KC_BTN1', 'KC_NO', 'KC_NO'], 'KC_PSCR', ON);
        view.rerender(<BindingEditorContainer {...props} />);
        expect(screen.queryByText(NOTE)).not.toBeInTheDocument();
    });

    it('one half-made and off, not new in this session, does not say it turns on', () => {
        setBoard(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_PSCR', 0);
        render(<BindingEditorContainer inline compact />);
        expect(screen.getByRole('status')).toHaveTextContent('Needs two keys and an output.');
    });

    it('says it turns on only while the slot holds the new combo Keybard is building', () => {
        forgetNewCombos();
        const blank = { cmbid: 0, keys: ['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO'], output: 'KC_NO', options: 0 } as ComboEntry;
        const built = settleCombo(blank, { ...blank, keys: ['KC_A', 'KC_NO', 'KC_NO', 'KC_NO'] }, 0);
        state.board = { combos: [built] };
        const view = render(<BindingEditorContainer inline compact />);
        expect(screen.getByRole('status')).toHaveTextContent(NOTE);
        // Undo, Discard or an import put an old combo back, then a key was cleared: not new.
        setBoard(['KC_J', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_X', 0);
        view.rerender(<BindingEditorContainer inline compact />);
        expect(screen.getByRole('status')).toHaveTextContent('Needs two keys and an output.');
    });

    it('can not be turned on', () => {
        setBoard(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_PSCR', 0);
        render(<BindingEditorContainer inline compact />);
        fireEvent.click(within(screen.getByRole('group', { name: 'Combo enabled' })).getByRole('button', { name: 'ON' }));
        expect(state.setKeyboard).not.toHaveBeenCalled();
        expect(state.persist).not.toHaveBeenCalled();
    });

    it('one loaded already on can still be turned off', () => {
        setBoard(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_PSCR', ON);
        render(<BindingEditorContainer inline compact />);
        expect(screen.getByRole('status')).toHaveTextContent('Needs two keys and an output.');
        fireEvent.click(within(screen.getByRole('group', { name: 'Combo enabled' })).getByRole('button', { name: 'OFF' }));
        expect(state.setKeyboard.mock.calls[0][0].combos[0].options & ON).toBe(0);
    });

    it('in the combo list, can not be turned on either', () => {
        setBoard(['KC_BTN1', 'KC_NO', 'KC_NO', 'KC_NO'], 'KC_NO', 0);
        render(<CombosPanel />);
        fireEvent.click(screen.getByRole('button', { name: 'ON' }));
        expect(state.persist).not.toHaveBeenCalled();
    });
});

describe('the combo on/off and clear from the keyboard', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        state.layout.layoutMode = 'sidebar';
        setBoard(['KC_BTN1', 'KC_BTN3', 'KC_NO', 'KC_NO'], 'KC_PSCR', ON);
    });

    it.each([
        ['side panel', {}],
        ['compact', { inline: true, compact: true }],
        ['editor bar', { inline: true, bar: true }],
    ] as const)('Tab reaches OFF and Space turns the combo off (%s)', async (_name, props) => {
        const user = userEvent.setup();
        render(<BindingEditorContainer {...props} />);
        const off = within(screen.getByRole('group', { name: 'Combo enabled' })).getByRole('button', { name: 'OFF' });
        for (let i = 0; i < 40 && document.activeElement !== off; i++) await user.tab();
        expect(off).toHaveFocus();
        expect(off.className).toMatch(/focus-visible:outline/);
        await user.keyboard(' ');
        expect(state.setKeyboard.mock.calls.at(-1)![0].combos[0].options & ON).toBe(0);
    });

    it.each([
        ['side panel', {}],
        ['compact', { inline: true, compact: true }],
        ['editor bar', { inline: true, bar: true }],
    ] as const)('Tab reaches Clear, Enter opens it, and Enter on Clear empties the combo (%s)', async (_name, props) => {
        const user = userEvent.setup();
        render(<BindingEditorContainer {...props} />);
        const clear = screen.getAllByRole('button', { name: 'Clear Combo 0' })[0];
        for (let i = 0; i < 40 && document.activeElement !== clear; i++) await user.tab();
        expect(clear).toHaveFocus();
        expect(clear.className).toMatch(/focus-visible:outline-2/);
        await user.keyboard('{Enter}');
        const confirm = await screen.findByRole('button', { name: 'Clear' });
        confirm.focus();
        await user.keyboard('{Enter}');
        const cleared = state.setKeyboard.mock.calls.at(-1)![0].combos[0];
        expect(cleared.keys).toEqual(['KC_NO', 'KC_NO', 'KC_NO', 'KC_NO']);
        expect(cleared.output).toBe('KC_NO');
    });
});
