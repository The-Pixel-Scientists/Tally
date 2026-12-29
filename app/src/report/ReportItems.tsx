// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The pieces of the Report the person writes and arranges themselves:
// headings and notes among the results, a note under a result, buttons that
// move an item up or down, and running another file's Report on this one.

import { DropdownMenu } from 'radix-ui';
import { Suspense, lazy, useEffect, useId, useRef, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';

import { hintAfterClick } from '../app/hints.ts';
import { Button, buttonClassName } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { OutputItem, OwnItem } from '../engine/types.ts';
import { movedSection } from './sections.ts';
import { useFocusBack } from '../ui/focusBack.ts';
import { Icon } from '../ui/icons.tsx';
import { RichText } from './RichText.tsx';
import { endWriting, leaveWriting, MOST, setWords, takesKeyboard, useBrought, writingAt } from './writing.ts';
import type { Place } from './writing.ts';
import { useLetGo } from './useLetGo.ts';
import { plural, t } from '../i18n/index.ts';

// The note editor carries ProseMirror, so it loads the first time a note is written rather than with the app.
const RichEditor = lazy(() => import('./RichEditor.tsx').then((m) => ({ default: m.RichEditor })));

const quietButton = 'inline-flex min-h-control min-w-control items-center justify-center gap-1.5 rounded-md px-2 text-sm text-muted hover:bg-sunken hover:text-ink disabled:opacity-40 disabled:hover:bg-transparent';

/**
 * Words being typed: one line for a heading, several for a note. Enter saves
 * a heading; a note saves with Ctrl+Enter or the button. Escape leaves it as
 * it was.
 */
export function TextEditor(props: Parameters<typeof LineEditor>[0]) {
  const { file } = useStore();
  const brought = useBrought(file?.id, props.place);
  return <Editor key={brought} {...props} />;
}

function Editor(props: Parameters<typeof LineEditor>[0]) {
  if (props.lines === 'many')
    return (
      <Suspense fallback={<p className="text-sm text-muted">{t('Opening the editor…')}</p>}>
        <RichEditor label={props.label} initial={props.initial ?? ''} saveLabel={props.saveLabel ?? t('Save')} near={props.near} place={props.place} onSave={props.onSave} onCancel={props.onCancel} />
      </Suspense>
    );
  return <LineEditor {...props} />;
}

function LineEditor({
  label,
  initial = '',
  lines,
  saveLabel = t('Save'),
  place,
  onSave,
  onCancel,
}: {
  label: string;
  initial?: string;
  lines: 'one' | 'many';
  /** The result a note is about, offered first when quoting a figure. */
  near?: string;
  saveLabel?: string;
  /** Where in the Report the words go. */
  place: Place;
  /** Resolves true when the words were kept, and the editor closes. */
  onSave: (text: string) => Promise<boolean>;
  onCancel: () => void;
}) {
  const { file } = useStore();
  // The file it was opened in: the words are that file's, whichever is open when they are kept.
  const [of] = useState(file?.id ?? '');
  const [back] = useState(() => writingAt(of, place));
  const [here] = useState(() => !back || takesKeyboard(back));
  const [text, setText] = useState(back?.text ?? initial);
  const [busy, setBusy] = useState(false);
  const field = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
  const id = useId();

  useEffect(() => {
    // One the person left and came back to does not take the keyboard from where they are.
    if (!here) return;
    field.current?.focus();
    field.current?.select();
  }, [here]);
  const at = useRef(place);
  at.current = place;
  useEffect(() => () => leaveWriting(of, at.current), [of]);

  async function save() {
    if (busy) return;
    setBusy(true);
    const kept = await onSave(text);
    setBusy(false);
    if (kept) endWriting(of, place);
    else field.current?.focus();
  }

  const drop = useLetGo();
  function cancel() {
    drop(of, place, lines);
    onCancel();
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      cancel();
    } else if (e.key === 'Enter' && (lines === 'one' || e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void save();
    }
  }

  const common = {
    id,
    ref: field,
    value: text,
    onChange: (e: { target: { value: string } }) => {
      setText(e.target.value);
      setWords(of, place, e.target.value, back?.kept ?? initial);
    },
    onKeyDown,
    className: 'w-full rounded-md border border-edge bg-surface px-3 py-2 text-body text-ink outline-none focus-visible:border-accent focus-visible:ring-4 focus-visible:ring-accent-soft',
  };

  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {lines === 'one' ? <input {...common} type="text" maxLength={MOST.heading} /> : <textarea {...common} rows={4} maxLength={MOST.note} />}
      <div className="flex items-center gap-2">
        <Button variant="primary" onClick={() => void save()} aria-busy={busy || undefined}>
          {saveLabel}
        </Button>
        <Button variant="quiet" onClick={cancel}>
          {t('Cancel')}
        </Button>
        {lines === 'many' && <span className="text-xs text-muted">{t('Ctrl+Enter saves')}</span>}
      </div>
    </div>
  );
}

