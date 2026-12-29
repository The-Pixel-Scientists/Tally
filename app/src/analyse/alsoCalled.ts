// SPDX-License-Identifier: AGPL-3.0-or-later
//
// Other words people know an analysis by, or meet it as in another program,
// so that a search for them finds it (#416). Only what its own title,
// question and description do not say.

import { msg, t } from '../i18n/index.ts';

export const ALSO_CALLED: Record<string, string> = {
  frequencies: msg('topline marginals one-way table percentages counts'),
  descriptives: msg('mean median standard deviation summary statistics'),
  summary_table: msg('Table 1 baseline characteristics demographics tableone gtsummary'),
  explore: msg('histogram boxplot percentiles outliers'),
  crosstabs: msg('cross-tabulation contingency table pivot chi-square'),
  tables: msg('banner tables banners custom tables cross breaks ctables'),
  multiple_response: msg('tick all that apply select all check all mrsets'),
  chart: msg('graph plot bar line scatter pie'),
  question_grid: msg('matrix battery Likert stacked bars'),
  how_many_at_a_time: msg('headcount turnover churn retention caseload census occupancy membership open cases active stock running total joiners leavers'),
  means: msg('pivot table totals by month and product sums subtotals average by group'),
  case_list: msg('which ones overdue due expired rows records line listing case summaries print filter names detail show data'),
  yes_share: msg('audit compliance standard target checklist inspection criteria pass rate percent yes proportion met'),
  net_score: msg('nps net promoter score recommend top box'),
  wave_change: msg('tracker trend over time'),
  paired_change: msg('before and after pre post evaluation outcomes repeated same people control group difference in differences'),
  careless: msg('straightlining straight-lining speeders data quality'),
  regression_linear: msg('ols multiple regression least squares interaction'),
  regression_logistic: msg('logit odds ratio interaction'),
  glm: msg('glm Poisson negative binomial gamma counts'),
  mixed: msg('multilevel hierarchical linear random effects lmer hlm interaction'),
  gee: msg('gee repeated measures clustered'),
  mediation: msg('indirect effect process macro'),
  moderation: msg('interaction simple slopes process macro'),
  key_drivers: msg('relative importance Shapley driver analysis'),
  path_model: msg('sem structural equation model lavaan amos'),
  correlations: msg('Pearson Spearman Kendall'),
  reliability: msg('Cronbach alpha omega internal consistency'),
  control_chart: msg('SPC statistical process control Shewhart XmR individuals moving range p chart u chart c chart run chart special cause'),
  rates: msg('incidence rate ratio person-years per 1,000 per 100,000 conversion rate A/B test Poisson mortality'),
  agreement: msg('kappa Cohen Fleiss Krippendorff icc intraclass inter-rater interrater reliability Bland-Altman limits of agreement repeatability'),
  factor: msg('efa pca exploratory'),
  cfa: msg('cfa sem lavaan'),
  kmeans: msg('segmentation segments'),
  hierarchical: msg('segmentation dendrogram'),
  latent_class: msg('lca segmentation segments mixture'),
  tree: msg('chaid cart segmentation'),
  rake: msg('raking rim weighting post-stratification calibration'),
  nonresponse: msg('non-response nonresponse adjustment response rate propensity weighting'),
  power: msg('margin of error'),
  missing_analysis: msg('non-response gaps mcar'),
  multiple_imputation: msg('mice imputation'),
  anova_factorial: msg('two-way ANOVA covariate randomised block'),
  equivalence_independent: msg('tost'),
  equivalence_paired: msg('tost'),
};

/** What the market research plugin adds (docs/guide/market-research.md), for a search by somebody who has not got it. */
const IN_A_PLUGIN = ['turf', 'maxdiff', 'max diff', 'best worst', 'best-worst', 'conjoint'];

/** Where to get what was looked for, when a plugin has it. */
export function inAPlugin(query: string): string | null {
  const q = query.trim().toLowerCase();
  if (q.length < 3 || !IN_A_PLUGIN.some((x) => x.startsWith(q) || q.startsWith(x))) return null;
  return t('TURF, MaxDiff and conjoint are in a plugin. Get market-research.tallyplugin from {address}, then open it here.', { address: 'github.com/The-Pixel-Scientists/Tally/releases' });
}
