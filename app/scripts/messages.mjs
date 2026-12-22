// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Keeps the translation files in step with the English in the code
// (docs/TRANSLATING.md).
//
//   node scripts/messages.mjs              add new text to each file, empty, and drop text no longer used
//   node scripts/messages.mjs --check      fail on a mistake: a lost {value}, a missing plural form, text that cannot be found
//   node scripts/messages.mjs --unwrapped  list text on the screen that is not wrapped in t()
//
// Missing translations are counted, never a failure: the app shows the
// English, and whoever changes the English need not know the other language.

import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';

import ts from 'typescript';

const app = resolve(import.meta.dirname, '..');
const src = join(app, 'src');
const folder = join(src, 'i18n');
const flag = process.argv[2];

const files = readdirSync(src, { recursive: true, encoding: 'utf8' })
  .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f) && !/^(fairfold|i18n|test)[\\/]/.test(f))
  .map((f) => join(src, f));

/** English text -> where it is, and its one-of-something wording when it depends on a count. */
const used = new Map();
const mistakes = [];
const unwrapped = [];

const isText = (node) => ts.isStringLiteralLike(node);
const shown = new Set(['aria-label', 'title', 'label', 'placeholder', 'description', 'alt', 'what']);

for (const path of files) {
  const file = ts.createSourceFile(path, readFileSync(path, 'utf8'), ts.ScriptTarget.Latest, true, path.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  const at = (node) => `${relative(app, path)}:${file.getLineAndCharacterOfPosition(node.getStart()).line + 1}`;
  const names = new Map();
  for (const line of file.statements) {
    if (!ts.isImportDeclaration(line) || !/\/i18n\/index\.ts$/.test(line.moduleSpecifier.text)) continue;
    for (const n of line.importClause?.namedBindings?.elements ?? []) names.set(n.name.text, (n.propertyName ?? n.name).text);
  }
  const visit = (node, inFunction) => {
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
      const kind = names.get(node.expression.text);
      if (kind === 't' || kind === 'msg' || kind === 'rich' || kind === 'plural') {
        const texts = node.arguments.slice(0, kind === 'plural' ? 3 : 1).slice(kind === 'plural' ? 1 : 0);
        if (!texts.length || !texts.every(isText)) mistakes.push(`${at(node)}: ${kind}() needs its English as a plain string, so it can be listed for translation.`);
        else if (kind === 'plural') used.set(texts[1].text, { at: at(node), one: texts[0].text });
        else if (!used.has(texts[0].text)) used.set(texts[0].text, { at: at(node) });
        if (kind !== 'msg' && !inFunction) mistakes.push(`${at(node)}: ${kind}() runs as the file loads, before the language is known. Mark the text with msg() and say it with tr().`);
      }
    }
    if (ts.isJsxText(node) && /\p{L}{2}/u.test(node.text)) unwrapped.push(`${at(node)}: ${node.text.trim().replace(/\s+/g, ' ')}`);
    if (ts.isJsxAttribute(node) && shown.has(node.name.getText()) && node.initializer && ts.isStringLiteral(node.initializer)) unwrapped.push(`${at(node)}: ${node.name.getText()}="${node.initializer.text}"`);
    // Text chosen inside braces, such as {busy ? 'Saving…' : 'Save'}, and sentences built in backticks.
    const parent = node.parent;
    if (isText(node) && /^\p{Lu}.*\p{L}/u.test(node.text) && ts.isConditionalExpression(parent) && parent.condition !== node) unwrapped.push(`${at(node)}: ${node.text}`);
    if (ts.isTemplateExpression(node) && /\p{L}{2,} | \p{L}{2,}/u.test([node.head, ...node.templateSpans.map((s) => s.literal)].map((x) => x.text).join('#')) && !ts.isJsxAttribute(parent?.parent ?? node)) unwrapped.push(`${at(node)}: ${node.getText()}`);
    const enters = inFunction || ts.isFunctionLike(node);
    ts.forEachChild(node, (child) => visit(child, enters));
  };
  visit(file, false);
}

// The names, questions, options and hints of the analyses come from the engine.
// The recording of its catalogue (scripts/refresh-recording.py) lists them.
const said = new Set(['title', 'label', 'question', 'about', 'hint', 'message']);
const collect = (value, key) => {
  if (Array.isArray(value)) value.forEach((v) => collect(v, key));
  else if (value && typeof value === 'object') Object.entries(value).forEach(([k, v]) => collect(v, k));
  else if (typeof value === 'string' && said.has(key) && /\p{L}/u.test(value) && !used.has(value)) used.set(value, { at: 'the engine' });
};
const { families, procedures, goals } = JSON.parse(readFileSync(join(app, 'fixtures', 'recorded-engine.json'), 'utf8')).catalogue;
collect([families, procedures, goals]);

if (flag === '--unwrapped') {
  console.log(unwrapped.join('\n') || 'All the text found is wrapped.');
  process.exit(0);
}

const holes = (words) => [...new Set(words.match(/\{\w+\}/g) ?? [])].sort().join(' ');

for (const name of readdirSync(folder).filter((f) => f.endsWith('.json'))) {
  const path = join(folder, name);
  const code = name.replace('.json', '');
  const have = JSON.parse(readFileSync(path, 'utf8'));
  const forms = new Intl.PluralRules(code).resolvedOptions().pluralCategories;

  for (const [english, words] of Object.entries(have)) {
    const one = used.get(english)?.one;
    if (typeof words === 'string') {
      if (one !== undefined && words) mistakes.push(`${name}: "${english}" depends on a count, so it needs ${forms.join(', ')}.`);
      else if (words && holes(words) !== holes(english)) mistakes.push(`${name}: "${english}" has ${holes(english) || 'no values'}, its translation has ${holes(words) || 'none'}.`);
      continue;
    }
    if (used.has(english) && one === undefined) mistakes.push(`${name}: "${english}" does not depend on a count, so it needs one translation.`);
    const filled = forms.filter((f) => words[f]);
    if (filled.length && filled.length < forms.length) mistakes.push(`${name}: "${english}" lacks ${forms.filter((f) => !words[f]).join(', ')}.`);
    // One of something may leave the number out, as English does in "a case".
    for (const f of filled) if (f === 'other' && holes(words[f]) !== holes(english)) mistakes.push(`${name}: "${english}" has ${holes(english) || 'no values'}, its "${f}" has ${holes(words[f]) || 'none'}.`);
  }

  const next = {};
  for (const [english, { one }] of [...used].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))) next[english] = have[english] ?? (one === undefined ? '' : Object.fromEntries(forms.map((f) => [f, ''])));
  const missing = Object.values(next).filter((w) => (typeof w === 'string' ? !w : !w.other)).length;
  const gone = Object.keys(have).filter((k) => !used.has(k)).length;
  if (flag !== '--check') writeFileSync(path, `${JSON.stringify(next, null, 2)}\n`);
  console.log(`${name}: ${used.size - missing} of ${used.size} translated, ${missing} to do, ${gone} no longer used${flag === '--check' ? '' : ' and dropped'}.`);
}

console.log(`${used.size} pieces of text can be translated.`);

if (mistakes.length) {
  console.error(mistakes.join('\n'));
  process.exit(1);
}
