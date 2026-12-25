// SPDX-License-Identifier: AGPL-3.0-or-later
//
// One file for each group: the finished Report made again on the cases of
// one country, region or wave at a time. The engine runs it on a group, the
// page draws that group's charts, and the file goes into a new folder (the
// desktop app) or a zip (a browser). The open file and its Report stay as
// they are.

import { useEffect, useId, useRef, useState } from 'react';

import { useStay } from '../app/stay.ts';
import { useStore } from '../app/store.tsx';
import type { ExportFormat } from '../engine/client.ts';
import { isResult } from '../engine/types.ts';
import type { Group } from '../engine/types.ts';
import { Button } from '../fairfold/Button.tsx';
import { Dialog } from '../fairfold/dialog/Dialog.tsx';
import { inDesktop } from '../shell/desktop.ts';
import { msg, plural, t, tr } from '../i18n/index.ts';
import { useRefused } from '../ui/Refused.tsx';
import { makeReport } from './makeReport.ts';
import { download, fileName, pickNewFolder } from './saveFile.ts';
import { fileSafe } from './slidePictures.ts';
import { exportLook, themesFor, useThemes } from './theme.ts';
import { makeZip, type ZipEntry } from './zip.ts';

type Kind = Extract<ExportFormat, 'docx' | 'pptx' | 'html' | 'xlsx'> | 'pdf';
const KINDS: { format: Kind; label: string; desktop?: boolean }[] = [
  { format: 'docx', label: msg('Word documents') },
  { format: 'pdf', label: msg('PDFs'), desktop: true },
  { format: 'pptx', label: msg('Slides') },
  { format: 'html', label: msg('Web pages') },
  { format: 'xlsx', label: msg('Excel workbooks') },
];

/** Staff surveys seldom give a team smaller than this a report of its own. */
const FEWEST = 10;
/** Below this a group's figures are uncertain, and its people easier to tell: the engine's SMALL_BASE. */
const FEW = 30;
const field = 'min-h-control w-full rounded-md border border-edge bg-surface px-2.5 text-sm font-normal';

/** What came of it, in the order it is told. */
interface Told {
  headline: string;
  lines: string[];
}

/** A file's name for each group: its label, told apart where two come to the same. */
export function groupFileNames(base: string, groups: readonly Group[], ext: string): string[] {
  const taken = new Set<string>();
  return groups.map((g) => {
    const label = fileSafe(g.label);
    for (let n = 1; ; n++) {
      const name = `${base}, ${label}${n > 1 ? ` (${n})` : ''}.${ext}`;
      if (taken.has(name.toLowerCase())) continue;
      taken.add(name.toLowerCase());
      return name;
    }
  });
}

