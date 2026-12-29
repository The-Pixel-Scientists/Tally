// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The cases, one row each, in a grid that draws only what is in view and asks
// the engine for rows a window at a time, so a file of a million cases scrolls
// as easily as one of a hundred. It is an ARIA grid: arrow keys move between
// cells, Home and End go along a row, Page Up and Page Down move a screenful.
// Enter, F2, a double-click or simply typing changes a value; Delete clears it.
// After the last case and the last variable there is an empty one: a value typed
// there adds it, and a block pasted from a spreadsheet goes in from the active
// cell on (#401). While typing, Tab goes across and Enter goes down. A heading
// is a name to type over, after a double-click, F2 or a right-click, and
// Shift+F2 from the cases (#414).

import { useVirtualizer } from '@tanstack/react-virtual';
import { ContextMenu } from 'radix-ui';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { Cell, DataFile } from '../engine/types.ts';
import { looksLikeTable } from '../shell/DropAndPaste.tsx';
import { Icon, MeasureIcon } from '../ui/icons.tsx';
import { cutApart } from '../ui/cutApart.ts';
import { FindBar } from './FindBar.tsx';
import { cellText } from './labels.ts';
import { headingOf } from './heading.ts';
import { VariableEditor } from './VariableEditor.tsx';
import { useLongList } from './longList.ts';
import { ariaSort, nextSort, SortMark } from '../ui/SortHeading.tsx';
import type { Sort } from '../ui/SortHeading.tsx';
import { IN_USE, orderOf } from './conditions.ts';
import { t } from '../i18n/index.ts';

const ROW = 30;
const PAGE = 200;
/** Variables in one window: the most the engine gives at once. A wider file is fetched a block of columns at a time. */
const BLOCK = 200;
const tile = (page: number, block: number) => `${page}:${block}`;
/** An empty row and column stand after the last ones, to type in; a file started empty shows a small sheet of them. */
const SHEET = { rows: 20, cols: 8 };
const NEW_COLUMN = 112;
const menuItem = 'flex cursor-default items-center justify-between gap-6 rounded-md px-2.5 py-1.5 text-sm outline-none data-[highlighted]:bg-sunken data-[disabled]:text-muted';
/** Whether a value could be refused by a column that does not hold words, so the answer is waited for before going on. */
const plain = (text: string) => /^\s*-?(\d+\.?\d*|\.\d+)?\s*$/.test(text);
/** The case numbers' column: room for the longest, at 12 pixels a figure is about 7.5 wide. */
const numberCol = (rows: number) => Math.max(64, Math.ceil(String(rows).length * 7.5) + 28);

/** seen: the longest thing in the column's first cases, in characters. */
function widthOf(file: DataFile, name: string, heading: string, seen = 0): number {
  const v = file.variables.find((x) => x.name === name);
  if (!v) return 120;
  const longest = Math.max(heading.length, ...Object.values(v.values).map((l) => l.length * 0.8), v.type === 'text' ? 14 : 8);
  // Room for the measure icon and the sort mark as well as the name (#277).
  return Math.min(264, Math.max(112, Math.round(longest * 8 + 76), seen * 8 + 26));
}

/** A case to be shown, counted from 0, and the variable in it. */
export interface Place {
  row: number;
  name?: string;
}

/** first: the cases in use come before those set aside. onFirst: told when another order takes its place. */
/** Changes that do much else besides, so that the first new variable is not what the person made. */
const MANY_THINGS = new Set(['syntax', 'same_work', 'merge', 'later']);

