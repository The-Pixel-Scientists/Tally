// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Another open file's cases or variables added to this one, such as a new
// wave of a survey. The engine lines the two up by what their answers mean
// (engine/tally_engine/waves.py). The dialog shows what that will do before
// it is done, and asks what only a person can say.

import { useEffect, useId, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';

import { useStay } from '../app/stay.ts';
import { useStore } from '../app/store.tsx';
import { SlotPicker } from '../analyse/SlotPicker.tsx';
import type { DataFile, LineUp, LineUpAsk } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { nextToAdd } from './changes.ts';
import { namesApart } from './namesApart.ts';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { locale, msg, plural, t, tr } from '../i18n/index.ts';
import { distinguish } from '../shell/FileItem.tsx';
import { useRefused } from '../ui/Refused.tsx';

const PAUSE = 300; // after the last change, before the engine is asked
const input = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm font-normal';

const ANSWERS = {
  same: msg('The same answers in other words'),
  different: msg('Different answers: give the added ones codes of their own'),
  apart: msg('Another question: keep it apart, as a variable of its own'),
};

const SPELLINGS = {
  same: msg('The same answers: spell them as they are here'),
  different: msg('Different answers: count them apart'),
  apart: ANSWERS.apart,
};

export function AddFileDialog({ file, onClose }: { file: DataFile; onClose: () => void }) {
  const { engine, files, transform } = useStore();
  const id = useId();
  const others = files.filter((f) => f.id !== file.id);
  const [other, setOther] = useState('');
  const [how, setHow] = useState<'add_cases' | 'add_variables' | 'later'>('add_cases');
  const [mark, setMark] = useState('wave');
  const [here, setHere] = useState(file.name);
  const [said, setSaid] = useState(false); // these cases were given a name, which stays
  const [there, setThere] = useState('');
  const [keys, setKeys] = useState<string[]>([]);
  const [named, setNamed] = useState<Record<string, string>>({}); // what a key is called in the other file, where that is something else
  const [names, setNames] = useState<NonNullable<LineUp['names']>>([]);
  const [turned, setTurned] = useState(false); // to its variables, for more about the same cases
  const [ending, setEnding] = useState('');
  const [apart, setApart] = useState<{ here: string; there: string } | null>(null); // what the answers of the same people here and there are called, such as before and after
  const [same, setSame] = useState<Record<string, string>>({}); // names there that the person says are a name here, written another way
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [look, setLook] = useState<{ of: string; found?: LineUp; problem?: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [offered, setOffered] = useState(false); // to bring in only what is new

  const chosen = others.find((f) => f.id === other);
  const called = (name: string) => file.variables.find((v) => v.name === name)?.label || name;
  const marked = file.variables.some((v) => v.name.toLowerCase() === mark.trim().toLowerCase());
  const ticked = Object.entries(same).filter(([theirs, mine]) => look?.found?.near?.some((n) => n.there === theirs && n.here === mine)); // of the key as it is now
  const body =
    how === 'add_cases'
      ? { other, how, answers, ...(mark.trim() ? { mark: mark.trim(), here: here.trim(), there: there.trim() } : {}) }
      : how === 'later'
        ? { other, how }
      : { other, how, keys, ...(keys.some((k) => named[k]) ? { named: Object.fromEntries(keys.flatMap((k) => (named[k] ? [[k, named[k]]] : []))) } : {}), ...(ending.trim() ? { ending: ending.trim(), ...(apart ? { called: apart } : {}) } : {}), ...(ticked.length > 0 ? { same: Object.fromEntries(ticked) } : {}) };
  const sent = JSON.stringify(body);
  const enough = other !== '' && (how !== 'add_variables' || keys.length > 0);
  const current = look?.of === sent ? look : null;
  const asks = how === 'add_cases' && enough ? (look?.found?.asks ?? []) : [];
  const open = asks.filter((a) => a.must && !a.options.includes(answers[a.var] as never));
  const near = how === 'add_variables' && enough ? (look?.found?.near ?? []) : [];
  const unnamed = how === 'add_variables' ? (current?.found?.unnamed ?? []) : [];
  const ready = enough && current?.found !== undefined && open.length === 0 && unnamed.length === 0;
  const { refuse, refused } = useRefused(
    ready
      ? null
      : others.length === 0
        ? t('Open the other file first.')
        : other === ''
          ? t('Choose the file to add from.')
          : !enough
            ? t('Choose a variable to match the cases on.')
            : !current
              ? t('Still comparing the files.')
              : open.length > 0
                ? t('Say what each code with another label is.')
                : unnamed.length > 0
                  ? t('Say what {name} is called in the other file.', { name: called(unnamed[0]!) })
                : t('These two cannot be put together as they are.'),
  );

  useEffect(() => {
    if (!engine || !enough) return;
    let stale = false;
    const timer = setTimeout(() => {
      engine.lineUp(file.id, JSON.parse(sent) as Record<string, unknown>).then(
        (found) => {
          if (stale) return;
          setLook({ of: sent, found });
          if (found.names) setNames(found.names);
          // Found to be more about these cases, and not more of them.
          if (found.beside && how === 'add_cases' && !turned) {
            setTurned(true);
            setHow('add_variables');
            setKeys([found.beside.key]);
            setNamed({ [found.beside.key]: found.beside.there });
          }
          // Found to be these cases again, with more: that is what it is for, unless the person says otherwise.
          if (found.later && how === 'add_cases' && !offered) {
            setOffered(true);
            setHow('later');
          }
        },
        (error: unknown) => !stale && setLook({ of: sent, problem: error instanceof Error ? error.message : t('The files could not be compared.') }),
      );
    }, PAUSE);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [engine, file.id, sent, enough, how, offered, turned]);

  function choose(next: string, name = others.find((f) => f.id === next)?.name ?? '') {
    setOther(next);
    setAnswers({});
    setOffered(false);
    if (how === 'later' || turned) setHow('add_cases');
    if (turned || apart) setKeys([]);
    if (apart) {
      setApart(null);
      setEnding('');
      setHow('add_cases');
    }
    setTurned(false);
    setSame({});
    setNamed({});
    setNames([]);
    setLook(null);
    const [these, those] = namesApart(file.name, name);
    if (!said) setHere(these);
    setThere(those);
  }

  /** The same people asked again: each one's answers there go beside those here. */
  function sideBySide({ key, there: called }: NonNullable<LineUp['twice']>) {
    const [these, those] = namesApart(file.name, chosen?.name ?? '');
    const short = those.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    setApart({ here: these, there: those });
    setEnding(short && short.length <= 16 ? `_${short}` : '_2');
    setKeys([key]);
    setNamed({ [key]: called });
    setHow('add_variables');
  }

  // Come from the file to add from, which says it is this one again.
  useEffect(() => {
    const next = nextToAdd.get(file.id);
    nextToAdd.delete(file.id);
    if (next) choose(next);
    else if (others.length === 1) choose(others[0]!.id); // there is no other to mean
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // A file opened while this is up is one to add from: this file stays, and the new one is chosen.
  useStay(onClose, ({ id: opened, name }) => choose(opened, name));
  const openAnother = (
    <Button className="justify-self-start" onClick={() => window.dispatchEvent(new CustomEvent('tally:open'))}>
      {others.length === 0 ? t('Open a file…') : t('Open another file…')}
    </Button>
  );

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready) return refuse();
    if (saving) return;
    setSaving(true);
    const ok = await transform(how === 'later' ? { op: 'later', other } : { op: 'merge', ...body });
    setSaving(false);
    if (ok) onClose();
  }

  const must = asks.filter((a) => a.must);
  const spelt = asks.filter((a) => !a.must && a.spelling);
  const reworded = asks.filter((a) => !a.must && !a.spelling);
  return (
    <Dialog
      open
      onOpenChange={(next) => !next && onClose()}
      title={t('Add cases or variables from another file')}
      description={t('A new wave of a survey, say, or more about the same people. Answers are matched by their labels, and what will happen is shown here first.')}
      wide
      actions={
        <>
          {refused}
          <Button onClick={onClose}>{t('Cancel')}</Button>
          <Button variant="primary" type="submit" form={`${id}-form`} aria-disabled={!ready || saving || undefined}>
            {saving ? t('Working…') : t('Add')}
          </Button>
        </>
      }
    >
      <form id={`${id}-form`} onSubmit={(e) => void submit(e)} className="grid gap-5" noValidate>
        {others.length === 0 ? (
          <>
            <p className="text-sm text-muted">{t('No other file is open. Open the file to add from: this one stays as it is until you press Add.')}</p>
            {openAnother}
          </>
        ) : (
          <>
            <Labelled label={t('From')}>
              <select value={other} onChange={(e) => choose(e.target.value)} className={input}>
                <option value="">{t('Choose a file')}</option>
                {others.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} ({[plural(f.rows, '{n} case', '{n} cases'), plural(f.variables, '{n} variable', '{n} variables'), distinguish(f, files)].filter(Boolean).join(', ')})
                  </option>
                ))}
              </select>
            </Labelled>
            {!other && openAnother}
            <fieldset className="grid gap-2">
              <legend className="mb-1 text-sm font-semibold">{t('Add')}</legend>
              {offered && <Way name={id} on={how === 'later'} choose={() => setHow('later')} label={t('Only what is new in it')} hint={t('It is this file, downloaded again later. What you have done here is done to the new cases too.')} />}
              <Way name={id} on={how === 'add_cases'} choose={() => setHow('add_cases')} label={t('Its cases, below these')} hint={t('Other people asked the same questions, such as a new wave.')} />
              <Way name={id} on={how === 'add_variables'} choose={() => setHow('add_variables')} label={t('Its variables, beside these')} hint={t('More about the same people. Each case here gets the values of the case there with the same key.')} />
            </fieldset>
            {how === 'later' ? null : how === 'add_cases' ? (
              <fieldset className="grid gap-3">
                <legend className="mb-1 text-sm font-semibold">{t('Telling the two apart')}</legend>
                <div className="grid gap-3 sm:grid-cols-3">
                  <Labelled label={t('Variable')} hint={t('Compare by this one afterwards. Leave it empty for none.')}>
                    <input value={mark} onChange={(e) => setMark(e.target.value)} spellCheck={false} className={input} />
                  </Labelled>
                  {mark.trim() !== '' && !marked && (
                    <Labelled label={t('Cases here are')}>
                      <input value={here} onChange={(e) => { setSaid(true); setHere(e.target.value); }} className={input} />
                    </Labelled>
                  )}
                  {mark.trim() !== '' && (
                    <Labelled label={t('Added cases are')} {...(marked ? { hint: t('They join the ones already in {name}.', { name: mark.trim() }) } : {})}>
                      <input value={there} onChange={(e) => setThere(e.target.value)} className={input} />
                    </Labelled>
                  )}
                </div>
              </fieldset>
            ) : (
              <>
                <SlotPicker
                  slot={{ id: 'keys', label: t('Match cases on'), hint: t('What says which case is which in both files, such as a student number.'), min: 1, max: 3, measures: ['nominal', 'ordinal', 'scale'], types: ['number', 'text', 'date'] }}
                  variables={file.variables}
                  chosen={keys}
                  onChange={setKeys}
                />
                {keys
                  .filter((k) => names.length > 0 && (named[k] || unnamed.includes(k)))
                  .map((k) => (
                    <Labelled key={k} label={t('What {name} is called in {file}', { name: called(k), file: chosen?.name ?? '' })}>
                      <select value={named[k] ?? ''} onChange={(e) => setNamed((all) => ({ ...all, [k]: e.target.value }))} className={input}>
                        <option value="">{t('Choose')}</option>
                        {names.map((v) => (
                          <option key={v.name} value={v.name}>
                            {v.label || v.name}
                          </option>
                        ))}
                      </select>
                    </Labelled>
                  ))}
                <Labelled label={t('Ending for variables both files have')} hint={t('Such as _2, to bring them in beside these. Left empty, they stay as they are here.')}>
                  <input value={ending} onChange={(e) => setEnding(e.target.value)} spellCheck={false} className="min-h-control w-32 rounded-md border border-edge bg-surface px-2.5 text-sm font-normal" />
                </Labelled>
              </>
            )}
            {how === 'add_cases' && current?.found?.twice && (
              <div className="grid justify-items-start gap-2 rounded-md border border-info/25 bg-info-soft px-3 py-2 text-sm">
                <p>
                  {t('{n} of the {of} people there are in this file too, by “{name}”. To see how each of them changed, put their two sets of answers side by side. Below these, they would count as different people.', {
                    n: current.found.twice.matched.toLocaleString(locale()),
                    of: current.found.twice.of.toLocaleString(locale()),
                    name: called(current.found.twice.key),
                  })}
                </p>
                <Button onClick={() => current.found?.twice && sideBySide(current.found.twice)}>{t('Put their answers side by side')}</Button>
              </div>
            )}
            {must.length > 0 && (
              <Asks title={t('The same code, another label')} about={t('Say what each of these is before the cases are added.')} asks={must} answers={answers} onAnswer={(name, to) => setAnswers((a) => ({ ...a, [name]: to }))} />
            )}
            {spelt.length > 0 && (
              <Asks title={t('The same words, spelt differently')} about={t('Counted as one answer unless you say otherwise.')} asks={spelt} answers={answers} onAnswer={(name, to) => setAnswers((a) => ({ ...a, [name]: to }))} />
            )}
            {reworded.length > 0 && (
              <Asks title={t('Worded differently')} about={t('Lined up by name. Check that they ask the same thing.')} asks={reworded} answers={answers} onAnswer={(name, to) => setAnswers((a) => ({ ...a, [name]: to }))} />
            )}
            {near.length > 0 && (
              <fieldset className="grid gap-1.5 text-sm">
                <legend className="mb-1 font-semibold">{t('Nearly the same')}</legend>
                <p className="mb-1 text-muted">{t('These have no match as they are written. Tick any that are one and the same.')}</p>
                {near.map(({ here: mine, there: theirs }) => (
                  <label key={theirs} className="flex cursor-pointer items-start gap-2.5">
                    <input
                      type="checkbox"
                      checked={same[theirs] === mine}
                      onChange={(e) => {
                        const { [theirs]: _, ...rest } = same;
                        setSame(e.target.checked ? { ...rest, [theirs]: mine } : rest);
                      }}
                      className="mt-0.5 size-4 accent-(--color-accent)"
                    />
                    {t('{theirs} there is {mine} here', { theirs, mine })}
                  </label>
                ))}
              </fieldset>
            )}
            <div aria-live="polite" className="grid gap-2 text-sm">
              {enough && !current && <p className="text-muted">{t('Comparing the files…')}</p>}
              {enough && current?.problem && <p className="rounded-md bg-warning-soft px-3 py-2 text-ink">{current.problem}</p>}
              {current?.found && chosen && unnamed.length === 0 && (
                <>
                  <h3 className="font-semibold">{t('What will happen')}</h3>
                  <ul className="grid list-disc gap-1 pl-5">
                    {how === 'later' && current.found.later && (
                      <li>
                        {current.found.later.new === 0
                          ? t('It has no new cases.')
                          : plural(current.found.later.new, '{n} new case is added below the {here} that are here already, and the file will have {total}.', '{n} new cases are added below the {here} that are here already, and the file will have {total}.', { here: current.found.later.here.toLocaleString(locale()), total: current.found.rows.toLocaleString(locale()) })}
                      </li>
                    )}
                    {how === 'add_cases' && (
                      <li>
                        {plural(chosen.rows, '{n} case is added, and the file will have {total}.', '{n} cases are added, and the file will have {total}.', { total: current.found.rows.toLocaleString(locale()) })}{' '}
                        {plural(current.found.shared, '{n} variable lines up.', '{n} variables line up.')}
                      </li>
                    )}
                    {current.found.notes.map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          </>
        )}
      </form>
    </Dialog>
  );
}

function Labelled({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="grid content-start gap-1 text-sm font-semibold">
      {label}
      {children}
      {hint && <span className="text-xs font-normal text-muted">{hint}</span>}
    </label>
  );
}

function Way({ name, on, choose, label, hint }: { name: string; on: boolean; choose: () => void; label: string; hint: string }) {
  return (
    <label className="flex cursor-pointer items-start gap-2.5 text-sm">
      <input type="radio" name={name} checked={on} onChange={choose} className="mt-0.5 size-4 accent-(--color-accent)" />
      <span>
        {label}
        <span className="block text-xs text-muted">{hint}</span>
      </span>
    </label>
  );
}

function Asks({ title, about, asks, answers, onAnswer }: { title: string; about: string; asks: LineUpAsk[]; answers: Record<string, string>; onAnswer: (name: string, to: string) => void }) {
  return (
    <section>
      <h3 className="text-sm font-semibold">{title}</h3>
      <p className="mb-1.5 text-xs text-muted">{about}</p>
      {/* A long list scrolls by itself, so it is a stop of its own for the keyboard. */}
      <div role="region" aria-label={title} tabIndex={0} className="max-h-72 overflow-y-auto rounded-md border border-divider">
        <ul className="divide-y divide-divider">
          {asks.map((a) => (
            <li key={a.var} className="grid gap-1.5 px-3 py-2 text-sm">
              <span className="font-semibold">{a.var}</span>
              {(a.reworded || a.answers.length > 0) && (
                <dl className="grid grid-cols-[4.5rem_1fr] gap-x-2 gap-y-0.5">
                  <dt className="text-muted">{t('Here')}</dt>
                  <dd>
                    {a.reworded && a.here} <Codes list={a.answers.map((x) => ({ code: x.code, label: x.here }))} />
                  </dd>
                  <dt className="text-muted">{t('Added')}</dt>
                  <dd>
                    {a.reworded && a.there} <Codes list={a.answers.map((x) => ({ code: x.code, label: x.there }))} />
                  </dd>
                </dl>
              )}
              <select aria-label={t('What {name} is', { name: a.var })} value={answers[a.var] ?? (a.must ? '' : 'same')} onChange={(e) => onAnswer(a.var, e.target.value)} className={input}>
                {a.must && <option value="">{t('Choose')}</option>}
                {a.options.map((o) => (
                  <option key={o} value={o}>
                    {a.spelling ? tr(SPELLINGS[o]) : !a.must && o === 'same' ? t('The same question') : tr(ANSWERS[o])}
                  </option>
                ))}
              </select>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function Codes({ list }: { list: { code: string; label: string }[] }) {
  return <span>{list.map((x) => (x.code ? `${x.code} = ${x.label}` : `“${x.label}”`)).join(', ')}</span>;
}
