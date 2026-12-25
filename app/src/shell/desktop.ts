// SPDX-License-Identifier: AGPL-3.0-or-later
//
// What the Tauri shell offers the page (src-tauri/ENGINE.md): native file
// dialogs, menu actions and file opening. In a plain browser none of it is
// there, and the page uses its own file input and shortcuts instead.

export type MenuAction = 'workspace-data' | 'workspace-analyse' | 'workspace-report' | 'find' | 'shortcuts' | 'preferences' | 'save' | 'undo' | 'redo' | 'new-file' | 'find-data';

export const inDesktop = () => typeof globalThis !== 'undefined' && '__TAURI_INTERNALS__' in globalThis;

/** The shell's native Open dialog: the paths, none when the person cancels. */
export async function pickDataFiles(): Promise<string[]> {
  const { invoke } = await import('@tauri-apps/api/core');
  return (await invoke<string[] | null>('pick_data_files_command')) ?? [];
}

/**
 * A chart's SVG drawn to PNG by the shell with resvg (#90), as base64, at
 * `scale` times its size, or fitted and centred on white in an exact frame
 * of pixels when one is given (slides and social posts, #101).
 */
export async function svgToPngNative(svg: string, scale: number, frame?: { width: number; height: number }): Promise<string> {
  const { invoke } = await import('@tauri-apps/api/core');
  return invoke<string>('svg_to_png', frame ? { svg, width: frame.width, height: frame.height } : { svg, scale });
}

/** Paths the system asked the app to open before the page was listening. */
export async function takePendingOpens(): Promise<string[]> {
  const { invoke } = await import('@tauri-apps/api/core');
  return (await invoke<string[] | null>('take_pending_opens')) ?? [];
}

/** Adds a path to the File menu's recent files. */
export async function addRecentFile(path: string): Promise<void> {
  const { invoke } = await import('@tauri-apps/api/core');
  await invoke('add_recent_file', { path });
}

/** Does what a menu item with a shortcut does, for this window (menuKeys in shortcuts.ts). */
export async function chooseMenuItem(id: string): Promise<void> {
  const { invoke } = await import('@tauri-apps/api/core');
  await invoke('choose_menu_item', { id });
}

export async function newWindow(): Promise<void> {
  const { invoke } = await import('@tauri-apps/api/core');
  await invoke('new_window_command');
}

/**
 * Follows the shell's menus: File > Open sends a path, the View menu sends
 * an action. Returns a function that stops listening.
 */
export async function listenToShell(handlers: { open: (paths: string[]) => void; pending: () => void; menu: (action: MenuAction) => void; saveAs: (path: string) => void; closeRequested: (quitting: boolean) => void }): Promise<() => void> {
  const { listen } = await import('@tauri-apps/api/event');
  const stops = await Promise.all([
    listen<{ paths: string[] }>('file://open', (e) => handlers.open(e.payload.paths)),
    listen<{ action: MenuAction }>('menu', (e) => handlers.menu(e.payload.action)),
    listen('file://pending', () => handlers.pending()),
    // File > Save As: the shell has already asked where, and the path ends .tally.
    listen<{ path: string }>('file://save-as', (e) => handlers.saveAs(e.payload.path)),
    // Closing this window, or quitting, while it said it holds unsaved work (#157).
    listen<{ quitting: boolean }>('window://close-requested', (e) => handlers.closeRequested(e.payload.quitting === true)),
  ]);
  return () => stops.forEach((stop) => stop());
}

/** An optional part of Tally the person installs only if they want it (#137). */
export interface AddonStatus {
  name: string;
  installed: boolean;
  /** Came with Tally's installer, so it cannot be removed here. */
  bundled: boolean;
  version: string | null;
  canDownload: boolean;
  /** Why it cannot be downloaded, when it cannot. */
  reason?: string | null;
}

export interface AddonApi {
  status: (name: string) => Promise<AddonStatus>;
  install: (name: string, progress: (received: number, total: number | null) => void) => Promise<AddonStatus>;
  remove: (name: string) => Promise<AddonStatus | void>;
}

/** The shell's add-on commands (src-tauri/ENGINE.md). Installing or removing restarts the engine. */
export const desktopAddons: AddonApi = {
  async status(name) {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<AddonStatus>('addon_status', { name });
  },
  async install(name, progress) {
    const { invoke } = await import('@tauri-apps/api/core');
    const { listen } = await import('@tauri-apps/api/event');
    const stop = await listen<{ name: string; received: number; total: number | null }>('addon://progress', (e) => {
      if (e.payload.name === name) progress(e.payload.received, e.payload.total);
    });
    try {
      return await invoke<AddonStatus>('install_addon', { name });
    } finally {
      stop();
    }
  },
  async remove(name) {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<AddonStatus | void>('remove_addon', { name });
  },
};

/** Opens the folder holding Tally's log in the file manager, for a bug report (#147). */
export async function openLogFolder(): Promise<void> {
  const { invoke } = await import('@tauri-apps/api/core');
  await invoke('open_log_folder');
}

/** Tells the shell whether this window holds unsaved work, so closing it or quitting asks first (#157). */
export async function setWindowUnsaved(unsaved: boolean): Promise<void> {
  const { invoke } = await import('@tauri-apps/api/core');
  await invoke('set_unsaved', { unsaved });
}

/** Lets this window close after the person answered; quit carries a quit on to the other windows. */
export async function closeWindow(quit: boolean): Promise<void> {
  const { invoke } = await import('@tauri-apps/api/core');
  await invoke('close_window', { quit });
}

/** Whether Tally checks for updates, and who decided (src-tauri/UPDATES.md, #27). */
export interface UpdateStatus {
  enabled: boolean;
  /** on: checks run. user: the person switched them off. policy: their organisation did. unavailable: this build cannot update itself. */
  decided: 'on' | 'user' | 'policy' | 'unavailable';
  currentVersion: string;
}

export interface UpdateInfo {
  version: string;
  notes?: string | null;
  date?: string | null;
}

export interface UpdateApi {
  status: () => Promise<UpdateStatus>;
  setChecks: (enabled: boolean) => Promise<UpdateStatus>;
  /** The update found, or null when Tally is up to date. */
  check: () => Promise<UpdateInfo | null>;
  /** Downloads, checks the signature, installs and restarts Tally. */
  install: () => Promise<void>;
}

/** The shell's update commands. */
export const desktopUpdates: UpdateApi = {
  async status() {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<UpdateStatus>('update_status');
  },
  async setChecks(enabled) {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<UpdateStatus>('set_update_checks', { enabled });
  },
  async check() {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<UpdateInfo | null>('check_for_updates');
  },
  async install() {
    const { invoke } = await import('@tauri-apps/api/core');
    await invoke('install_update');
  },
};
