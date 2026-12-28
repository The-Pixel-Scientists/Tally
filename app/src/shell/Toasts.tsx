// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Short messages after an action, at the foot of the window. A failure is
// announced at once; anything else politely. Each closes itself after a while
// unless the pointer or focus is on it. While a dialog is open they move to
// the top of the window, clear of the dialog's buttons at its foot (#115).
// While a workspace shows buttons along the window's foot, such as an
// analysis's Run (#280), they stand just above those: at the top they would
// lie over the start of the page, where the guide says what to look at first.
// Such footers carry data-toasts-clear.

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
  // Long enough to read: about fifteen letters a second.
  const time = Math.max(toast.tone === 'danger' || toast.action ? 9000 : 5000, toast.text.length * 65);
  // A pointer on its way past holds the clock and does not wind it back to the start.
  const left = useRef(time);
  useEffect(() => {
    if (held) return;
    const from = Date.now();
    const t = setTimeout(() => done.current(), Math.max(left.current, 2000));
    return () => {
      clearTimeout(t);
      left.current -= Date.now() - from;
    };
  }, [held, time]);
  return (
    <div
      onMouseEnter={() => setHeld(true)}
      onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
      className={cx(
        'pointer-events-auto flex w-[min(28rem,calc(100vw-2rem))] animate-rise items-start gap-3 rounded-lg border bg-surface p-3.5 text-sm shadow-(--shadow-overlay)',
        toast.tone === 'danger' ? 'border-danger/40' : 'border-divider',
      )}
    >
      <Icon name={toast.tone === 'danger' ? 'close' : 'check'} className={cx('mt-0.5', toast.tone === 'danger' ? 'text-danger' : toast.tone === 'success' ? 'text-success' : 'text-muted')} />
      {/* A short message has its button beside it, and a long one under it, or its words are a column of three each. */}
      <div className={cx('flex min-w-0 flex-1 gap-3', toast.text.length > 90 && 'flex-col items-start gap-2')}>
        <p className="min-w-0 flex-1 wrap-anywhere">{toast.text}</p>
        {toast.action && (
          <button
            type="button"
            onClick={onAct}
            aria-keyshortcuts={toast.action.label === t('Undo') ? 'Control+Z Meta+Z' : undefined}
            className={cx('rounded-sm px-1.5 py-0.5 text-sm font-semibold text-accent hover:bg-accent-soft', toast.text.length > 90 ? '-ml-1.5' : '-my-1 self-start')}
          >
            {toast.action.label}
          </button>
        )}
      </div>
      <button type="button" onClick={onDone} className="-m-1 inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-muted hover:bg-sunken hover:text-ink">
        <Icon name="close" className="size-3.5" />
        <span className="sr-only">{t('Dismiss')}</span>
      </button>
    </div>
  );
}

const BESIDE_THE_EDGE = 20;
const A_FOOTER = 76; // its height, where the page has not been laid out yet

/** Where the messages go: 'top' while a dialog is open, or how far up from the
 * window's foot. Watched on the page, since dialogs and footers of buttons
 * come from many places; the footers are measured only while there is a message. */
function usePlace(showing: boolean): 'top' | number {
  const [place, setPlace] = useState<'top' | number>(BESIDE_THE_EDGE);
  useEffect(() => {
    const look = () => {
      if (document.querySelector('[role="dialog"], [role="alertdialog"]')) return setPlace('top');
      const taken = [...document.querySelectorAll('[data-toasts-clear]')].map((footer) => {
        const box = showing ? footer.getBoundingClientRect() : null;
        return box?.height ? window.innerHeight - box.top : A_FOOTER;
      });
      setPlace(Math.round(Math.max(BESIDE_THE_EDGE, ...taken.map((t) => t + 12))));
    };
    look();
    const watch = new MutationObserver(look);
    watch.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['role'] });
    window.addEventListener('resize', look);
    return () => {
      watch.disconnect();
      window.removeEventListener('resize', look);
    };
  }, [showing]);
  return place;
}

export function Toasts() {
  const { toasts, dismiss, act } = useStore();
  const place = usePlace(toasts.length > 0);
  const failures = toasts.filter((t) => t.tone === 'danger');
  const others = toasts.filter((t) => t.tone !== 'danger');
  return (
    <div
      data-placement={place === 'top' ? 'top' : place > BESIDE_THE_EDGE ? 'above' : 'bottom'}
      className={cx('pointer-events-none fixed right-5 z-[60] flex flex-col items-end gap-2', place === 'top' && 'top-5')}
      style={place === 'top' ? undefined : { bottom: place }}
    >
      {/* aria-live is said outright although the roles imply it: an open dialog hides everything else from a screen reader but what has it. */}
      <div role="alert" aria-live="assertive" className="flex flex-col gap-2">
        {failures.map((t) => (
          <One key={t.id} toast={t} onDone={() => dismiss(t.id)} onAct={() => act(t.id)} />
        ))}
      </div>
      <div role="status" aria-live="polite" className="flex flex-col gap-2">
        {others.map((t) => (
          <One key={t.id} toast={t} onDone={() => dismiss(t.id)} onAct={() => act(t.id)} />
        ))}
      </div>
    </div>
  );
}
