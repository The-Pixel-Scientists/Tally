// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Over a file that is another open file downloaded again later, with more
// answers in it: the way to bring what is new into the one already worked on,
// rather than starting again here (engine/tally_engine/later.py).

import { useEffect, useState } from 'react';

import { useStore } from '../app/store.tsx';
import type { DataFile, LaterOf } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { Notice } from '../fairfold/layout/Notice.tsx';
import { plural, t } from '../i18n/index.ts';
import { nextToAdd, OWN } from './changes.ts';

const leftAlone = new Set<string>(); // files whose person said to keep them apart

export function LaterNote({ file }: { file: DataFile }) {
  const { engine, files, openFile, setWantedChange } = useStore();
  const [found, setFound] = useState<{ in: string; of: LaterOf | null } | null>(null);
  const [, setLeft] = useState(0);
  // Only a file as it was opened is looked at: once it is changed, it is being worked on itself.
  const untouched = !file.steps?.length && !file.earlier?.length && files.length > 1;

  useEffect(() => {
    if (!engine || !untouched || leftAlone.has(file.id)) return;
    let live = true;
    engine.laterOf(file.id).then(
      (of) => live && setFound({ in: file.id, of }),
      () => undefined, // it is an offer, and the same is under Change
    );
    return () => {
      live = false;
    };
  }, [engine, file.id, untouched]);

  const of = untouched && found?.in === file.id ? found.of : null;
  if (!of || leftAlone.has(file.id) || !files.some((f) => f.id === of.id)) return null;
  return (
    <div role="status" className="px-7 pt-4">
      <Notice tone="info" title={t('This looks like {name}, downloaded again later', { name: of.name })}>
        <p>{plural(of.new, 'It has {n} new case. Bring it into {name} to keep the work you have done there.', 'It has {n} new cases. Bring them into {name} to keep the work you have done there.', { name: of.name })}</p>
        <div className="mt-2 flex flex-wrap gap-2">
          <Button
            onClick={() => {
              nextToAdd.set(of.id, file.id);
              void openFile(of.id).then(() => setWantedChange(OWN.add));
            }}
          >
            {t('Bring in what is new')}
          </Button>
          <Button
            onClick={() => {
              leftAlone.add(file.id);
              setLeft((n) => n + 1);
            }}
          >
            {t('Keep them apart')}
          </Button>
        </div>
      </Notice>
    </div>
  );
}
