// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The engine's look over the file before any analysis: what to fix, what to
// look at, and what to note, each with its remedy when there is one.

import { useEffect, useState } from 'react';

import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { Tag } from '../fairfold/layout/Tag.tsx';
import { useStore } from '../app/store.tsx';
import type { Check, DataFile } from '../engine/types.ts';

const levels = {
  fix: { tone: 'danger', word: 'Fix' },
  look: { tone: 'warning', word: 'Look' },
  note: { tone: 'info', word: 'Note' },
} as const;

/**
 * The engine's check of the file, asked again whenever the file changes, so
 * the count on the file's bar and the list agree with the data (#15).
 */
export function useCheck(file: DataFile): { check: Check | null; error: string | null } {
  const { engine } = useStore();
  const [check, setCheck] = useState<Check | null>(null);
  const [error, setError] = useState<string | null>(null);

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
  }, [engine, file.id, file.changed_at, file.weight]);
  return { check, error };
}

/** What the file's bar counts: the findings to fix or look at, not the notes. */
export const checkCount = (check: Check | null) => (check ? check.counts.fix + check.counts.look : 0);

export function CheckView({ check, error }: { check: Check | null; error: string | null }) {
  const { transform } = useStore();

  if (error) return <div className="px-7 py-6"><Notice tone="warning" title="The data check is not available">{error}</Notice></div>;
  if (!check) return <p className="px-7 py-6 text-muted">Checking the file…</p>;

  return (
    <div className="min-h-0 flex-1 overflow-auto px-7 py-6">
      <div className="mx-auto flex max-w-3xl flex-col gap-5">
        <p className="text-lg">
          {check.findings.length === 0
            ? `Nothing to raise across ${check.cases.toLocaleString('en-GB')} cases and ${check.variables.toLocaleString('en-GB')} variables.`
            : `${check.findings.length} ${check.findings.length === 1 ? 'thing' : 'things'} to look at across ${check.cases.toLocaleString('en-GB')} cases and ${check.variables.toLocaleString('en-GB')} variables.`}
        </p>
        <ul className="flex flex-col gap-3">
          {check.findings.map((f) => (
            <li key={f.id} className="flex flex-col gap-2 rounded-lg border border-divider bg-surface p-4 shadow-(--shadow-raised)">
              <div className="flex items-center gap-2.5">
                <Tag tone={levels[f.level].tone}>{levels[f.level].word}</Tag>
                <h3 className="font-semibold">{f.title}</h3>
              </div>
              <p className="text-body text-muted">{f.detail}</p>
              {f.vars.length > 0 && (
                <ul className="flex flex-wrap gap-2 text-sm">
                  {f.vars.map((v) => (
                    <li key={v.name} className="rounded-md bg-sunken px-2 py-0.5">
                      <span className="font-semibold">{v.name}</span> <span className="text-muted">{v.note}</span>
                    </li>
                  ))}
                </ul>
              )}
              {f.fix && (
                <div>
                  <Button variant="secondary" onClick={() => void transform({ op: f.fix!.op, ...f.fix!.args })}>
                    {f.fix.label}
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
