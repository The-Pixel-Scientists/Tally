// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Writing a note in the Report (#93): paragraphs, bulleted and numbered
// lists, bold, italic and links, with Tiptap's open source core. What is
// kept is a small piece of Markdown (richText.ts), so a note stays plain
// words underneath and every export can read it.

import { Markdown } from '@tiptap/markdown';
import { EditorContent, useEditor, useEditorState } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import { useEffect, useId, useRef, useState } from 'react';
import type { KeyboardEvent, ReactNode } from 'react';

import { useStore } from '../app/store.tsx';
import { Button } from '../fairfold/Button.tsx';
import { cx } from '../fairfold/cx.ts';
import { FigureNode } from './figureNode.ts';
import { FigurePicker } from './FigurePicker.tsx';
import { figureAt } from './figures.ts';
import { safeHref } from './richText.ts';
import { endWriting, leaveWriting, MOST as MOST_WORDS, setWords, takesKeyboard, writingAt } from './writing.ts';
import type { Place } from './writing.ts';
import { useLetGo } from './useLetGo.ts';
import { t } from '../i18n/index.ts';

const MOST = MOST_WORDS.note;
const tool =
  'inline-flex min-h-target min-w-target items-center justify-center rounded-md px-1.5 text-sm text-muted hover:bg-sunken hover:text-ink aria-pressed:bg-accent-soft aria-pressed:text-ink';

