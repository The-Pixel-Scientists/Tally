// SPDX-License-Identifier: AGPL-3.0-or-later

import type { ReactNode, Ref } from 'react';

/** The top of a workspace sheet: what it is, about what, and its actions. */
export function WorkspaceHeader({
  eyebrow,
  title,
  meta,
  actions,
  children,
  headingRef,
}: {
  eyebrow: string;
  title: string;
  meta?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  /** Given when focus should be able to move to the heading, as at each step of a walk-through. */
  headingRef?: Ref<HTMLHeadingElement>;
}) {
  return (
    <header className="flex flex-col gap-3 border-b border-divider px-7 pt-5">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="text-xs font-semibold tracking-wide text-muted uppercase">{eyebrow}</p>
          <h1 ref={headingRef} tabIndex={headingRef ? -1 : undefined} className="truncate text-2xl font-semibold tracking-tight outline-none">
            {title}
          </h1>
          {meta && <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">{meta}</div>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2 pb-0.5">{actions}</div>}
      </div>
      {children}
    </header>
  );
}
