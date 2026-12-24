// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Chooses the theme every download takes (#102): Fairfold, or a theme file
// the person added. A file is checked before it is kept; one that would
// leave words or chart marks too faint to read is refused, with each reason.

import { DropdownMenu } from 'radix-ui';
import { useRef, useState } from 'react';

import { Button, buttonClassName } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { useStore } from '../app/store.tsx';
import { useFocusBack } from '../ui/focusBack.ts';
import { Icon } from '../ui/icons.tsx';
import { addTheme, chooseTheme, FAIRFOLD, keepTheme, readTheme, removeTheme, themesFor, useThemes, type ReportTheme } from './theme.ts';
import { t } from '../i18n/index.ts';

const item = 'flex cursor-default items-center gap-2 rounded-sm px-2.5 py-1.5 text-sm outline-none select-none data-highlighted:bg-sunken';

/** A few of a theme's chart colours, to tell themes apart at a glance. */
function Swatches({ theme }: { theme?: ReportTheme }) {
  const colours = theme ? [theme.light.accent, ...theme.light.series.slice(0, 4)] : ['var(--color-ink)', ...[1, 2, 3, 4].map((i) => `var(--color-series-${i})`)];
  return (
    <span aria-hidden="true" className="ml-auto flex gap-0.5">
      {colours.map((c, i) => (
        <span key={i} className="size-3 rounded-full border border-divider" style={{ background: c }} />
      ))}
    </span>
  );
}

export function ThemeMenu() {
  const { say, file, setReportTheme } = useStore();
  const { themes, chosen } = themesFor(file, useThemes());
  const input = useRef<HTMLInputElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const [told, setTold] = useState<{ title: string; about?: string; lines: string[] } | null>(null);
  useFocusBack(told !== null, button);

  // The choice is this report's, and what the next new report starts with.
  function choose(theme: ReportTheme | undefined) {
    // A theme that came with a project stays on the list when another is chosen.
    if (chosen) keepTheme(chosen);
    if (theme) keepTheme(theme);
    chooseTheme(theme?.name);
    void setReportTheme(theme);
  }

  async function add(file: File) {
    const check = readTheme(await file.text());
    if (check.other) {
      setTold({
        title: t('{name} is not a theme file', { name: file.name }),
        about: t('A theme file is JSON and has "tally_theme": 1 in it. How to make one, with an example to start from: {address}', { address: 'github.com/The-Pixel-Scientists/Tally/blob/main/docs/THEMES.md' }),
        lines: [],
      });
      return;
    }
    if (!check.theme) {
      setTold({ title: t('{name} cannot be used', { name: file.name }), lines: check.problems });
      return;
    }
    if (chosen) keepTheme(chosen);
    addTheme(check.theme);
    void setReportTheme(check.theme);
    if (check.warnings.length) setTold({ title: t('Added {name}, with a caution', { name: check.theme.name }), lines: check.warnings });
    else say(t('Added the theme {name}. Downloads use it.', { name: check.theme.name }), 'success');
  }

  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger ref={button} className={buttonClassName('secondary')}>
          {t('Theme: {name}', { name: chosen?.name ?? FAIRFOLD })}
          <Icon name="chevron" className="rotate-90" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content collisionPadding={8} align="end" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) overflow-y-auto w-72 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
            <DropdownMenu.Label className="px-2.5 py-1 text-xs text-muted">{t('Colours, type and logo of every download')}</DropdownMenu.Label>
            <DropdownMenu.RadioGroup value={chosen?.name ?? FAIRFOLD} onValueChange={(name) => choose(themes.find((theme) => theme.name === name))}>
              {[undefined, ...themes].map((theme) => (
                <DropdownMenu.RadioItem key={theme?.name ?? FAIRFOLD} value={theme?.name ?? FAIRFOLD} className={item}>
                  <span className="w-3 text-center">
                    <DropdownMenu.ItemIndicator>
                      <Icon name="check" className="size-3.5" />
                    </DropdownMenu.ItemIndicator>
                  </span>
                  {theme?.name ?? FAIRFOLD}
                  <Swatches theme={theme} />
                </DropdownMenu.RadioItem>
              ))}
            </DropdownMenu.RadioGroup>
            <DropdownMenu.Separator className="my-1 h-px bg-divider" />
            <DropdownMenu.Item className={item} onSelect={() => input.current?.click()}>
              {t('Add a theme file…')}
            </DropdownMenu.Item>
            {chosen && (
              <DropdownMenu.Item
                className={item}
                onSelect={() => {
                  removeTheme(chosen.name);
                  void setReportTheme(undefined);
                  say(t('Removed the theme {name}. Downloads use Fairfold.', { name: chosen.name }), 'neutral');
                }}
              >
                {t('Remove {name}', { name: chosen.name })}
              </DropdownMenu.Item>
            )}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <input
        ref={input}
        type="file"
        accept=".json,application/json"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = '';
          if (file) void add(file);
        }}
      />
      <Dialog
        open={told !== null}
        onOpenChange={(open) => !open && setTold(null)}
        title={told?.title ?? ''}
        description={told?.about ?? t('A theme is checked in its light and dark colours, so every reader can read the words and tell the charts apart.')}
        actions={
          <Button data-autofocus onClick={() => setTold(null)}>
            {t('Close')}
          </Button>
        }
      >
        {!!told?.lines.length && (
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {told.lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
      </Dialog>
    </>
  );
}
