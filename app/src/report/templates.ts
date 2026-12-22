// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Report templates (#103): starting layouts for common reports. A template
// adds headings, and under each a note in italics saying what goes there,
// at the end of the Report. The person moves their results under the
// headings and writes over the notes; nothing is filled in for them, since
// Tally does no writing of its own (docs/STUDIO.md).

import type { OwnItem } from '../engine/types.ts';
import { msg } from '../i18n/index.ts';

export interface ReportTemplate {
  id: string;
  label: string;
  about: string;
  items: { kind: OwnItem['kind']; text: string }[];
}

/** Marked text: the menu says it in the person's language as it adds it to the Report. */
const section = (heading: string, guide: string) => [
  { kind: 'heading' as const, text: heading },
  { kind: 'note' as const, text: guide },
];

export const TEMPLATES: ReportTemplate[] = [
  {
    id: 'topline',
    label: msg('Survey topline'),
    about: msg('The headline figures of a survey, who took part and how it was done.'),
    items: [
      ...section(msg('Summary'), msg('In two or three sentences, what the survey found. Quote a figure with Quote a figure in the note editor.')),
      ...section(msg('Who took part'), msg('Who was asked, when and how, and how many answered. Frequencies of age, gender and region belong here.')),
      ...section(msg('Main findings'), msg('One result for each question that matters most, each with a sentence on what it shows.')),
      ...section(msg('How the survey was done'), msg('The sample, the weighting and what a difference needs to be to count. Say what the survey cannot tell you.')),
    ],
  },
  {
    id: 'methods',
    label: msg('Methods note'),
    about: msg('How the analysis was done, for a reader who wants to check it.'),
    items: [
      ...section(msg('Data'), msg('Where the data came from, how many cases, and any cases left out and why.')),
      ...section(msg('Measures'), msg('Each variable used, how it was measured and any changes made to it. The Steps tab lists the changes.')),
      ...section(msg('Analysis'), msg('Each test, why it fits, and the options chosen. The Python script repeats every result.')),
      ...section(msg('Limitations'), msg('What the data and the tests cannot show.')),
    ],
  },
  {
    id: 'briefing',
    label: msg('Short briefing'),
    about: msg('A page for a busy reader: the points first, then the evidence.'),
    items: [
      ...section(msg('Key points'), msg('Three to five points, as a list, each one sentence.')),
      ...section(msg('The evidence'), msg('The results behind each point, in the same order.')),
      ...section(msg('What it means'), msg('What a reader should do or watch for next.')),
    ],
  },
];
