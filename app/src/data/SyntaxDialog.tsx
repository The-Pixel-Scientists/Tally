// SPDX-License-Identifier: AGPL-3.0-or-later
//
// SPSS syntax used on the open file. It is pasted or read from a .sps file,
// and the engine says line by line what it would do and what it leaves out
// before anything is changed.

import { useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';

import { useStay } from '../app/stay.ts';
import { useStore } from '../app/store.tsx';
import type { DataFile, SyntaxLook } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { plural, t } from '../i18n/index.ts';
import { useRefused } from '../ui/Refused.tsx';

/** SPSS saves syntax as UTF-8, or in Windows' own letters in older versions. */
async function words(file: File): Promise<string> {
  const bytes = await file.arrayBuffer();
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder('windows-1252').decode(bytes);
  }
}

const PAUSE = 400; // after the last key, before the engine is asked

export function SyntaxDialog({ file, onClose }: { file: DataFile; onClose: () => void }) {
  const { engine, transform } = useStore();
  useStay(onClose);
  const id = useId();
  const [text, setText] = useState('');
  const [look, setLook] = useState<{ of: string; found?: SyntaxLook; problem?: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const chooser = useRef<HTMLInputElement>(null);
  const current = look?.of === text ? look : null;
  const ready = (current?.found?.done.length ?? 0) > 0;
  const { refuse, refused } = useRefused(ready ? null : !text.trim() ? t('Type or paste some syntax first.') : !current ? t('Still reading it.') : t('There is nothing here for Tally to do.'));

  useEffect(() => {
    if (!engine || !text.trim()) return;
    let stale = false;
    const timer = setTimeout(() => {
      engine.lookAtSyntax(file.id, text).then(
        (found) => !stale && setLook({ of: text, found }),
        (error: unknown) => !stale && setLook({ of: text, problem: error instanceof Error ? error.message : t('The syntax could not be read.') }),
      );
    }, PAUSE);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [engine, file.id, text]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready) return refuse();
    if (saving) return;
    setSaving(true);
    const ok = await transform({ op: 'syntax', text });
    setSaving(false);
    if (ok) onClose();
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={t('Use SPSS syntax')}
      description={t('Labels, missing codes, measures, recodes and computed variables, from syntax written for this data. Analyses are not run.')}
      wide
      actions={
        <>
          {refused}
          <Button onClick={onClose}>{t('Cancel')}</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} aria-disabled={!ready || saving || undefined}>
            {saving ? t('Working…') : t('Use the syntax')}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={(e) => void submit(e)} className="grid gap-4" noValidate>
        <div className="grid gap-1.5">
          <div className="flex items-end justify-between gap-3">
            <label htmlFor={`${id}-text`} className="text-sm font-semibold">
              {t('Syntax')}
            </label>
            <Button onClick={() => chooser.current?.click()}>{t('Choose a syntax file…')}</Button>
            <input
              ref={chooser}
              type="file"
              accept=".sps,.txt"
              className="sr-only"
              tabIndex={-1}
              aria-label={t('SPSS syntax file')}
              onChange={(e) => {
                const chosen = e.target.files?.[0];
                e.target.value = '';
                if (chosen) void words(chosen).then(setText);
              }}
            />
          </div>
          <textarea
            id={`${id}-text`}
            data-autofocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={9}
            spellCheck={false}
            placeholder={"VARIABLE LABELS q1 'How satisfied are you?'.\nVALUE LABELS q1 1 'Not at all' 5 'Very'.\nMISSING VALUES q1 (9)."}
            className="w-full rounded-md border border-edge bg-surface px-2.5 py-2 font-mono text-sm"
          />
        </div>
        <div aria-live="polite" className="grid gap-3 text-sm">
          {text.trim() && !current && <p className="text-muted">{t('Reading…')}</p>}
          {text.trim() && current?.problem && <p className="rounded-md bg-warning-soft px-3 py-2 text-ink">{current.problem}</p>}
          {text.trim() && current?.found && (
            <>
              {current.found.done.length === 0 && current.found.left.length === 0 && <p className="text-muted">{t('There is nothing here for Tally to do.')}</p>}
              {current.found.left.length > 0 && (
                <Lines title={plural(current.found.left.length, '{n} thing left out', '{n} things left out')} lines={current.found.left.map((x) => ({ line: x.line, command: x.command, words: x.why }))} />
              )}
              {current.found.done.length > 0 && (
                <Lines title={plural(current.found.done.length, '{n} command Tally will use', '{n} commands Tally will use')} lines={current.found.done.map((x) => ({ line: x.line, command: x.command, words: x.say }))} />
              )}
            </>
          )}
        </div>
      </form>
    </Dialog>
  );
}

function Lines({ title, lines }: { title: string; lines: { line: number; command: string; words: string }[] }) {
  return (
    <section>
      <h3 className="mb-1 font-semibold">{title}</h3>
      {/* A long list scrolls by itself, so it is a stop of its own for the keyboard. */}
      <div role="region" aria-label={title} tabIndex={0} className="max-h-44 overflow-y-auto rounded-md border border-divider">
        <ul className="divide-y divide-divider">
          {lines.map((x, i) => (
            <li key={i} className="grid grid-cols-[4.5rem_1fr] gap-2 px-3 py-1.5">
              <span className="text-muted">{t('Line {n}', { n: x.line })}</span>
              <span>
                <span className="font-mono text-xs">{x.command}</span> <span className="block">{x.words}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
