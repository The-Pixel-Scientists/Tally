// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Every keyboard shortcut, for the Keyboard shortcuts dialog. Keep it in step
// with App.tsx, the grid (DataGrid.tsx) and the shell's menus.

import type { ShortcutGroup } from '../fairfold/dialog/ShortcutsDialog.tsx';
import { isMac } from '../ui/icons.tsx';

export function shortcutGroups(desktop: boolean): ShortcutGroup[] {
  const mod = isMac ? '⌘' : 'Ctrl';
  return [
    {
      title: 'Anywhere',
      shortcuts: [
        { keys: [mod, 'K'], does: 'Find a workspace, analysis, variable or action' },
        { keys: [mod, '1'], does: 'Go to Data' },
        { keys: [mod, '2'], does: 'Go to Analyse' },
        { keys: [mod, '3'], does: 'Go to Report' },
        { keys: [mod, 'O'], does: 'Open a file' },
        { keys: [mod, 'S'], does: 'Save the file as a project' },
        { keys: [mod, 'Shift', 'S'], does: 'Save the project somewhere new' },
        ...(desktop ? [{ keys: [mod, 'Shift', 'N'], does: 'Open a new window' }] : []),
        { keys: [mod, ','], does: 'Open Preferences' },
        { keys: [mod, '/'], does: 'Show these shortcuts' },
      ],
    },
    {
      title: 'In the cases grid',
      shortcuts: [
        { keys: ['↑', '↓', '←', '→'], does: 'Move between cells' },
        { keys: ['Home'], does: 'Go to the start of the row' },
        { keys: ['End'], does: 'Go to the end of the row' },
        { keys: [mod, 'Home'], does: 'Go to the first case' },
        { keys: ['Page Up'], does: 'Move up a screenful' },
        { keys: ['Page Down'], does: 'Move down a screenful' },
        { keys: [isMac ? '⌥' : 'Alt', '↑'], does: 'Sort the cases by this column, ascending' },
        { keys: [isMac ? '⌥' : 'Alt', '↓'], does: 'Sort the cases by this column, descending' },
      ],
    },
    {
      title: 'In an analysis',
      shortcuts: [{ keys: [mod, 'Enter'], does: 'Run the analysis' }],
    },
  ];
}
