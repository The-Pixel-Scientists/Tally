// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every keyboard shortcut, for the Keyboard shortcuts dialog. Keep it in step
// with App.tsx, the grid (DataGrid.tsx) and the shell's menus.

import type { ShortcutGroup } from '../ui/ShortcutsDialog.tsx';
import { isMac, isWindows } from '../ui/icons.tsx';
import { t } from '../i18n/index.ts';

/**
 * The menu items behind Ctrl and a key, by the shell's ids (WITH_KEYS in
 * src-tauri/src/menu.rs). On macOS and Linux the native menu sees these keys
 * first. On Windows WebView2 keeps a key typed in the page, so the page passes
 * it on (#324).
 */
const menuKeys: Record<string, string> = {
  o: 'open',
  s: 'save',
  'shift+s': 'save-as',
  'shift+n': 'new-window',
  w: 'close-window',
  q: 'quit',
  ',': 'preferences',
  '/': 'shortcuts',
  z: 'undo',
  y: 'redo',
};

/** The menu item a key press stands for, if any. Ctrl with Alt is AltGr, which types a character. */
export function menuItemFor(e: Pick<KeyboardEvent, 'key' | 'code' | 'ctrlKey' | 'shiftKey' | 'altKey' | 'metaKey'>): string | undefined {
  if (!e.ctrlKey || e.altKey || e.metaKey) return undefined;
  let key = e.key.toLowerCase();
  // A Greek, Cyrillic or Arabic keyboard types no Latin letters, so there the key's place says which letter is meant.
  // Only there: on a Dvorak or French one the place of a letter holds some other character.
  if (key.length === 1 && key > '\u024f') key = /^Key([A-Z])$/.exec(e.code)?.[1]!.toLowerCase() ?? (e.code === 'Comma' ? ',' : key);
  // A letter needs Shift to match; on some keyboards a comma or a slash is typed with it.
  return menuKeys[e.shiftKey && /^[a-z]$/.test(key) ? `shift+${key}` : key];
}

export function shortcutGroups(desktop: boolean): ShortcutGroup[] {
  const mod = isMac ? '⌘' : 'Ctrl';
  return [
    {
      title: t('Anywhere'),
      shortcuts: [
        { keys: [mod, 'K'], does: t('Find a workspace, analysis, variable or action') },
        { keys: [mod, 'F'], does: t('In Data, find a value, a label, a case or a variable') },
        { keys: [mod, '1'], does: t('Go to Data') },
        { keys: [mod, '2'], does: t('Go to Analyse') },
        { keys: [mod, '3'], does: t('Go to Report') },
        { keys: [mod, 'O'], does: t('Open a file') },
        { keys: [mod, 'S'], does: t('Save the file as a project') },
        { keys: [mod, 'Shift', 'S'], does: t('Save the project somewhere new') },
        ...(desktop ? [{ keys: [mod, 'Shift', 'N'], does: t('Open a new window') }] : []),
        { keys: [mod, 'Z'], does: t('Undo the last change to the data, or in a text box the typing') },
        { keys: isWindows() ? [mod, 'Y'] : [mod, 'Shift', 'Z'], does: t('Redo what was undone') },
        { keys: [mod, ','], does: t('Open Preferences') },
        { keys: ['?'], does: t('Show these shortcuts') },
        { keys: [mod, '/'], does: t('Show these shortcuts, even while typing') },
      ],
    },
    {
      title: t('In the cases grid'),
      shortcuts: [
        { keys: ['↑', '↓', '←', '→'], does: t('Move between cells') },
        { keys: ['Tab'], does: t('While typing a value, go across to the next') },
        { keys: ['Enter'], does: t('Change the value, or while typing go down to the next') },
        { keys: [mod, 'V'], does: t('Paste cells copied from a spreadsheet, from this cell on') },
        { keys: ['Home'], does: t('Go to the start of the row') },
        { keys: ['End'], does: t('Go to the end of the row') },
        { keys: [mod, 'Home'], does: t('Go to the first case') },
        { keys: ['Page Up'], does: t('Move up a screenful') },
        { keys: ['Page Down'], does: t('Move down a screenful') },
        { keys: [isMac ? '⌥' : 'Alt', '↑'], does: t('Sort the cases by this column, ascending') },
        { keys: [isMac ? '⌥' : 'Alt', '↓'], does: t('Sort the cases by this column, descending') },
      ],
    },
    {
      title: t('In an analysis'),
      shortcuts: [
        { keys: [mod, 'Enter'], does: t('Run the analysis') },
        { keys: ['↑', '↓'], does: t('Move along the list of analyses') },
        { keys: ['Enter'], does: t('In Find an analysis, open the closest match') },
      ],
    },
    {
      title: t('In the Report'),
      shortcuts: [
        { keys: [isMac ? '⌥' : 'Alt', '↑', '↓'], does: t('Move the result, heading or note you are on') },
        { keys: [isMac ? '⌥' : 'Alt', 'Shift', '↑', '↓'], does: t('Move a heading with everything under it') },
        { keys: [mod, 'Enter'], does: t('Keep the note you are writing') },
        { keys: ['Esc'], does: t('Leave the note as it was') },
      ],
    },
  ];
}