export function RichEditor({
  label,
  initial,
  saveLabel,
  near,
  place,
  onSave,
  onCancel,
}: {
  label: string;
  /** The result the note is about, offered first when quoting a figure. */
  near?: string;
  initial: string;
  /** Where in the Report the words go. */
  place: Place;
  saveLabel: string;
  /** Resolves true when the words were kept, and the editor closes. */
  onSave: (text: string) => Promise<boolean>;
  onCancel: () => void;
}) {
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [linking, setLinking] = useState<string | null>(null);
  const [quoting, setQuoting] = useState(false);
  const { results, file } = useStore();
  // The file it was opened in: the words are that file's, whichever is open when they are kept.
  const [of] = useState(file?.id ?? '');
  const [back] = useState(() => writingAt(of, place));
  const [here] = useState(() => !back || takesKeyboard(back));
  const was = useRef(back?.kept ?? initial);
  const drop = useLetGo();
  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: false,
        code: false,
        codeBlock: false,
        blockquote: false,
        horizontalRule: false,
        strike: false,
        underline: false,
        link: { openOnClick: false, autolink: true, protocols: ['mailto'], isAllowedUri: (url) => !!safeHref(url) },
      }),
      FigureNode.configure({ lookup: (ref) => figureAt(results, ref) }),
      Markdown,
    ],
    content: back?.text ?? initial,
    contentType: 'markdown',
    // One the person left and came back to does not take the keyboard from where they are.
    autofocus: here ? 'end' : false,
    onCreate: ({ editor: e }) => {
      if (!back) was.current = e.getMarkdown().trim();
    },
    onUpdate: ({ editor: e }) => setWords(of, place, e.getMarkdown().trim(), was.current),
    editorProps: {
      attributes: {
        role: 'textbox',
        'aria-multiline': 'true',
        'aria-labelledby': `${id}-label`,
        'aria-describedby': `${id}-keys`,
        class: 'tally-rich min-h-24 w-full rounded-md border border-edge bg-surface px-3 py-2 text-body text-ink outline-none focus-visible:border-accent focus-visible:ring-4 focus-visible:ring-accent-soft',
      },
    },
  });
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      bold: e?.isActive('bold') ?? false,
      italic: e?.isActive('italic') ?? false,
      bullets: e?.isActive('bulletList') ?? false,
      numbers: e?.isActive('orderedList') ?? false,
      link: e?.isActive('link') ?? false,
      length: e ? e.getMarkdown().length : 0,
    }),
  });
  useEffect(() => () => editor?.destroy(), [editor]);
  const at = useRef(place);
  at.current = place;
  useEffect(() => () => leaveWriting(of, at.current), [of]);

  async function save() {
    if (!editor || busy) return;
    const text = editor.getMarkdown().trim();
    if (text.length > MOST) return;
    setBusy(true);
    const kept = await onSave(text);
    setBusy(false);
    if (kept) endWriting(of, place);
    else editor.commands.focus();
  }

  function cancel() {
    drop(of, place, 'many');
    onCancel();
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      if (linking !== null) setLinking(null);
      else if (quoting) setQuoting(false);
      else cancel();
    } else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void save();
    }
  }

  function applyLink() {
    if (!editor || linking === null) return;
    const href = safeHref(linking);
    const chain = editor.chain().focus().extendMarkRange('link');
    if (!linking.trim()) chain.unsetLink().run();
    else if (href) chain.setLink({ href }).run();
    else return;
    setLinking(null);
  }

  const button = (name: string, pressed: boolean, run: () => void, face: ReactNode, keys?: string) => (
    <button type="button" className={tool} aria-pressed={pressed} aria-keyshortcuts={keys} onClick={run} title={name}>
      {face}
      <span className="sr-only">{name}</span>
    </button>
  );
  const over = (state?.length ?? 0) > MOST;

  return (
    <div className="flex flex-col gap-2" onKeyDown={onKeyDown}>
      <span id={`${id}-label`} className="text-sm font-medium">
        {label}
      </span>
      {editor && (
        <div role="toolbar" aria-label={t('Formatting')} aria-controls={`${id}-text`} className="flex flex-wrap items-center gap-0.5">
          {button(t('Bold'), !!state?.bold, () => editor.chain().focus().toggleBold().run(), <span aria-hidden="true" className="font-bold">B</span>, 'Control+B')}
          {button(t('Italic'), !!state?.italic, () => editor.chain().focus().toggleItalic().run(), <span aria-hidden="true" className="font-serif italic">I</span>, 'Control+I')}
          {button(t('Bulleted list'), !!state?.bullets, () => editor.chain().focus().toggleBulletList().run(), <span aria-hidden="true">•≡</span>, 'Control+Shift+8')}
          {button(t('Numbered list'), !!state?.numbers, () => editor.chain().focus().toggleOrderedList().run(), <span aria-hidden="true">1.</span>, 'Control+Shift+7')}
          {button(t('Quote a figure'), quoting, () => setQuoting((q) => !q), <span aria-hidden="true" className="tabular-nums">1.23</span>)}
          {button(t('Link'), !!state?.link, () => setLinking((editor.getAttributes('link').href as string | undefined) ?? 'https://'), <span aria-hidden="true" className="underline">{t('Link')}</span>)}
        </div>
      )}
      {linking !== null && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="grid flex-1 gap-1 text-xs text-muted">
            {t('Link address')}
            <input
              autoFocus
              value={linking}
              onChange={(e) => setLinking(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  applyLink();
                }
              }}
              className="min-h-control rounded-md border border-edge bg-surface px-2.5 text-sm text-ink"
            />
          </label>
          <Button onClick={applyLink}>{linking.trim() ? t('Add the link') : t('Remove the link')}</Button>
        </div>
      )}
      {quoting && editor && (
        <FigurePicker
          near={near}
          onCancel={() => {
            setQuoting(false);
            editor.commands.focus();
          }}
          onPick={(ref) => {
            editor.chain().focus().insertContent({ type: 'figure', attrs: { ref } }).insertContent(' ').run();
            setQuoting(false);
          }}
        />
      )}
      <EditorContent editor={editor} id={`${id}-text`} />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" onClick={() => void save()} aria-busy={busy || undefined} aria-disabled={over || undefined}>
          {saveLabel}
        </Button>
        <Button variant="quiet" onClick={cancel}>
          {t('Cancel')}
        </Button>
        <span id={`${id}-keys`} className={cx('text-xs', over ? 'font-medium text-danger' : 'text-muted')}>
          {over ? t('Too long to keep: {length} of {most} characters.', { length: state?.length ?? 0, most: MOST }) : t('Ctrl+Enter saves. Ctrl+B bold, Ctrl+I italic.')}
        </span>
      </div>
    </div>
  );
}
