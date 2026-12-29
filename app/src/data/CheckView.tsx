// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The engine's look over the file before any analysis: what to fix, what to
// look at, and what to note, each with its remedy when there is one.

import { useEffect, useLayoutEffect, useRef, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { Tag } from '../fairfold/layout/Tag.tsx';
import { fileVersion } from '../app/fileVersion.ts';
import { useStore } from '../app/store.tsx';
import type { Check, DataFile, Finding } from '../engine/types.ts';
import { OWN } from './changes.ts';
import { lastQuestion } from './sortDrafts.ts';
import { ENGINE_LANGUAGE, msg, plural, t, tr } from '../i18n/index.ts';

const levels = {
  fix: { tone: 'danger', word: msg('Fix') },
  look: { tone: 'warning', word: msg('Look##level of a finding') },
  note: { tone: 'info', word: msg('Note') },
} as const;

/**
 * The engine's check of the file, asked again whenever the file changes, so
 * the count on the file's bar and the list agree with the data (#15).
 */
export function useCheck(file: DataFile): { check: Check | null; error: string | null } {
  const { engine } = useStore();
  const [check, setCheck] = useState<Check | null>(null);
  const [error, setError] = useState<string | null>(null);
  const version = fileVersion(file);

  useEffect(() => {
    if (!engine) return;
    let live = true;
    setError(null);
    engine.check(file.id).then(
      (c) => live && setCheck(c),
      (e: unknown) => live && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      live = false;
    };
    // The count and the list stay as they were until the new answer comes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, file.id, version]);
  return { check, error };
}

/** Does what a finding's button says. Sorting answers is work for the person, so that opens its view, at the question named. */
export function useRemedy(): (fix: NonNullable<Finding['fix']>, variable?: string) => void {
  const { file, transform, setWorkspace, setWantedChange } = useStore();
  return ({ op, args }, variable) => {
    if (op !== 'sort_answers' || !file) return void transform({ op, ...args });
    lastQuestion.set(file.id, variable ?? String(args['var']));
    setWorkspace('data');
    setWantedChange(OWN.sort);
  };
}

/** What the file's bar counts: the findings to fix or look at, not the notes. */
export const checkCount = (check: Check | null) => (check ? check.counts.fix + check.counts.look : 0);

/** Those that read what is there as it was meant, in place. One that turns the table round, takes cases out or makes a new file is for the person to press by itself. */
const IN_PLACE = new Set(['as_numbers', 'as_dates', 'split_pair', 'split_answers', 'tidy_text', 'missing_codes', 'one_choice', 'date_groups', 'compute']);
const together = (check: Check): string[] => check.findings.filter((f) => f.level === 'fix' && f.fix && IN_PLACE.has(f.fix.op)).map((f) => f.id);

/** The first few cases that a finding tells of, each a way to go and see it. */
function Cases({ rows, name, onShow }: { rows: number[]; name?: string; onShow: (row: number, name?: string) => void }) {
  return (
    <span className="ml-1.5 inline-flex flex-wrap gap-x-2">
      {rows.map((row) => (
        <button
          key={row}
          type="button"
          onClick={() => onShow(row, name)}
          aria-label={name ? t('Show {variable} in case {n}', { variable: name, n: row + 1 }) : t('Show case {n}', { n: row + 1 })}
          className="min-h-target text-accent underline underline-offset-2 hover:no-underline"
        >
          {t('Case {n}', { n: row + 1 })}
        </button>
      ))}
    </span>
  );
}

/** Those put right by saying what a number stands for, which only the person can. */
export const TO_NAME = new Set(['codes_unnamed', 'unlabelled_values']);

export function CheckView({ check, error, onShow, onName }: { check: Check | null; error: string | null; onShow?: (row: number, name?: string) => void; onName?: (name: string) => void }) {
  const remedy = useRemedy();
  const { mendAll } = useStore();
  const [mending, setMending] = useState(false);
  // A button goes with its finding: the keyboard's place moves to the line that says how many are left.
  const count = useRef<HTMLParagraphElement>(null);
  const pressed = useRef(false);
  useLayoutEffect(() => {
    if (pressed.current && document.activeElement === document.body) count.current?.focus({ preventScroll: true });
    pressed.current = false;
  }, [check]);

  if (error) return <div className="px-7 py-6"><Notice tone="warning" title={t('The data check is not available')}>{error}</Notice></div>;
  if (!check) return <p className="px-7 py-6 text-muted">{t('Checking the file…')}</p>;

  const across = { cases: plural(check.cases, '{n} case', '{n} cases'), variables: plural(check.variables, '{n} variable', '{n} variables') };
  const all = together(check);
  return (
    <div className="min-h-0 flex-1 overflow-auto px-7 py-6">
      <div className="mx-auto flex max-w-3xl flex-col gap-5">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
          <p ref={count} tabIndex={-1} className="text-lg">
            {check.findings.length === 0
              ? t('Nothing to raise. Looked at {cases} and {variables}.', across)
              : plural(check.findings.length, '{n} thing to look at across {cases} and {variables}.', '{n} things to look at across {cases} and {variables}.', across)}
          </p>
          {(all.length > 1 || mending) && (
            <Button
              variant="primary"
              aria-busy={mending}
              onClick={() => {
                if (mending) return;
                pressed.current = true;
                setMending(true);
                void mendAll(all).finally(() => setMending(false));
              }}
            >
              {mending ? t('Making the fixes…') : all.length === 2 ? t('Make both fixes') : t('Make all {n} fixes', { n: all.length })}
            </Button>
          )}
        </div>
        <ul className="flex flex-col gap-3">
          {check.findings.map((f) => (
            <li key={f.id} className="flex flex-col gap-2 rounded-lg border border-divider bg-surface p-4 shadow-(--shadow-raised)">
              <div className="flex items-center gap-2.5">
                <Tag tone={levels[f.level].tone}>{tr(levels[f.level].word)}</Tag>
                <h3 lang={ENGINE_LANGUAGE} className="font-semibold">{f.title}</h3>
              </div>
              <p lang={ENGINE_LANGUAGE} className="text-body text-muted">{f.detail}</p>
              {onShow && f.at && f.at.length > 0 && <p className="text-sm"><Cases rows={f.at} onShow={onShow} /></p>}
              {f.vars.length > 0 && (
                <ul className="flex flex-wrap gap-2 text-sm">
                  {f.vars.map((v) => (
                    <li key={v.name} className="rounded-md bg-sunken px-2 py-0.5">
                      <span className="font-semibold">{v.name}</span> <span lang={ENGINE_LANGUAGE} className="text-muted">{v.note}</span>
                      {onShow && v.cases && v.cases.length > 0 && <Cases rows={v.cases} name={v.name} onShow={onShow} />}
                      {onName && TO_NAME.has(f.id) && (
                        <button
                          type="button"
                          onClick={() => {
                            pressed.current = true;
                            onName(v.name);
                          }}
                          aria-label={t('Say what the numbers in {variable} mean', { variable: v.name })}
                          className="ml-1.5 min-h-target text-accent underline underline-offset-2 hover:no-underline"
                        >
                          {t('Say what they mean')}
                        </button>
                      )}
                    </li>
                  ))}
                  {f.more > 0 && <li className="px-1 py-0.5 text-muted">{t('and {n} more', { n: f.more })}</li>}
                </ul>
              )}
              {(f.fix || f.ways) && (
                <div className="flex flex-wrap gap-2">
                  {(f.ways ?? [f.fix!]).map((way) => (
                    <Button key={way.label} variant="secondary" onClick={() => {
                      pressed.current = true;
                      remedy(way);
                    }}>
                      <span lang={ENGINE_LANGUAGE}>{way.label}</span>
                    </Button>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