export function GroupReports({ onClose }: { onClose: () => void }) {
  const { engine, file, output, keepWriting, mode } = useStore();
  useStay(onClose);
  const { chosen } = themesFor(file, useThemes());
  const [variable, setVariable] = useState('');
  const [found, setFound] = useState<{ title: string; groups: Group[] } | null>(null);
  const [problem, setProblem] = useState('');
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const [format, setFormat] = useState<Kind>('docx');
  const [doing, setDoing] = useState<{ n: number; of: number; label: string } | null>(null);
  const [told, setTold] = useState<Told | null>(null);
  const stop = useRef(false);
  const id = useId();
  useEffect(
    () => () => {
      stop.current = true;
    },
    [],
  );
  // The button pressed goes when the making starts, and again when it is done: the keyboard moves to the one that took its place.
  const busy = doing !== null;
  const done = told !== null;
  useEffect(() => {
    if (busy || done) document.getElementById(`${id}-next`)?.focus();
  }, [busy, done, id]);
  useEffect(() => {
    if (!engine || !file || !variable) return;
    let current = true;
    engine.groups(file.id, variable).then(
      (got) => {
        if (!current) return;
        setFound(got);
        setPicked(new Set(got.groups.map((g) => g.at)));
      },
      (error: unknown) => current && setProblem(error instanceof Error ? error.message : String(error)),
    );
    return () => {
      current = false;
    };
  }, [engine, file, variable]);
  const groups = found?.groups.filter((g) => picked.has(g.at)) ?? [];
  const { refuse, refused } = useRefused(groups.length ? null : !variable ? t('Choose a variable first.') : found ? t('Tick at least one group.') : problem || t('Still finding its groups.'));
  if (!engine || !file) return null;

  const variables = file.variables.filter((v) => v.type !== 'date' && v.measure !== 'scale');
  const called = (name: string) => (mode === 'basic' && file.variables.find((v) => v.name === name)?.label) || name;
  /** Results that already use the variable: inside one of its groups it has one answer. */
  const using = variable ? output.filter(isResult).filter((r) => !r.left_out && Object.values(r.spec.slots).some((names) => names.includes(variable))) : [];
  const words = output.some((item) => !item.left_out && (!isResult(item) || item.note));

  function choose(name: string) {
    setVariable(name);
    setFound(null);
    setProblem('');
  }

  async function make() {
    if (!engine || !file || !found || !groups.length || doing) return;
    stop.current = false;
    setProblem('');
    const base = fileSafe(file.name);
    const set = `${base} by ${fileSafe(found.title)}`;
    let folder: string | null | undefined;
    try {
      folder = await pickNewFolder(set);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : String(error));
      return;
    }
    if (folder === null) return;
    if (!folder && format === 'pdf') {
      setProblem(t('This version of Tally cannot make a folder of PDFs yet. Update it from Preferences.'));
      return;
    }
    if (!(await keepWriting())) return; // a note half written goes in as it stands (#392)
    const names = groupFileNames(base, groups, format);
    const look = { ...exportLook(chosen), basic: mode === 'basic' };
    const zip: ZipEntry[] = [];
    const missed = new Map<string, string[]>();
    const flat = new Map<string, { result: string; variable: string; groups: string[] }>();
    const notes = new Set<string>();
    let made = 0;
    let failed = '';
    for (const [i, group] of groups.entries()) {
      if (stop.current) break;
      setDoing({ n: i + 1, of: groups.length, label: group.label });
      try {
        const report = await engine.groupOutput(file.id, variable, group.at);
        for (const s of report.skipped) {
          const what = `${s.title}: ${s.reason}`;
          missed.set(what, [...(missed.get(what) ?? []), group.label]);
        }
        if (!report.made) continue;
        for (const { title, var: variable } of new Map(report.alike.map((a) => [`${a.title}\n${a.var}`, a])).values()) {
          const key = `${title}\n${variable}`;
          flat.set(key, { result: title, variable, groups: [...(flat.get(key)?.groups ?? []), group.label] });
        }
        const path = folder ? `${folder}${folder.includes('\\') ? '\\' : '/'}${names[i]!}` : undefined;
        const done = await makeReport(engine, file.id, report.results.filter(isResult), format, look, path, report.made);
        if (done.file instanceof Blob) zip.push({ name: names[i]!, data: new Uint8Array(await done.file.arrayBuffer()) });
        for (const note of done.notes) notes.add(note);
        made += 1;
      } catch (error) {
        failed = t('It stopped at {group}: {reason}', { group: group.label, reason: error instanceof Error ? error.message : String(error) });
        break;
      }
    }
    if (zip.length) download(new Blob([makeZip(zip) as BlobPart], { type: 'application/zip' }), `${set}.zip`);
    setDoing(null);
    const where = folder ? fileName(folder) : `${set}.zip`;
    setTold({
      headline: made ? plural(made, 'Made {n} file.', 'Made {n} files.') : t('No files were made.'),
      lines: [
        ...(made ? [folder ? t('In the folder “{where}”.', { where }) : t('In “{where}”.', { where })] : []),
        ...(failed ? [failed] : stop.current ? [t('You stopped it there.')] : []),
        ...[...missed].map(([what, where]) => t('Left out for {groups}. {what}', { groups: where.join(', '), what })),
        ...[...flat.values()].map((f) => t('{result} had nothing to compare for {groups}: everyone there has the same answer to {variable}, or none.', { result: f.result, groups: f.groups.join(', '), variable: f.variable })),
        ...notes,
      ],
    });
  }

  if (told) {
    return (
      <Dialog
        open
        onOpenChange={(open) => !open && onClose()}
        title={told.headline}
        actions={
          <Button id={`${id}-next`} variant="primary" onClick={onClose}>
            {t('Close')}
          </Button>
        }
      >
        {told.lines.length > 0 && (
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {told.lines.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
      </Dialog>
    );
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && !doing && onClose()}
      title={t('One file for each group')}
      description={t('Makes this report again on the cases of one group at a time. Your file and this Report stay as they are.')}
      wide
      actions={
        doing ? (
          <Button id={`${id}-next`} onClick={() => (stop.current = true)}>
            {t('Stop after this one')}
          </Button>
        ) : (
          <>
            {refused}
            <Button onClick={onClose}>{t('Cancel')}</Button>
            <Button variant="primary" aria-disabled={!groups.length || undefined} onClick={() => (groups.length ? void make() : refuse())}>
              {groups.length ? plural(groups.length, 'Make {n} file', 'Make {n} files') : t('Make the files')}
            </Button>
          </>
        )
      }
    >
      <p role="status" className={doing ? 'text-sm' : 'sr-only'}>
        {doing ? t('Making {n} of {of}: {label}', { n: doing.n, of: doing.of, label: doing.label }) : ''}
      </p>
      {doing ? (
        <progress className="w-full accent-(--color-accent)" value={doing.n - 1} max={doing.of} aria-label={t('Files made')} />
      ) : (
        <>
          <label className="grid gap-1 text-sm font-semibold">
            {t('A file for each group of')}
            <select value={variable} onChange={(e) => choose(e.target.value)} className={field} aria-describedby={problem ? `${id}-problem` : undefined}>
              <option value="">{t('Choose a variable')}</option>
              {variables.map((v) => (
                <option key={v.name} value={v.name}>
                  {mode === 'basic' ? called(v.name) : v.label ? `${v.name} (${v.label})` : v.name}
                </option>
              ))}
            </select>
          </label>
          {problem && (
            <p id={`${id}-problem`} role="alert" className="text-sm text-danger">
              {problem}
            </p>
          )}
          {found && using.length > 0 && (
            <div role="status" className="grid gap-1 rounded-md border border-edge p-3 text-sm">
              <p>{t('Everyone in a group has the same answer to {variable}, so in each file these results have nothing to compare on it:', { variable: found.title })}</p>
              <ul className="list-disc pl-5">
                {using.map((r) => (
                  <li key={r.id}>{t('{result}: {variables}', { result: r.title, variables: [...new Set(Object.values(r.spec.slots).flat())].map(called).join(', ') })}</li>
                ))}
              </ul>
              <p>{t('You can still make the files, or leave those results out of the Report first.')}</p>
            </div>
          )}
          {found && (
            <fieldset className="grid content-start gap-2">
              <legend className="mb-1 text-sm font-semibold">{t('Groups')}</legend>
              <div className="flex items-start gap-2">
                <Button onClick={() => setPicked(new Set(found.groups.map((g) => g.at)))}>{t('All')}</Button>
                <Button onClick={() => setPicked(new Set())}>{t('None')}</Button>
                {found.groups.some((g) => g.n < FEWEST) && found.groups.some((g) => g.n >= FEWEST) && (
                  <Button onClick={() => setPicked(new Set(found.groups.filter((g) => g.n >= FEWEST).map((g) => g.at)))}>{t('Those with {n} cases or more', { n: FEWEST })}</Button>
                )}
              </div>
              <div className="grid max-h-60 grid-cols-[repeat(auto-fill,minmax(14rem,1fr))] gap-x-4 gap-y-0.5 overflow-y-auto">
                {found.groups.map((g) => (
                  <label key={g.at} className="flex min-h-target cursor-pointer items-start gap-2 py-0.5 text-sm">
                    <input
                      type="checkbox"
                      checked={picked.has(g.at)}
                      onChange={(e) => {
                        const next = new Set(picked);
                        if (e.target.checked) next.add(g.at);
                        else next.delete(g.at);
                        setPicked(next);
                      }}
                      className="mt-0.5 size-4 shrink-0 accent-(--color-accent)"
                    />
                    <span>
                      {g.label} <span className="text-muted">{plural(g.n, '{n} case', '{n} cases')}</span>
                    </span>
                  </label>
                ))}
              </div>
              {groups.some((g) => g.n < FEW) && (
                <p className="text-sm text-muted">{t('Some groups have fewer than {few} cases. Their figures are uncertain, and a small group’s answers can point to a person.', { few: FEW })}</p>
              )}
            </fieldset>
          )}
          <label className="grid gap-1 text-sm font-semibold">
            {t('Make them as')}
            <select value={format} onChange={(e) => setFormat(e.target.value as Kind)} className={field}>
              {KINDS.filter((k) => !k.desktop || inDesktop()).map((k) => (
                <option key={k.format} value={k.format}>
                  {tr(k.label)}
                </option>
              ))}
            </select>
          </label>
          {words && (
            <p className="text-sm text-muted">
              {t('Your headings and notes go into every file as you wrote them, so check they are true of each group. Figures quoted in notes become the group’s own, and chart headlines you typed are left out.')}
            </p>
          )}
        </>
      )}
    </Dialog>
  );
}
