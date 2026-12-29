// SPDX-License-Identifier: AGPL-3.0-or-later
//
// "Every variable here" to count or to average leaves out what holds nothing
// to be counted: case numbers, addresses, the same thing in every case, a
// moment for each. They are in the list still, to be added by themselves.

import { counted } from '../data/missing.ts';
import type { ResponseSet, Variable } from '../engine/types.ts';

const A_NUMBER_FOR_EACH = /(^|[\s_])(id|identifier|number|no|ref|reference|code|seed|index|row)$/i;
const A_PLACE = /(^|[\s_])(gps|latitude|longitude)([\s_]|$)/i; // half of where something is says nothing by itself, nor how high it lies
const ENOUGH = 20; // cases before "a different one in each" says anything

/** The questions that have been taken apart since, into a tick for each answer or a place for each thing: those are counted in their stead. */
export function takenApart(v: Variable, variables: Variable[], sets: ResponseSet[]): boolean {
  if (v.type !== 'text') return false;
  const asked = v.label || v.name;
  // "Which did you use? [Slides]" said yes and no in words, and the ticks made of it are of "Which did you use?".
  const whole = /^(.+?)\s*(?:\[[^[\]]+\]|\(choice=.+\)|\/[^/]+)$/.exec(asked)?.[1];
  return sets.some((s) => (s.label === asked || s.label === whole) && !s.vars.includes(v.name)) || [': ', '/', ' ['].some((by) => variables.filter((x) => x.type === 'number' && x.label.startsWith(`${asked.replace(/[ :.]+$/, '')}${by}`)).length > 1);
}

// What a survey tool writes down of each response by itself, beside the answers, and the column nothing but that tool has.
// Elsewhere "Progress" and "Status" may well be what somebody asked about.
const ITS_OWN: [name: RegExp, own: RegExp][] = [
  [/^(RecordedDate|ResponseId)$/, /^(StartDate|EndDate|Status|Progress|Duration_in_seconds|Finished|RecordedDate|ResponseId|DistributionChannel|UserLanguage)$/], // Qualtrics
  [/^(submitdate|lastpage)$/, /^(id|submitdate|lastpage|startlanguage|seed|startdate|datestamp|refurl|interviewtime|groupTime\w*)$/], // LimeSurvey
  [/^(Submit_Date_UTC|Network_ID)$/, /^(Response_Type|Start_Date_UTC|Stage_Date_UTC|Submit_Date_UTC|Network_ID|Tags|Ending)$/], // Typeform
  [/^Collector_ID$/, /^(Respondent_ID|Collector_ID|Start_Date|End_Date|IP_Address)$/], // SurveyMonkey
  [/^(submission_time|deviceid)$/, /^(start|end|today|deviceid|uuid|submission_time|validation_status|submitted_by|version__|index|id|status|notes|tags)$/], // KoboToolbox
];

/** The names of what the survey tool itself wrote down. */
export function toolsOwn(variables: Variable[]): Set<string> {
  return new Set(ITS_OWN.flatMap(([name, own]) => (variables.some((v) => name.test(v.name)) ? variables.filter((v) => own.test(v.name)).map((v) => v.name) : [])));
}

export const MOST_AT_ONCE = 60;
const MOST_WORDS = 12; // more different answers than this are people's own words, or names

/** The questions to follow from one wave to the next, for somebody who has not picked any: none of the case numbers, dates and comments. Empty where there are too many to go in together. */
export function worthFollowing(variables: Variable[], sets: ResponseSet[], wave: string): string[] {
  const own = toolsOwn(variables);
  const all = variables.filter(
    (v) => v.name !== wave && v.type !== 'date' && worthCounting(v) && !own.has(v.name) && !takenApart(v, variables, sets) && !A_NUMBER_FOR_EACH.test(v.name) && !A_NUMBER_FOR_EACH.test(v.label) && (v.type === 'number' || counted(v).distinct <= MOST_WORDS),
  );
  return all.length > MOST_AT_ONCE ? [] : all.map((v) => v.name);
}

export function worthCounting(v: Variable): boolean {
  const { valid, distinct } = counted(v);
  if (valid === 0 || (distinct === 1 && valid >= 3)) return false;
  if (v.type === 'date') return distinct <= 31;
  if (valid >= ENOUGH && (A_PLACE.test(v.name) || A_PLACE.test(v.label))) return false;
  if (valid < ENOUGH || distinct < 0.95 * valid) return true;
  // A different one in nearly every case: words or a number that names it. Amounts are averaged and not counted.
  const inARow = distinct === valid && v.stats?.min !== undefined && (v.stats.min === 0 || v.stats.min === 1) && v.stats.max === v.stats.min + valid - 1; // 1, 2, 3 down the file
  return v.type === 'number' && !inARow && !A_NUMBER_FOR_EACH.test(v.name) && !A_NUMBER_FOR_EACH.test(v.label);
}
