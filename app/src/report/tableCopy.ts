// SPDX-License-Identifier: AGPL-3.0-or-later
//
// A result's table on the clipboard (#25): as HTML that Word, LibreOffice and
// Google Docs paste as a real table, set as the page sets it (figures right,
// header and totals ruled), and as tab-separated text for a spreadsheet or a
// plain editor.

import type { TableBlock } from '../engine/types.ts';
import { headingsOver, tableCells } from './format.ts';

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
  const over = headingsOver(block);
  if (over[0]) {
    const heads = over.map((o) => `<th colspan="${o.to - o.from}" style="${pad}text-align:center;border-bottom:0.5pt solid #000000;">${esc(o.text)}</th>`);
    parts.push(`<tr><td colspan="${over[0].from}" style="${pad}"></td>${heads.join('')}</tr>`);
  }
  parts.push(
    `<tr>${block.columns.map((c, i) => `<th style="${pad}text-align:${align(i)};border-top:${RULE};border-bottom:${RULE};font-weight:bold;">${esc(c.label)}</th>`).join('')}</tr>`,
  );
  parts.push('</thead><tbody>');
  cells.forEach((row, r) => {
    if (block.rows[r]?.['_section'] === true) {
      parts.push(`<tr><th colspan="${row.length}" style="${pad}text-align:left;font-weight:bold;">${esc(row[0] ?? '')}</th></tr>`);
      return;
    }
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
  // Under a banner the same answer can head two columns, so the questions go on a line above, as they do on the page.
  const over = (block.spans ?? []).length ? [block.columns.map((_, i) => clean(block.spans?.find((s) => s.from === i)?.text ?? '')).join('\t')] : [];
  const lines = [...over, block.columns.map((c) => clean(c.label)).join('\t'), ...tableCells(block).map((row) => row.map(clean).join('\t'))];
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