/** Move up and Move down, for an item of the Report. Alt+Up and Alt+Down do the same from the item. */
export function MoveButtons({ name, at, count, onMove }: { name: string; at: number; count: number; onMove: (to: number) => void }) {
  return (
    <>
      <button type="button" className={quietButton} disabled={at === 0} onClick={(e) => {
          onMove(at - 1);
          hintAfterClick('move', e);
        }} aria-keyshortcuts="Alt+ArrowUp">
        <Icon name="chevron" className="-rotate-90" />
        <span className="sr-only">{t('Move {name} up', { name })}</span>
      </button>
      <button type="button" className={quietButton} disabled={at === count - 1} onClick={(e) => {
          onMove(at + 1);
          hintAfterClick('move', e);
        }} aria-keyshortcuts="Alt+ArrowDown">
        <Icon name="chevron" className="rotate-90" />
        <span className="sr-only">{t('Move {name} down', { name })}</span>
      </button>
    </>
  );
}

/**
 * Keeps an item in the Report but out of every download, or puts it back
 * (#93): the Report is the working space, and what goes out is chosen here.
 */
export function LeaveOutButton({ id, name, leftOut }: { id: string; name: string; leftOut: boolean }) {
  const { editReportItem } = useStore();
  return (
    <button
      type="button"
      className={cx(quietButton, leftOut && 'bg-warning-soft text-ink')}
      aria-pressed={leftOut}
      // The visible words start the name, as WCAG 2.5.3 asks; pressed says it is left out.
      aria-label={t('Leave out of downloads: {name}', { name })}
      title={leftOut ? t('Left out of downloads: press to put it back') : t('Leave out of downloads')}
      onClick={() => void editReportItem(id, { left_out: !leftOut })}
    >
      {t('Leave out')}
    </button>
  );
}

/** Says, over an item left out, that downloads skip it. */
export function LeftOutNote() {
  return <p className="rounded-md border border-dashed border-edge px-3 py-1.5 text-sm text-muted">{t('Left out of downloads. It stays here, and Leave out puts it back.')}</p>;
}

/** Moves a heading's whole section past the one before or after it (#93). Alt+Shift+Up and Down do the same from the heading. */
export function SectionButtons({ id, name, items, onMove }: { id: string; name: string; items: readonly OutputItem[]; onMove: (to: 'up' | 'down') => void }) {
  return (
    <>
      {(['up', 'down'] as const).map((to) => (
        <button
          key={to}
          type="button"
          className={quietButton}
          disabled={!movedSection(items, id, to)}
          onClick={() => onMove(to)}
          aria-keyshortcuts={to === 'up' ? 'Alt+Shift+ArrowUp' : 'Alt+Shift+ArrowDown'}
          title={to === 'up' ? t('Move the section up') : t('Move the section down')}
        >
          <Icon name="chevron" className={to === 'up' ? '-rotate-90' : 'rotate-90'} />
          <Icon name="chevron" className={cx('-ml-2.5', to === 'up' ? '-rotate-90' : 'rotate-90')} />
          <span className="sr-only">
            {to === 'up' ? t('Move the section “{name}” up', { name }) : t('Move the section “{name}” down', { name })}
          </span>
        </button>
      ))}
    </>
  );
}

