// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A box that scrolls sideways and says so. When its content is wider than
// it, a fade marks each edge the content continues past, a line under it
// says there is more, and the box takes focus with a name, so arrow keys
// scroll it for anyone without a trackpad.

import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';

import { cx } from '../fairfold/cx.ts';
import { t } from '../i18n/index.ts';

export function SideScroll({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ left: false, right: false });

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => {
      const left = el.scrollLeft > 1;
      const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
      setEdges((was) => (was.left === left && was.right === right ? was : { left, right }));
    };
    el.addEventListener('scroll', measure, { passive: true });
    // The observer calls once at the start too, for every box on the page together, where measuring each here would lay the page out once for each.
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
    if (!observer) measure();
    observer?.observe(el);
    if (el.firstElementChild) observer?.observe(el.firstElementChild);
    return () => {
      el.removeEventListener('scroll', measure);
      observer?.disconnect();
    };
  }, []);

  const wide = edges.left || edges.right;
  return (
    <div className={cx('flex flex-col gap-1', className)}>
      <div className="relative">
        <div
          ref={box}
          className="overflow-x-auto"
          {...(wide ? { tabIndex: 0, role: 'region', 'aria-label': t('{label}, scrolls sideways', { label }) } : {})}
        >
          {children}
        </div>
        <span aria-hidden="true" className={cx('pointer-events-none absolute inset-y-0 left-0 w-8 bg-linear-to-r from-surface to-transparent transition-opacity duration-(--motion-fast)', edges.left ? 'opacity-100' : 'opacity-0')} />
        <span aria-hidden="true" className={cx('pointer-events-none absolute inset-y-0 right-0 w-8 bg-linear-to-l from-surface to-transparent transition-opacity duration-(--motion-fast)', edges.right ? 'opacity-100' : 'opacity-0')} />
      </div>
      {wide && (
        <p className="text-xs text-muted">
          {edges.right ? t('More columns to the right. Scroll sideways, or focus the table and use the arrow keys.') : t('Scrolled to the last column.')}
        </p>
      )}
    </div>
  );
}
