// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The plugins installed, and the question asked before one is (#38). Opening
// a plugin's file never installs it: the person sees who wrote it and what it
// adds, then says.

import { useCallback, useEffect, useMemo, useState } from 'react';

import type { Engine, PluginFile } from '../engine/client.ts';
import type { Catalogue, Plugin, Plugins } from '../engine/types.ts';
import { t } from '../i18n/index.ts';

export interface PluginAsk {
  plugin: Plugin;
  /** The version installed now, when this would take its place. */
  replaces: { version: string; author: string } | null;
}

export interface PluginStore {
  /** Null until the engine has said. */
  installed: Plugins | null;
  /** A plugin the person opened, waiting for them to say. */
  ask: PluginAsk | null;
  open: (from: PluginFile) => Promise<void>;
  answer: (install: boolean) => Promise<void>;
  remove: (plugin: Plugin) => Promise<void>;
}

export const isPluginFile = (name: string) => /\.tallyplugin$/i.test(name);

export function usePlugins(
  engine: Engine | null,
  ready: boolean,
  { setCatalogue, say, fail }: { setCatalogue: (now: Catalogue) => void; say: (text: string, tone?: 'neutral' | 'danger' | 'success') => void; fail: (error: unknown) => void },
): PluginStore {
  const [installed, setInstalled] = useState<Plugins | null>(null);
  const [waiting, setWaiting] = useState<(PluginAsk & { from: PluginFile }) | null>(null);

  // Asked again each time the engine starts: it restarts when Python for plugins is downloaded or removed.
  useEffect(() => {
    if (!engine || !ready) return;
    let live = true;
    engine.plugins().then((now) => live && setInstalled(now), () => undefined);
    return () => {
      live = false;
    };
  }, [engine, ready]);

  const open = useCallback(
    async (from: PluginFile) => {
      if (!engine) return;
      try {
        setWaiting({ ...(await engine.lookAtPlugin(from)), from });
      } catch (error) {
        fail(error);
      }
    },
    [engine, fail],
  );

  const answer = useCallback(
    async (install: boolean) => {
      const asked = waiting;
      setWaiting(null);
      if (!engine || !asked || !install) return;
      try {
        const now = await engine.installPlugin(asked.from, asked.plugin.sha256);
        setInstalled(now);
        setCatalogue(await engine.catalogue());
        const { name } = asked.plugin;
        say(now.ready ? t('Installed {name}. Find what it adds under “From plugins” in Expert.', { name }) : t('Installed {name}. To run it, get Python for plugins under Preferences.', { name }), 'success');
      } catch (error) {
        fail(error);
      }
    },
    [engine, waiting, setCatalogue, say, fail],
  );

  const remove = useCallback(
    async (plugin: Plugin) => {
      if (!engine) return;
      try {
        setInstalled(await engine.removePlugin(plugin.id));
        setCatalogue(await engine.catalogue());
        say(t('Removed {name}. Results it gave stay in your reports.', { name: plugin.name }));
      } catch (error) {
        fail(error);
      }
    },
    [engine, setCatalogue, say, fail],
  );

  return useMemo(() => ({ installed, ask: waiting, open, answer, remove }), [installed, waiting, open, answer, remove]);
}
