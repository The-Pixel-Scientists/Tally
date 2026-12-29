// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Over a file as it was opened, where another open file has been worked on
// and has the same questions. Either this one is that file downloaded again
// later, with more answers in it, and what is new is brought in there. Or it is
// the next of its kind, such as this month's after last month's, and what was
// done there is done here (engine/tally_engine/later.py).

import { useEffect, useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { DataFile, LaterOf, WorkedOn } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { plural, t } from '../i18n/index.ts';
import { nextToAdd, OWN } from './changes.ts';

const leftAlone = new Set<string>(); // files whose person said to keep them apart

export function LaterNote({ file }: { file: DataFile }) {
  const { engine, files, openFile, setWantedChange, transform, replayReport } = useStore();
  const [found, setFound] = useState<{ in: string; later: LaterOf | null; same: WorkedOn | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [, setLeft] = useState(0);
  // Only a file as it was opened is looked at: once it is changed, it is being worked on itself.
  const untouched = !file.steps?.length && !file.earlier?.length && files.length > 1;

  useEffect(() => {
    if (!engine || !untouched || leftAlone.has(file.id)) return;
    let live = true;
    engine.laterOf(file.id).then(
      (by) => live && setFound({ in: file.id, ...by }),
      () => undefined, // it is an offer, and the same is under Change
    );
    return () => {
      live = false;
    };
  }, [engine, file.id, untouched]);

  const here = found?.in === file.id && !leftAlone.has(file.id) ? found : null;
  const of = here?.later ?? here?.same;
  if (!of || (!untouched && !busy) || !files.some((f) => f.id === of.id)) return null;

  const together = () => {
    nextToAdd.set(of.id, file.id);
    void openFile(of.id).then(() => setWantedChange(OWN.add));
  };
  const leave = (words: string) => (
    <Button
      disabled={busy}
      onClick={() => {
        leftAlone.add(file.id);
        setLeft((n) => n + 1);
      }}
    >
      {words}
    </Button>
  );

  if (here?.later)
    return (
      <div role="status" className="px-7 pt-4">
        <Notice tone="info" title={t('This looks like {name}, downloaded again later', { name: here.later.name })}>
          <p>{plural(here.later.new, 'It has {n} new case. Bring it into {name} to keep the work you have done there.', 'It has {n} new cases. Bring them into {name} to keep the work you have done there.', { name: here.later.name })}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button onClick={together}>{t('Bring in what is new')}</Button>
            {leave(t('Keep them apart'))}
          </div>
        </Notice>
      </div>
    );

  const { name, changes, results } = here!.same!;
  const again = async () => {
    setBusy(true);
    try {
      if (changes && !(await transform({ op: 'same_work', other: of.id }))) return;
      leftAlone.add(file.id);
      if (results) await replayReport(of.id);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div role="status" className="px-7 pt-4">
      <Notice tone="info" title={t('This has the same questions as {name}', { name })}>
        <p>
          {[
            changes ? plural(changes, 'Tally can make the change you made there to this file too.', 'Tally can make the {n} changes you made there to this file too.') : '',
            results ? plural(results, 'It can run the analysis in that Report on these answers.', 'It can run the {n} analyses in that Report on these answers.') : '',
            t('To see what has moved between the two, put them together.'),
          ]
            .filter(Boolean)
            .join(' ')}
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button disabled={busy} aria-busy={busy || undefined} onClick={() => void again()}>
            {busy ? t('Working…') : t('Do the same here')}
          </Button>
          <Button disabled={busy} onClick={together}>
            {t('Put them together')}
          </Button>
          {leave(t('Leave it as it is'))}
        </div>
      </Notice>
    </div>
  );
}