export function DataGrid({ file, labels, place = null, first = false, onFirst, onFilter }: { file: DataFile; labels: boolean; place?: Place | null; first?: boolean; onFirst?: (first: boolean) => void; /** Asked from a heading: use only some of the cases, going by this variable. */ onFilter?: (name: string) => void }) {
  const { engine, say, transform, pasteTable, finding, setFinding, justStarted, setJustStarted, mode } = useStore();
  const scroller = useRef<HTMLDivElement>(null);
  // Windows of the data, by page of rows and block of columns (tile).
  const [pages, setPages] = useState<Map<string, Cell[][]>>(new Map());
  // Each loaded row's case number in the file, so a sorted view shows and changes the right case.
  const [cases, setCases] = useState<Map<number, number[]>>(new Map());
  /** The rows of each page that the filter sets aside. */
  const [aside, setAside] = useState<Map<number, ReadonlySet<number>>>(new Map());
  // The order the cases are shown in (#154): a view only, which the engine works out.
  const [sort, setSort] = useState<Sort | null>(null);
  const asked = useRef(new Set<string>());
  /** The longest thing in each column's first cases, once they are here, so that a date is not cut off before its time. A column only ever grows for it. */
  const [longest, setLongest] = useState<Map<string, number>>(new Map());
  const [active, setActive] = useState<[number, number]>([0, 0]);
  const [editing, setEditing] = useState<{ text: string; /** Come to by Tab: what is typed takes its place. */ whole?: boolean } | null>(null);
  /** Whether what was chosen from a heading's menu takes the keyboard itself. */
  const chosen = useRef(false);
  const beforeClick = useRef<Sort | null>(null);
  const typing = useRef(editing !== null);
  typing.current = editing !== null;
  // Typed and on their way to the engine, by row and column: shown at once, so that typing never waits.
  const [typed, setTyped] = useState<Map<string, string>>(new Map());
  const sending = useRef<{ last: Promise<unknown>; left: number }>({ last: Promise.resolve(), left: 0 });
  /** The column a run of Tabs began in, where Enter goes back to, as in a spreadsheet. */
  const tabbedFrom = useRef<number | null>(null);
  const [saving, setSaving] = useState(false);
  /** The column whose name is being typed, and the variable being described from its heading. */
  const [naming, setNaming] = useState<number | null>(null);
  const [describing, setDescribing] = useState<string | null>(null);
  const now = useRef(file.id);
  now.current = file.id;
  const cols = file.variables.map((v) => v.name);
  const heads = useMemo(() => file.variables.map((v) => headingOf(v, mode)), [file.variables, mode]);
  const blank = file.source.kind === 'blank';
  const shownRows = file.rows + (sort ? 0 : blank ? Math.max(1, SHEET.rows - file.rows) : 1);
  const shownCols = cols.length + (sort ? 0 : blank ? Math.max(1, SHEET.cols - cols.length) : 1);
  const isNew = (r: number, c: number) => r >= file.rows || c >= cols.length;
  const widths = [...cols.map((c, i) => widthOf(file, c, heads[i]!, longest.get(c))), ...Array.from({ length: shownCols - cols.length }, () => NEW_COLUMN)];
  const numbers = numberCol(shownRows);
  const total = numbers + widths.reduce((a, b) => a + b, 0);
  const { rows, height, show, toTop } = useLongList(scroller, shownRows, ROW, ROW + 1);

  // A new file starts at the top; a change to this one (a new copy of it) keeps the place and fetches the rows again.
  useEffect(() => {
    setActive([0, 0]);
    setEditing(null);
    setNaming(null);
    setTyped(new Map());
    setPages(new Map());
    setCases(new Map());
    setAside(new Map());
    setLongest(new Map());
    toTop();
    scroller.current?.scrollTo({ left: 0 });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only for another file
  }, [file.id]);
  // A file just started empty is there to be typed in: what asked for it has gone from the page, and the keyboard with it.
  useEffect(() => {
    if (justStarted !== file.id) return;
    setJustStarted(null);
    scroller.current?.focus({ preventScroll: true });
  }, [justStarted, setJustStarted, file.id]);
  const sortBy = orderOf(sort, file);
  useEffect(() => setSort((s) => (first ? { key: IN_USE, dir: 'asc' } : s?.key === IN_USE ? null : s)), [first]);
  const byUse = sort?.key === IN_USE;
  const wasByUse = useRef(byUse);
  useEffect(() => {
    if (wasByUse.current && !byUse) onFirst?.(false);
    wasByUse.current = byUse;
  }, [byUse, onFirst]);
  // A sort by a variable the file no longer has is dropped.
  useEffect(() => {
    if (sort && sortBy < 0) setSort(null);
  }, [sort, sortBy]);
  // The rows of a changed file are asked for again, and those there are stay in view until they come. In another
  // order, or with other variables, they would be shown in the wrong places.
  // Fewer cases than there were: a place past the last one goes back to where the next is typed.
  const rowsBefore = useRef({ of: file.id, rows: file.rows });
  useEffect(() => {
    const was = rowsBefore.current;
    rowsBefore.current = { of: file.id, rows: file.rows };
    if (was.of === file.id && file.rows < was.rows) setActive(([r, c]) => [Math.min(r, file.rows), c]);
  }, [file.id, file.rows]);
  const names = cols.join('\n');
  const before = useRef(names);
  useEffect(() => {
    asked.current = new Set();
    if (!names.startsWith(before.current)) setPages(new Map());
    before.current = names;
  }, [file, names]);
  // A change made elsewhere put new variables after the last, most likely out of sight: go to the first of them, on the row the person is at.
  const last = useRef({ of: file.id, cols });
  const made = useRef<number | null>(null);
  if (last.current.of !== file.id || last.current.cols.join('\n') !== names) {
    const was = last.current;
    const first = cols.findIndex((c) => !was.cols.includes(c));
    if (was.of === file.id && cols.length > was.cols.length && was.cols.every((c, i) => c === cols[i]) && !MANY_THINGS.has(file.steps?.at(-1)?.op ?? '')) made.current = first;
    last.current = { of: file.id, cols };
  }
  useEffect(() => {
    setPages(new Map());
    setCases(new Map());
    setAside(new Map());
    asked.current = new Set();
  }, [sort]);

  const columns = useVirtualizer({ horizontal: true, count: shownCols, getScrollElement: () => scroller.current, estimateSize: (i) => widths[i] ?? 120, overscan: 4, scrollPaddingEnd: numbers }); // the case numbers take that much of the width in view
  // A variable just made or named takes the room its name needs, and not that of the empty column it was.
  const wide = widths.join();
  useLayoutEffect(() => columns.measure(), [columns, wide]);
  useEffect(() => {
    const at = made.current;
    made.current = null;
    // Typed or pasted in the table itself, they are where the person is already.
    if (at === null || scroller.current?.contains(document.activeElement)) return;
    setActive(([r]) => [r, at]);
    columns.scrollToIndex(at, { align: 'auto' });
  }, [columns, names]);

  const need = useCallback(
    (page: number, block: number) => {
      const key = tile(page, block);
      if (!engine || asked.current.has(key) || page * PAGE >= file.rows || block * BLOCK >= cols.length) return;
      asked.current.add(key);
      const now = asked.current;
      const order = sort && sortBy >= 0 ? { by: sortBy, desc: sort.dir === 'desc' } : undefined;
      engine.rows(file.id, { offset: page * PAGE, limit: PAGE, first: block * BLOCK, count: Math.min(BLOCK, cols.length - block * BLOCK), sort: order }).then(
        (w) => {
          if (order && !w.sort) {
            // An engine from before sorting: say so rather than show the file's order as sorted.
            setSort(null);
            say(t('This version of the engine cannot sort the cases yet.'));
            return;
          }
          if (asked.current !== now) return; // the file has changed again since
          setPages((m) => new Map(m).set(key, w.rows));
          if (page === 0) {
            const here = file.variables.slice(block * BLOCK, (block + 1) * BLOCK);
            setLongest((m) => new Map([...m, ...here.map((v, i): [string, number] => [v.name, w.rows.reduce((most, row) => Math.max(most, v.values[String(row[i])] === undefined ? cellText(row[i] ?? null, v, false).length : 0), m.get(v.name) ?? 0)])]));
          }
          if (sending.current.left === 0) setTyped((m) => (m.size ? new Map() : m));
          if (w.case) setCases((m) => new Map(m).set(page, w.case!));
          setAside((m) => (w.aside?.length || m.get(page)?.size ? new Map(m).set(page, new Set(w.aside)) : m));
        },
        (error: unknown) => {
          asked.current.delete(key);
          say(error instanceof Error ? error.message : t('The rows did not load.'), 'danger');
        },
      );
    },
    // A new copy of the file means it changed: the rows in view are asked for again.
    [engine, file, cols.length, say, sort, sortBy],
  );

  const firstPage = Math.floor((rows[0]?.index ?? 0) / PAGE);
  const lastPage = Math.floor((rows.at(-1)?.index ?? 0) / PAGE);
  const virtualCols = columns.getVirtualItems();
  const firstBlock = Math.floor((virtualCols[0]?.index ?? 0) / BLOCK);
  const lastBlock = Math.floor((virtualCols.at(-1)?.index ?? 0) / BLOCK);
  useEffect(() => {
    for (let p = firstPage; p <= lastPage; p++) for (let b = firstBlock; b <= lastBlock; b++) need(p, b);
  }, [firstPage, lastPage, firstBlock, lastBlock, need]);

  const cell = (r: number, c: number): Cell | undefined => pages.get(tile(Math.floor(r / PAGE), Math.floor(c / BLOCK)))?.[r % PAGE]?.[c % BLOCK];
  const loadedAt = (r: number, c: number) => pages.has(tile(Math.floor(r / PAGE), Math.floor(c / BLOCK)));
  /** The case number shown in row r, from 1: the row's own place unless the view is sorted. */
  const caseOf = (r: number): number => cases.get(Math.floor(r / PAGE))?.[r % PAGE] ?? r + 1;

  const goTo = (target: [number, number]) => {
    const to: [number, number] = [Math.min(shownRows - 1, Math.max(0, target[0])), Math.min(shownCols - 1, Math.max(0, target[1]))];
    setActive(to);
    show(to[0]);
    columns.scrollToIndex(to[1], { align: 'auto' });
    return to;
  };

  // Sent here to a case from the data check: in the file's own order, where that case is its place.
  const going = useRef(goTo);
  going.current = goTo;
  useEffect(() => {
    if (!place) return;
    setSort(null);
    setEditing(null);
    const at = place.name ? cols.indexOf(place.name) : 0;
    // The sheet was hidden until now, so it is a frame before it knows how much of it can be seen.
    const frame = requestAnimationFrame(() => {
      show(Math.min(file.rows - 1, place.row + 6)); // with some of what follows it, clear of any message at the foot
      going.current([place.row, Math.max(0, at)]);
      scroller.current?.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(frame);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when sent
  }, [place]);

  const raw = (r: number, c: number) => {
    const sent = typed.get(`${r}:${c}`);
    if (sent !== undefined) return sent;
    // After an Undo that took cases away, the rows there were are still to hand until the new ones come.
    const value = isNew(r, c) ? null : cell(r, c);
    return value == null ? '' : String(value);
  };

  /** What was last typed that would not do, and where. Leaving the cell with it as it was says nothing twice. */
  const refused = useRef('');

  /** Keeps what was typed and goes on: with across, to typing in the next cell. */
  async function save(text: string, then: [number, number] | null, across = false) {
    const [r, c] = active;
    const [was, name] = [raw(r, c), cols[c]];
    setEditing(null);
    scroller.current?.focus({ preventScroll: true });
    const goOn = () => {
      if (!then) return;
      const [toR, toC] = goTo(then);
      if (across && (toR !== r || toC !== c) && (isNew(toR, toC) || loadedAt(toR, toC))) setEditing({ text: raw(toR, toC), whole: true });
    };
    if (text.trim() === was.trim()) return goOn();
    // What is typed belongs to this file, whichever is open by the time its turn comes: this transform is the file's own.
    // A cell with nothing in it may be of a case or a variable still to be made. In a sorted view there are none, and a row is not its case.
    const body = was === '' && !sort ? { op: 'cells', at: { row: r, column: c }, value: text } : { op: 'cells', cells: [{ row: caseOf(r) - 1, var: name, value: text }] };
    const v = file.variables[c];
    const open = !v || (v.type === 'number' && v.stats?.valid === 0); // takes the kind of what is typed first
    if (!open && v.type !== 'text' && !plain(text)) {
      setSaving(true);
      await sending.current.last;
      const ok = await transform(body, { quiet: was === '' });
      setSaving(false);
      if (now.current !== file.id) return; // another file has been opened since
      if (ok) return goOn();
      refused.current = `${r}:${c}:${text}`;
      setEditing({ text });
      if (v.type === 'number' && !Object.keys(v.values).length && !/^\s*=/.test(text))
        say(t('{name} can hold words as well, but then it cannot be averaged.', { name: heads[c] ?? v.name }), 'neutral', {
          action: {
            label: t('Let it hold words'),
            run: () => {
              setEditing(null);
              scroller.current?.focus({ preventScroll: true });
              void transform({ ...body, words: true }).then((kept) => kept && goOn());
            },
          },
        });
      return;
    }
    const key = `${r}:${c}`;
    setTyped((m) => new Map(m).set(key, text));
    sending.current.left += 1;
    sending.current.last = sending.current.last
      .then(() => transform(body, { quiet: was === '' }))
      .then((ok) => {
        sending.current.left -= 1;
        if (ok) return;
        setTyped((m) => new Map([...m].filter(([k]) => k !== key))); // the message says why, and the cell goes back to what it was
      });
    goOn();
  }

  /** Names the column whose heading was typed over, one still to be made included, and goes on: to the next heading, or to the cases. */
  function saveName(c: number, text: string, then: number | 'cases' | 'elsewhere') {
    const words = text.trim();
    const was = typed.get(`h:${c}`) ?? heads[c] ?? '';
    if (words !== '' && words !== was && [cols, heads].some((all) => all.some((n, i) => i !== c && n.toLowerCase() === words.toLowerCase()))) {
      say(t('There is already a variable called {name}.', { name: words }), 'danger');
      return false;
    }
    const next = typeof then === 'number' && then >= 0 && then < shownCols ? then : null;
    setNaming(next);
    if (next !== null) columns.scrollToIndex(next, { align: 'auto' });
    if (then !== 'elsewhere') {
      if (next === null) scroller.current?.focus({ preventScroll: true });
      setActive([active[0], next ?? c]);
    }
    if (words === '' || words === was) return true;
    const key = `h:${c}`;
    setTyped((m) => new Map(m).set(key, words));
    sending.current.left += 1;
    sending.current.last = sending.current.last
      .then(() => transform({ op: 'cells', heading: { column: c, name: words } }))
      .then(() => {
        sending.current.left -= 1;
        setTyped((m) => new Map([...m].filter(([k]) => k !== key))); // by now the file has the name, or a message says why not
      });
    return true;
  }

  /** A block copied from a spreadsheet goes in from the active cell on. */
  async function paste(text: string) {
    if (byUse) return void say(t('Put the cases back in file order first: take the tick off Those in use first.'));
    if (sort) return void say(t('Put the cases back in file order first: press the sorted heading until its arrow goes.'));
    setSaving(true);
    await sending.current.last;
    const ok = await transform({ op: 'cells', at: { row: active[0], column: active[1] }, text });
    setSaving(false);
    // A table of its own, pasted while the grid had the keyboard: its headings are not values of these variables.
    if (!ok && looksLikeTable(text)) say(t('What you copied looks like a table of its own.'), 'neutral', { action: { label: t('Open it as a new file'), run: () => void pasteTable(text) } });
  }

  function editKeys(event: KeyboardEvent<HTMLInputElement>) {
    const [r, c] = active;
    event.stopPropagation();
    const text = event.currentTarget.value;
    if (event.key === 'Escape') {
      event.preventDefault();
      setEditing(null);
      scroller.current?.focus({ preventScroll: true });
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const start = event.shiftKey ? c : (tabbedFrom.current ?? c);
      tabbedFrom.current = null;
      void save(text, [event.shiftKey ? r - 1 : r + 1, start]);
    } else if (event.key === 'Tab') {
      event.preventDefault();
      const start = (tabbedFrom.current ??= c);
      // Past the last variable with nothing to add there, on to the next case.
      const next: [number, number] = event.shiftKey ? [r, c - 1] : c >= cols.length && text.trim() === '' ? [r + 1, start] : [r, c + 1];
      void save(text, next, true);
    }
  }

  function move(event: KeyboardEvent<HTMLDivElement>) {
    const [r, c] = active;
    if (editing || saving || naming !== null) return;
    if (event.key === 'F2' && event.shiftKey) {
      event.preventDefault();
      setNaming(c);
      return;
    }
    if (event.key === 'Enter' || event.key === 'F2') {
      event.preventDefault();
      if (isNew(r, c) || loadedAt(r, c)) setEditing({ text: raw(r, c) });
      return;
    }
    if (!['Shift', 'Control', 'Alt', 'Meta'].includes(event.key)) tabbedFrom.current = null;
    if ((event.key === 'Delete' || event.key === 'Backspace') && raw(r, c) !== '') {
      event.preventDefault();
      void transform({ op: 'cells', cells: [{ row: caseOf(r) - 1, var: cols[c], value: '' }] });
      return;
    }
    if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      // What is typed takes the place of what is there, come or not; in a sorted view the row says which case it is, so that must have come.
      if (sort && !loadedAt(r, c)) return;
      setEditing({ text: event.key });
      return;
    }
    // Sorting from the keyboard (#154): Alt+↑ sorts the active column ascending, Alt+↓ descending, pressed again for file order.
    if (event.altKey && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
      event.preventDefault();
      const dir = event.key === 'ArrowUp' ? 'asc' : 'desc';
      const key = cols[c];
      if (!key) return;
      setSort(sort?.key === key && sort.dir === dir ? null : { key, dir });
      return;
    }
    const screen = Math.max(1, Math.floor((scroller.current?.clientHeight ?? 300) / ROW) - 2);
    const next: Record<string, [number, number]> = {
      ArrowDown: [r + 1, c],
      ArrowUp: [r - 1, c],
      ArrowRight: [r, c + 1],
      ArrowLeft: [r, c - 1],
      Home: event.ctrlKey || event.metaKey ? [0, 0] : [r, 0],
      End: event.ctrlKey || event.metaKey ? [file.rows - 1, cols.length - 1] : [r, cols.length - 1],
      PageDown: [r + screen, c],
      PageUp: [r - screen, c],
    };
    const to = next[event.key];
    if (!to) return;
    event.preventDefault();
    goTo(to);
  }

  const described = file.variables.find((v) => v.name === describing);
  const activeId = `cell-${active[0]}-${active[1]}`;

  return (
    <>
      {finding && (
        <FindBar
          key={file.id}
          file={file}
          active={active}
          sort={sort}
          onFound={(place) => {
            // An answer that comes while a cell is being typed in leaves it alone: nothing typed is lost to a search.
            if (typing.current) return;
            tabbedFrom.current = null;
            goTo(place);
          }}
          onClose={() => {
            setFinding(false);
            scroller.current?.focus({ preventScroll: true });
          }}
        />
      )}
      <div
        ref={scroller}
        role="grid"
        aria-label={t('Cases in {file}', { file: file.name })}
        aria-rowcount={shownRows + 1}
        aria-colcount={shownCols + 1}
        aria-activedescendant={editing ? undefined : activeId}
        aria-describedby="grid-how"
        aria-busy={saving || undefined}
        tabIndex={0}
        onKeyDown={move}
        onPaste={(e) => {
          const text = e.clipboardData.getData('text/plain');
          // One value pasted while typing is typed; a block of cells is not.
          if (saving || !text.trim() || (editing && !/[\t\n]/.test(text.replace(/\r?\n$/, '')))) return;
          e.preventDefault();
          setEditing(null);
          scroller.current?.focus({ preventScroll: true });
          void paste(text);
        }}
        // One ring, on the cell and not round the whole sheet: so the cell has to be in view when the keyboard comes here.
        onFocus={(e) => {
          if (e.target === e.currentTarget && e.relatedTarget && e.target.matches(':focus-visible')) goTo(active);
        }}
        className="tally-reading group/grid relative min-h-0 flex-1 overflow-auto bg-surface focus-visible:outline-none"
      >
        <p id="grid-how" className="sr-only">
          {t('Press Enter or start typing to change a value, Delete to clear it. After the last case and the last variable is an empty one: type there to add it. While you type, Tab goes across, Enter goes down and Escape stops. Shift with F2 names the column’s variable. Alt with the up or down arrow sorts the cases by the column, and again goes back to file order.')}
        </p>
        <div style={{ height: height + ROW + 1, width: total }} className="relative">
          {/* Column headings stay in view at the top. */}
          <div role="row" aria-rowindex={1} className="sticky top-0 z-20 flex border-b border-divider bg-surface/95 backdrop-blur-sm" style={{ height: ROW + 1, width: total }}>
            <div role="columnheader" aria-colindex={1} className="sticky left-0 z-10 flex items-center justify-end border-r border-divider bg-surface px-3 text-xs text-muted" style={{ width: numbers }}>
              <span className="sr-only">{t('Case')}</span>#
            </div>
            <div className="relative" style={{ width: columns.getTotalSize() }}>
              {columns.getVirtualItems().map((col) => {
                const v = file.variables[col.index];
                const pending = typed.get(`h:${col.index}`);
                if (naming === col.index)
                  return (
                    <div key={col.key} role="columnheader" aria-colindex={col.index + 2} className="absolute top-0 h-full border-r border-divider" style={{ left: col.start, width: col.size }}>
                      <HeadingEditor
                        label={v ? t('New name for {name}', { name: heads[col.index]! }) : t('Name of the new variable')}
                        text={pending ?? heads[col.index] ?? ''}
                        onSave={(text, then) => saveName(col.index, text, typeof then === 'number' ? col.index + then : then)}
                        onStop={(back) => {
                          setNaming(null);
                          if (back) scroller.current?.focus({ preventScroll: true });
                        }}
                      />
                    </div>
                  );
                if (!v)
                  return (
                    <div
                      key={col.key}
                      role="columnheader"
                      aria-colindex={col.index + 2}
                      title={t('Double-click to name a new variable, or type below')}
                      onDoubleClick={() => setNaming(col.index)}
                      className={cx('absolute top-0 flex h-full items-center border-r border-divider px-3 text-muted', active[1] === col.index && 'bg-accent-soft')}
                      style={{ left: col.start, width: col.size }}
                    >
                      {pending ? <span className="truncate text-sm font-semibold text-ink">{pending}</span> : col.index === cols.length && <Icon name="plus" className="size-3.5" />}
                      {!pending && <span className="sr-only">{t('New variable')}</span>}
                    </div>
                  );
                return (
                  <div
                    key={col.key}
                    role="columnheader"
                    aria-colindex={col.index + 2}
                    aria-sort={ariaSort(sort, v.name)}
                    title={t('{name}. Double-click to rename.', { name: v.label && v.label !== v.name ? `${v.label} (${v.name})` : v.name })}
                    className={cx('absolute top-0 flex h-full items-center border-r border-divider text-sm font-semibold', active[1] === col.index && 'bg-accent-soft')}
                    style={{ left: col.start, width: col.size }}
                  >
                    <ContextMenu.Root onOpenChange={(open) => open && (chosen.current = false)}>
                    <ContextMenu.Trigger asChild>
                    <button
                      type="button"
                      tabIndex={-1}
                      onClick={(e) => {
                        // The first click of a double-click has sorted the column already: the order goes back.
                        if (e.detail > 1) return;
                        beforeClick.current = sort;
                        setSort(nextSort(sort, v.name));
                      }}
                      onDoubleClick={() => {
                        setSort(beforeClick.current);
                        setNaming(col.index);
                      }}
                      onKeyDown={(e) => {
                        if (e.key !== 'F2') return;
                        e.preventDefault();
                        e.stopPropagation();
                        setNaming(col.index);
                      }}
                      aria-label={`${heads[col.index]}: ${sort?.key === v.name ? (sort.dir === 'asc' ? t('sorted ascending. Sort descending') : t('sorted descending. Back to file order')) : t('sort ascending')}`}
                      className="group/sort flex h-full min-w-0 flex-1 items-center gap-1.5 px-3 text-left hover:bg-sunken"
                    >
                      <MeasureIcon measure={v.measure} type={v.type} />
                      <span className="truncate">{pending ?? cutApart(heads[col.index]!, heads, Math.floor((col.size - 76) / 8))}</span>
                      <SortMark dir={sort?.key === v.name ? sort.dir : null} />
                    </button>
                    </ContextMenu.Trigger>
                    <ContextMenu.Portal>
                      <ContextMenu.Content
                        collisionPadding={8}
                        // The menu is drawn elsewhere on the page but is still inside the grid to React, which would take its keys for typing in a cell.
                        onKeyDown={(e) => e.stopPropagation()}
                        onCloseAutoFocus={(e) => {
                          e.preventDefault();
                          if (!chosen.current) scroller.current?.focus({ preventScroll: true });
                        }}
                        className="z-70 min-w-48 rounded-lg border border-divider bg-surface p-1 shadow-(--shadow-overlay)"
                      >
                        <ContextMenu.Item className={menuItem} onSelect={() => {
                            chosen.current = true;
                            setNaming(col.index);
                          }}>
                          {t('Rename')}
                          <span className="text-xs text-muted">F2</span>
                        </ContextMenu.Item>
                        <ContextMenu.Item className={menuItem} onSelect={() => {
                            chosen.current = true;
                            setDescribing(v.name);
                          }}>
                          {t('Labels, measure and missing codes…')}
                        </ContextMenu.Item>
                        <ContextMenu.Separator className="my-1 h-px bg-divider" />
                        <ContextMenu.Item className={menuItem} onSelect={() => setSort({ key: v.name, dir: 'asc' })}>
                          {t('Sort ascending')}
                        </ContextMenu.Item>
                        <ContextMenu.Item className={menuItem} onSelect={() => setSort({ key: v.name, dir: 'desc' })}>
                          {t('Sort descending')}
                        </ContextMenu.Item>
                        {onFilter && (
                          <ContextMenu.Item className={menuItem} onSelect={() => {
                              chosen.current = true;
                              onFilter(v.name);
                            }}>
                            {t('Filter by this…')}
                          </ContextMenu.Item>
                        )}
                        {sort && (
                          <ContextMenu.Item className={menuItem} onSelect={() => setSort(null)}>
                            {t('Back to file order')}
                          </ContextMenu.Item>
                        )}
                      </ContextMenu.Content>
                    </ContextMenu.Portal>
                    </ContextMenu.Root>
                  </div>
                );
              })}
            </div>
          </div>

          {rows.map((row) => {
            const left = row.index < file.rows && file.filter !== null && aside.get(Math.floor(row.index / PAGE))?.has(row.index % PAGE) === true;
            const loaded = cases.has(Math.floor(row.index / PAGE)) || loadedAt(row.index, virtualCols[0]?.index ?? 0);
            return (
              <div
                key={row.index}
                role="row"
                aria-rowindex={row.index + 2}
                className={cx('absolute left-0 flex border-b border-divider/70', row.index % 2 === 1 && 'bg-canvas/50', left && 'text-muted')}
                style={{ top: row.top + ROW + 1, height: ROW, width: total }}
              >
                <div
                  role="rowheader"
                  aria-colindex={1}
                  className={cx('sticky left-0 z-10 flex items-center justify-end border-r border-divider bg-surface px-3 text-xs text-muted', active[0] === row.index && 'bg-accent-soft font-semibold text-ink')}
                  style={{ width: numbers }}
                >
                  {row.index >= file.rows ? (
                    <>
                      {row.index === file.rows && <Icon name="plus" className="size-3.5" />}
                      <span className="sr-only">{t('New case')}</span>
                  </>
                ) : loaded ? (
                  <>
                    <span className={left ? 'line-through' : undefined}>{caseOf(row.index)}</span>
                    {left && <span className="sr-only">{t('set aside by the filter')}</span>}
                  </>
                ) : sort ? (
                  ''
                ) : (
                  row.index + 1
                )}
              </div>
              <div className="relative" style={{ width: columns.getTotalSize() }}>
                {virtualCols.map((col) => {
                  const v = file.variables[col.index];
                  const sent = typed.get(`${row.index}:${col.index}`);
                  const value = sent === undefined ? cell(row.index, col.index) : sent.trim() === '' ? null : sent;
                  const isActive = active[0] === row.index && active[1] === col.index;
                  const numeric = v?.type === 'number' && !(labels && value != null && v.values[String(value)]);
                  return (
                    <div
                      key={col.key}
                      id={`cell-${row.index}-${col.index}`}
                      role="gridcell"
                      aria-colindex={col.index + 2}
                      aria-selected={isActive}
                      onMouseDown={() => {
                        if (!isActive && editing) return;
                        tabbedFrom.current = null;
                        setActive([row.index, col.index]);
                      }}
                      onDoubleClick={() => {
                        if ((isNew(row.index, col.index) || loadedAt(row.index, col.index)) && !saving) setEditing({ text: raw(row.index, col.index) });
                      }}
                      className={cx(
                        'absolute top-0 flex h-full items-center border-r border-divider/70 px-3 text-sm',
                        numeric ? 'justify-end' : 'justify-start',
                        isActive && 'z-[1] bg-surface outline-2 -outline-offset-2 outline-edge group-focus-within/grid:outline-focus',
                      )}
                      style={{ left: col.start, width: col.size }}
                    >
                      {isActive && editing ? (
                        <CellEditor
                          label={t('{variable}, case {n}', { variable: v?.name ?? t('New variable'), n: row.index + 1 })}
                          text={editing.text}
                          whole={editing.whole}
                          numeric={v?.type === 'number'}
                          onKeyDown={editKeys}
                          onBlur={(text) => refused.current !== `${row.index}:${col.index}:${text}` && void save(text, null)}
                        />
                      ) : isNew(row.index, col.index) && sent === undefined ? null : loaded || sent !== undefined ? (
                        value === null ? (
                          <span className="text-muted/70" aria-label={t('Missing')}>·</span>
                        ) : (
                          <span className="truncate">{v ? cellText(value ?? null, v, labels) : String(value ?? '')}</span>
                        )
                      ) : (
                        <span aria-hidden="true" className="h-2 w-3/5 rounded-full bg-sunken" />
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
      {described && <VariableEditor key={described.name} variable={described} onClose={() => setDescribing(null)} />}
    </>
  );
}

function HeadingEditor({ label, text, onSave, onStop }: { label: string; text: string; /** Then the next heading, the one before or the cases. False when the name will not do. */ onSave: (text: string, then: 1 | -1 | 'cases' | 'elsewhere') => boolean; /** Leaves the name as it was; the keyboard goes back to the cases, or is somewhere else already. */ onStop: (back: boolean) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const done = useRef(false);
  useEffect(() => {
    input.current?.focus();
    input.current?.select();
  }, []);
  return (
    <input
      ref={input}
      aria-label={label}
      defaultValue={text}
      spellCheck={false}
      onKeyDown={(e) => {
        e.stopPropagation();
        if (e.key === 'Escape') {
          e.preventDefault();
          done.current = true;
          onStop(true);
        } else if (e.key === 'Enter' || e.key === 'Tab') {
          e.preventDefault();
          // Set first: saving moves the keyboard, and leaving the box would save the name a second time.
          done.current = true;
          done.current = onSave(e.currentTarget.value, e.key === 'Enter' ? 'cases' : e.shiftKey ? -1 : 1);
        }
      }}
      onPaste={(e) => e.stopPropagation()}
      onBlur={(e) => {
        if (done.current) return;
        if (!onSave(e.currentTarget.value, 'elsewhere')) onStop(false);
      }}
      className="absolute inset-0 w-full bg-surface px-3 text-sm font-semibold outline-2 -outline-offset-2 outline-accent"
    />
  );
}

function CellEditor({ label, text, whole, numeric, onKeyDown, onBlur }: { label: string; text: string; whole?: boolean | undefined; numeric: boolean; onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => void; onBlur: (text: string) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const done = useRef(false);
  useEffect(() => {
    const el = input.current;
    if (!el) return;
    el.focus();
    // Typing a character replaces the value; Enter or F2 keeps it, with the caret at the end.
    el.setSelectionRange(whole ? 0 : el.value.length, el.value.length);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, as it opens
  }, []);
  return (
    <input
      ref={input}
      aria-label={label}
      defaultValue={text}
      inputMode={numeric ? 'decimal' : undefined}
      onKeyDown={(e) => {
        if (e.key === 'Escape' || e.key === 'Enter' || e.key === 'Tab') done.current = true;
        onKeyDown(e);
      }}
      onBlur={(e) => {
        if (!done.current) onBlur(e.currentTarget.value);
      }}
      onMouseDown={(e) => e.stopPropagation()}
      className={cx('absolute inset-0 z-[2] w-full bg-surface px-3 text-sm outline-2 -outline-offset-2 outline-accent', numeric && 'text-right')}
    />
  );
}
