// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A result's table on the clipboard (#25): as HTML that Word, LibreOffice and
// Google Docs paste as a real table, set as the page sets it (figures right,
// header and totals ruled), and as tab-separated text for a spreadsheet or a
// plain editor.

import type { TableBlock } from '../engine/types.ts';
import { tableCells } from './format.ts';

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const FONT = 'font-family:Calibri,Arial,sans-serif;font-size:10pt;';
const RULE = '1pt solid #000000';

/** The table as an HTML fragment with its styles written in, since a pasted table keeps only inline styles. */
export function tableHtml(block: TableBlock): string {
  const cells = tableCells(block);
  const numeric = block.columns.map((c, i) => i > 0 && c.format !== 'text');
  const align = (i: number) => (numeric[i] ? 'right' : 'left');
  const pad = 'padding:2pt 6pt;';
  const parts: string[] = [];
  if (block.title) parts.push(`<p style="${FONT}font-weight:bold;margin:0 0 4pt 0;">${esc(block.title)}</p>`);
  parts.push(`<table style="border-collapse:collapse;${FONT}">`);
  parts.push('<thead>');
  if (block.spanner) {
    const from = block.columns.findIndex((c, i) => i > 0 && c.format !== 'text');
    if (from > 0)
      parts.push(`<tr><td colspan="${from}" style="${pad}"></td><th colspan="${block.columns.length - from}" style="${pad}text-align:center;border-bottom:0.5pt solid #000000;">${esc(block.spanner)}</th></tr>`);
  }
  parts.push(
    `<tr>${block.columns.map((c, i) => `<th style="${pad}text-align:${align(i)};border-top:${RULE};border-bottom:${RULE};font-weight:bold;">${esc(c.label)}</th>`).join('')}</tr>`,
  );
  parts.push('</thead><tbody>');
  cells.forEach((row, r) => {
    const total = block.rows[r]?.['_total'] === true;
    const firstTotal = total && block.rows[r - 1]?.['_total'] !== true;
    const last = r === cells.length - 1;
    const style = (i: number) =>
      `${pad}text-align:${align(i)};${firstTotal ? `border-top:0.5pt solid #000000;` : ''}${last ? `border-bottom:${RULE};` : ''}${total ? 'font-weight:bold;' : ''}`;
    parts.push(`<tr>${row.map((text, i) => `<td style="${style(i)}">${esc(text)}</td>`).join('')}</tr>`);
  });
  parts.push('</tbody></table>');
  for (const note of block.footnotes ?? []) parts.push(`<p style="${FONT}font-size:8.5pt;font-style:italic;margin:2pt 0 0 0;">${esc(note)}</p>`);
  return parts.join('');
}

/** The table as tab-separated text, its title first. */
export function tableText(block: TableBlock): string {
  const clean = (s: string) => s.replace(/[\t\r\n]+/g, ' ');
  const lines = [block.columns.map((c) => clean(c.label)).join('\t'), ...tableCells(block).map((row) => row.map(clean).join('\t'))];
  return [block.title, ...lines, ...(block.footnotes ?? [])].filter(Boolean).join('\n');
}

/** Puts the table on the clipboard as HTML and text; where the page may only write text, as text. */
export async function copyTable(block: TableBlock): Promise<void> {
  const text = tableText(block);
  if (typeof ClipboardItem !== 'undefined' && navigator.clipboard?.write) {
    const html = `<!doctype html><html><body>${tableHtml(block)}</body></html>`;
    try {
      await navigator.clipboard.write([new ClipboardItem({ 'text/html': new Blob([html], { type: 'text/html' }), 'text/plain': new Blob([text], { type: 'text/plain' }) })]);
      return;
    } catch {
      // Fall through to text.
    }
  }
  await navigator.clipboard.writeText(text);
}