/** A heading or a note of the person's own, among the results. */
export function OwnItemView({ item, tools, onDelete }: { item: OwnItem; tools: ReactNode; onDelete: () => void }) {
  const { editReportItem, file } = useStore();
  const place = { on: 'item', id: item.id } as const;
  const [editing, setEditing] = useState(() => !!writingAt(file?.id, place));
  const brought = useBrought(file?.id, place);
  useEffect(() => {
    if (brought) setEditing(true);
  }, [brought]);
  const edit = useRef<HTMLButtonElement>(null);
  useFocusBack(editing, edit);
  const name = item.kind === 'heading' ? t('the heading “{text}”', { text: item.text }) : t('the note');

  return (
    <div className={cx('group/own flex flex-col gap-2', item.kind === 'heading' ? 'pt-4' : 'tally-reading rounded-lg border border-divider bg-surface px-7 py-5')}>
      {editing ? (
        <TextEditor
          label={item.kind === 'heading' ? t('Heading') : t('Note')}
          initial={item.text}
          place={place}
          lines={item.kind === 'heading' ? 'one' : 'many'}
          onSave={async (text) => {
            const kept = await editReportItem(item.id, { text });
            if (kept) setEditing(false);
            return kept;
          }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <div className="flex flex-wrap items-start justify-between gap-3">
          {item.kind === 'heading' ? (
            <h2 className="text-2xl font-semibold tracking-tight text-balance">{item.text}</h2>
          ) : (
            <RichText text={item.text} />
          )}
          <div className="flex gap-1">
            {tools}
            <button ref={edit} type="button" className={quietButton} onClick={() => setEditing(true)} aria-label={t('Edit {name}', { name })}>
              {t('Edit')}
            </button>
            <button type="button" onClick={onDelete} className={cx(quietButton, 'hover:bg-danger-soft hover:text-danger')}>
              <Icon name="trash" />
              <span className="sr-only">{t('Remove {name}', { name })}</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

/** The person's own note under a result: shown when there is one, with a button to add one when not. */
export function ResultNote({ id, title, note }: { id: string; title: string; note: string | undefined }) {
  const { editReportItem, file } = useStore();
  const place = { on: 'result', id } as const;
  const [editing, setEditing] = useState(() => !!writingAt(file?.id, place));
  const brought = useBrought(file?.id, place);
  useEffect(() => {
    if (brought) setEditing(true);
  }, [brought]);
  const [removing, setRemoving] = useState(false);
  // The button that stands where the editor was: Add a note, or Edit. The keyboard goes back to it.
  const button = useRef<HTMLButtonElement>(null);
  useFocusBack(editing || removing, button);

  if (editing)
    return (
      <TextEditor
        label={t('Note on {title}', { title })}
        initial={note ?? ''}
        place={place}
        lines="many"
        near={id}
        saveLabel={note ? t('Save') : t('Add the note')}
        onSave={async (text) => {
          const kept = await editReportItem(id, { note: text });
          if (kept) setEditing(false);
          return kept;
        }}
        onCancel={() => setEditing(false)}
      />
    );

  if (!note)
    return (
      <div>
        <button ref={button} type="button" className={quietButton} onClick={() => setEditing(true)} aria-label={t('Add a note on {title}', { title })}>
          <Icon name="plus" />
          {t('Add a note')}
        </button>
      </div>
    );

  return (
    <aside aria-label={t('Your note on {title}', { title })} className="flex flex-wrap items-start justify-between gap-3 border-l-4 border-accent bg-accent-soft/40 py-2 pr-2 pl-4">
      <RichText text={note} />
      <div className="flex gap-1">
        <button ref={button} type="button" className={quietButton} onClick={() => setEditing(true)} aria-label={t('Edit the note on {title}', { title })}>
          {t('Edit')}
        </button>
        <button type="button" className={cx(quietButton, 'hover:bg-danger-soft hover:text-danger')} onClick={() => {
            setRemoving(true);
            void editReportItem(id, { note: '' }).finally(() => setRemoving(false));
          }}>
          <Icon name="trash" />
          <span className="sr-only">{t('Remove the note on {title}', { title })}</span>
        </button>
      </div>
    </aside>
  );
}

/** Runs another file's Report on this file: the same analyses, headings and notes. */
/** Another file's analyses to run again on this one, as a menu's items; null where no other file is open. */
export function useReplay() {
  const { files, file, replayReport } = useStore();
  const [busy, setBusy] = useState(false);
  const others = files.filter((f) => f.id !== file?.id);
  const items = file && others.length > 0 && (
    <>
      <DropdownMenu.Label className="px-2.5 py-1.5 text-xs text-muted">{t("Run another file's analyses, headings and notes on {name}", { name: file.name })}</DropdownMenu.Label>
      {others.map((f) => (
        <DropdownMenu.Item
          key={f.id}
          disabled={busy}
          onSelect={() => {
            setBusy(true);
            void replayReport(f.id).finally(() => setBusy(false));
          }}
          className="flex cursor-default flex-col rounded-sm px-2.5 py-1.5 outline-none select-none data-highlighted:bg-sunken"
        >
          <span className="text-sm">{f.name}</span>
          <span className="text-xs text-muted">
            {plural(f.rows, '{n} case', '{n} cases')} · {plural(f.variables, '{n} variable', '{n} variables')}
          </span>
        </DropdownMenu.Item>
      ))}
    </>
  );
  return { busy, items: items || null };
}

/** The same on a button of its own, where the Report is still empty. */
export function ReplayMenu() {
  const { busy, items } = useReplay();
  if (!items) return null;
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClassName('secondary')} aria-busy={busy || undefined}>
        {busy ? t('Running…') : t('Repeat from')}
        <Icon name="chevron" className="rotate-90" />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content collisionPadding={8} align="end" sideOffset={4} className="z-70 max-h-(--radix-dropdown-menu-content-available-height) overflow-y-auto w-80 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)">
          {items}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
