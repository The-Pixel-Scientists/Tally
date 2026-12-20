// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Short messages after an action, at the foot of the window. A failure is
// announced at once; anything else politely. Each closes itself after a while
// unless the pointer or focus is on it.

import { useEffect, useState } from 'react';

import { cx } from '../fairfold/cx.ts';
import { useStore } from '../app/store.tsx';
import type { Toast } from '../app/store.tsx';
import { Icon } from '../ui/icons.tsx';

function One({ toast, onDone }: { toast: Toast; onDone: () => void }) {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (held) return;
    const t = setTimeout(onDone, toast.tone === 'danger' ? 9000 : 5000);
    return () => clearTimeout(t);
  }, [held, onDone, toast.tone]);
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
      <button type="button" onClick={onDone} className="-m-1 inline-flex size-6 items-center justify-center rounded-sm text-muted hover:bg-sunken hover:text-ink">
        <Icon name="close" className="size-3.5" />
        <span className="sr-only">Dismiss</span>
      </button>
    </li>
  );
}

export function Toasts() {
  const { toasts, dismiss } = useStore();
  const failures = toasts.filter((t) => t.tone === 'danger');
  const others = toasts.filter((t) => t.tone !== 'danger');
  return (
    <div className="pointer-events-none fixed right-5 bottom-5 z-[60] flex flex-col items-end gap-2 [&_li]:pointer-events-auto">
      <ul role="alert" className="flex flex-col gap-2">
        {failures.map((t) => (
          <One key={t.id} toast={t} onDone={() => dismiss(t.id)} />
        ))}
      </ul>
      <ul role="status" className="flex flex-col gap-2">
        {others.map((t) => (
          <One key={t.id} toast={t} onDone={() => dismiss(t.id)} />
        ))}
      </ul>
    </div>
  );
}
