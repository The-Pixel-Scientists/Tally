// SPDX-License-Identifier: AGPL-3.0-or-later

import type { Cell, Variable } from '../engine/types.ts';

/** A cell as the Data workspace shows it: a value label when asked and there is one. */
export function cellText(value: Cell, variable: Variable | undefined, labels: boolean): string {
  if (value === null || value === undefined) return '';
  if (labels && variable) {
    const label = variable.values[String(value)];
    if (label !== undefined) return label;
  }
  if (typeof value === 'number' && variable && variable.type === 'number') {
    return value.toLocaleString('en-GB', { minimumFractionDigits: variable.decimals, maximumFractionDigits: Math.max(variable.decimals, 0), useGrouping: false });
  }
  return String(value);
}

export const variableTitle = (v: Variable) => v.label || v.name;
