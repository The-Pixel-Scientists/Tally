// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Short messages after an action, at the foot of the window. A failure is
// announced at once; anything else politely. Each closes itself after a while
// unless the pointer or focus is on it. While a dialog is open they move to
// the top of the window, clear of the dialog's buttons at its foot (#115), and
// so they do while a workspace shows buttons along the window's foot, such as
// an analysis's Run (#280); those footers carry data-toasts-clear.

import { useEffect, useRef, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { Toast } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';
import { t } from '../i18n/index.ts';

function One({ toast, onDone, onAct }: { toast: Toast; onDone: () => void; onAct: () => void }) {
  const [held, setHeld] = useState(false);
  // onDone is made afresh each time the window draws; reading it through a ref
  // keeps the clock running, rather than starting it again on every change.
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);
  useEffect(() => {
    if (held) return;
    // Long enough to read: about fifteen letters a second.
    const t = setTimeout(() => done.current(), Math.max(toast.tone === 'danger' || toast.action ? 9000 : 5000, toast.text.length * 65));
    return () => clearTimeout(t);
  }, [held, toast.tone, toast.action, toast.text]);
  return (
    <li
      onMouseEnter={() => setHeld(true)}
      onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
      className={cx(
        'flex w-[min(28rem,calc(100vw-2rem))] animate-rise items-start gap-3 rounded-lg border bg-surface p-3.5 text-sm shadow-(--shadow-overlay)',
        toast.tone === 'danger' ? 'border-danger/40' : 'border-divider',
      )}
    >
      <Icon name={toast.tone === 'danger' ? 'close' : 'check'} className={cx('mt-0.5', toast.tone === 'danger' ? 'text-danger' : toast.tone === 'success' ? 'text-success' : 'text-muted')} />
      <p className="flex-1">{toast.text}</p>
      {toast.action && (
        <button
          type="button"
          onClick={onAct}
          aria-keyshortcuts="Control+Z Meta+Z"
          className="-my-1 rounded-sm px-1.5 py-0.5 text-sm font-semibold text-accent hover:bg-accent-soft"
        >
          {toast.action.label}
        </button>
      )}
      <button type="button" onClick={onDone} className="-m-1 inline-flex size-6 items-center justify-center rounded-sm text-muted hover:bg-sunken hover:text-ink">
        <Icon name="close" className="size-3.5" />
        <span className="sr-only">{t('Dismiss')}</span>
      </button>
    </li>
  );
}

/** Whether a dialog, or a footer of buttons, is showing: watched on the page, since they come from many places. */
function useDialogOpen(): boolean {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const look = () => setOpen(document.querySelector('[role="dialog"], [role="alertdialog"], [data-toasts-clear]') !== null);
    look();
    const watch = new MutationObserver(look);
    watch.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['role'] });
    return () => watch.disconnect();
  }, []);
  return open;
}

export function Toasts() {
  const dialogOpen = useDialogOpen();
  const { toasts, dismiss, act } = useStore();
  // Ctrl+Z (Cmd+Z) uses the newest Undo, unless the person is typing.
  const undo = toasts.findLast((toast) => toast.action?.label === t('Undo'));
  useEffect(() => {
    if (!undo) return;
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && (e.target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName));
      if (typing || e.key.toLowerCase() !== 'z' || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
      e.preventDefault();
      act(undo.id);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [undo, act]);
  const failures = toasts.filter((t) => t.tone === 'danger');
  const others = toasts.filter((t) => t.tone !== 'danger');
  return (
    <div
      data-placement={dialogOpen ? 'top' : 'bottom'}
      className={cx('pointer-events-none fixed right-5 z-[60] flex flex-col items-end gap-2 [&_li]:pointer-events-auto', dialogOpen ? 'top-5' : 'bottom-5')}
    >
      {/* aria-live is said outright although the roles imply it: an open dialog hides everything else from a screen reader but what has it. */}
      <ul role="alert" aria-live="assertive" className="flex flex-col gap-2">
        {failures.map((t) => (
          <One key={t.id} toast={t} onDone={() => dismiss(t.id)} onAct={() => act(t.id)} />
        ))}
      </ul>
      <ul role="status" aria-live="polite" className="flex flex-col gap-2">
        {others.map((t) => (
          <One key={t.id} toast={t} onDone={() => dismiss(t.id)} onAct={() => act(t.id)} />
        ))}
      </ul>
    </div>
  );
}
