// SPDX-License-Identifier: AGPL-3.0-or-later
//
// The engine's descriptions of charts, as it sends them in a result's
// blocks. The engine decides what to draw and with which figures; this
// package only draws it (charts never compute statistics).

export interface BarChart {
  kind: 'bar';
  title: string;
  x_label: string;
  y_label: string;
  categories: string[];
  /** A value of null is a group with nothing to show: no bar, and a blank in the table. */
  series: { name: string; values: (number | null)[] }[];
  stacked: boolean;
  horizontal: boolean;
  suffix: string;
  decimals: number;
  /** For each series, a [low, high] interval per category. */
  errors?: [number, number][][];
  /** The intervals are credible ones, from a Bayesian test, not confidence intervals. */
  credible?: boolean;
  /** A compact letter display, one per category: categories sharing a letter were not found to differ. */
  letters?: string[];
  /** Which comparisons the letters come from. */
  letters_note?: string;
  /** Dashed reference lines across the bars, such as an autocorrelation's 95% bounds or a balance threshold. */
  bounds?: number[];
  /** What the dashed lines are, for the legend. */
  bounds_name?: string;
  /** A person's highlight: these categories in colour, the rest muted (#87). */
  highlight?: string[];
  /** A person's notes on categories (#87). */
  notes?: { at: string; text: string }[];
}

/** What the points of a rating say, by their numbers, for the value axis to name them: {"1": "Never", "2": "Sometimes"}. */
export type Words = Record<string, string>;

export interface BoxChart {
  kind: 'box';
  title: string;
  x_label: string;
  y_label: string;
  groups: { name: string; q1: number; median: number; q3: number; lo: number; hi: number; mean: number; n: number; outliers: number[] }[];
  words?: Words;
}

export interface HistChart {
  kind: 'hist';
  title: string;
  x_label: string;
  y_label: string;
  bins: { x0: number; x1: number; count: number }[];
  /** A normal curve scaled to the counts, as [x, y] points. */
  curve?: [number, number][];
}

export interface HeatChart {
  kind: 'heat';
  title: string;
  rows: string[];
  cols: string[];
  values: (number | null)[][];
  min: number;
  max: number;
  decimals: number;
  /** Circles: a square matrix (of correlations) with a circle above the diagonal, its area the size of the value and its colour the sign, and the figure below. */
  marks?: 'cells' | 'circles';
  /** Sequential: one hue, light to dark, for amounts such as the share of a row (a confusion matrix). Diverging otherwise. */
  scale?: 'diverging' | 'sequential';
  /** A part of a longer chart: its rows stay as flat as that one's. */
  flat?: boolean;
  /** What the columns and rows are, such as Predicted and Actual. */
  x_label?: string;
  y_label?: string;
}

export interface LineChart {
  kind: 'line';
  title: string;
  x_label: string;
  y_label: string;
  x: (number | string)[];
  x_type?: 'number' | 'category';
  /** lo2 and hi2: an inner band inside lo and hi, shaded darker, as a forecast fan's 80% inside its 95%; bands names the outer and the inner, or the one there is. */
  series: { name: string; values: (number | null)[]; step?: boolean; dashed?: boolean; lo?: (number | null)[]; hi?: (number | null)[]; lo2?: (number | null)[]; hi2?: (number | null)[]; bands?: [string, string?] }[];
  suffix: string;
  decimals: number;
  y_min?: number;
  y_max?: number;
  /** Points marked on the curves, such as a chosen cut-off: each in its series' colour with a short label. */
  points?: { series: string; x: number | string; y: number; label: string; open?: boolean }[];
  /** A person's notes at points along the axis, matched to x as text (#87). */
  notes?: { at: string; text: string }[];
}

export interface ScatterChart {
  kind: 'scatter';
  title: string;
  x_label: string;
  y_label: string;
  /** [x, y] or [x, y, group index]. */
  points: number[][];
  /** x is a date, as the days since the start of 1970. */
  x_days?: boolean;
  groups?: string[];
  lines?: { name: string; points: [number, number][] }[];
  /** A band around the first line, such as its 95% confidence band: [x, low, high] points. */
  band?: { name: string; points: [number, number, number][] };
  labels?: string[];
  /** The labels are short, and each is written over its point. */
  named?: boolean;
  /** Larger values sit lower, as in a funnel plot. */
  flip_y?: boolean;
  /** Arrows from the origin, each named at its tip, such as a biplot's variables. */
  arrows?: { name: string; x: number; y: number }[];
  note?: string;
}

export interface SegmentsChart {
  kind: 'segments';
  title: string;
  y_label: string;
  /** Each segment is a path of [x, y] points (a dendrogram's joins). */
  segments: [number, number][][];
  leaves: string[];
  leaf_step: number;
  leaf_start: number;
  cut?: number | null;
  note?: string;
}

export interface ForestChart {
  kind: 'forest';
  title: string;
  x_label: string;
  rows: { label: string; est: number; lo: number; hi: number; weight?: number; summary?: boolean }[];
  ref: number;
  log: boolean;
}

/**
 * The items of a rating scale, each a bar centred on the middle answer:
 * answers below it to the left, those above to the right, and the middle
 * answer, when there is one, split across the centre.
 */
export interface DivergingChart {
  kind: 'diverging';
  title: string;
  x_label: string;
  /** The answers, lowest first. */
  categories: string[];
  /** Each item's percentage giving each answer, in the order of categories. */
  items: { name: string; values: number[]; n?: number }[];
  /** The index of the middle answer, or null for an even scale. */
  neutral: number | null;
  decimals: number;
}

/**
 * A raincloud for each group: the shape of its spread as a curve, a box
 * plot, and its cases as points.
 */
export interface RainChart {
  kind: 'rain';
  title: string;
  /** The measure, along the axis. */
  x_label: string;
  /** The groups, if any. */
  y_label: string;
  groups: {
    name: string;
    n: number;
    q1: number;
    median: number;
    q3: number;
    lo: number;
    hi: number;
    mean: number;
    /** [value, density] points of the curve. */
    density: [number, number][];
    points: number[];
  }[];
  note?: string;
}

/**
 * An estimation plot (Gardner-Altman): two groups' cases with each mean and
 * its 95% interval, then the difference between the means with its interval
 * on an axis of its own, whose zero sits level with the second group's mean.
 */
export interface EstimationChart {
  kind: 'estimation';
  title: string;
  /** The measure. */
  y_label: string;
  groups: { name: string; n?: number | null; mean: number; lo?: number | null; hi?: number | null; points: number[] }[];
  /** The first group's mean less the second's, from the test the analysis reads. */
  difference: { label: string; est: number; lo: number; hi: number };
  decimals: number;
  note?: string;
}

/**
 * A slope chart: each case's two values joined by a line, coloured by
 * whether it went up or down, with the two means and their intervals.
 */
export interface SlopeChart {
  kind: 'slope';
  title: string;
  y_label: string;
  /** The two measures, first then second. */
  labels: [string, string];
  /** [first, second] for each case drawn. */
  pairs: [number, number][];
  /** The centre of each measure, under "mean" whichever it is (see centre). */
  means: { mean: number; lo?: number | null; hi?: number | null }[];
  /** What the centres are: means (the default) or medians. */
  centre?: 'mean' | 'median';
  /** Cases higher, lower and the same on the second measure, from every case. */
  counts: { up: number; down: number; same: number };
  words?: Words;
  decimals: number;
  note?: string;
}

/**
 * The four standard checks of a linear model, drawn as four panels in one
 * picture: residuals against fitted, normal Q-Q, scale-location, and
 * residuals against leverage with Cook's distance contours.
 */
export interface ResidualsChart {
  kind: 'residuals';
  title: string;
  /** [fitted, residual, standardised residual, leverage, Cook's distance, normal quantile] for each case drawn. */
  points: [number, number, number, number, number, number][];
  /** Lowess lines over every case: residual and √|standardised residual| against fitted. */
  smooth: { fitted: [number, number][]; scale: [number, number][] };
  /** Cook's distance contours: [leverage, standardised residual] points, drawn at plus and minus. */
  contours: { cook: number; points: [number, number][] }[];
  n: number;
  summary: { beyond3: number; max_cook: number; max_leverage: number };
  note?: string;
}

/** A mediation model as a path diagram: X to M (a), M to Y (b) and X to Y directly (c′). */
export interface PathsChart {
  kind: 'paths';
  title: string;
  nodes: { x: string; m: string; y: string };
  paths: { name: string; from: 'x' | 'm'; to: 'm' | 'y'; b: number; lo: number; hi: number; p: number }[];
  total: { b: number; lo: number; hi: number; p: number };
  indirect: { b: number; lo: number; hi: number };
  decimals: number;
}

/** A measurement model: each factor with a line to each of its items, and how the factors go together. */
export interface FactorsChart {
  kind: 'factors';
  title: string;
  items: string[];
  /** std: the standardised loading. item: its place in items. */
  factors: { name: string; loads: { item: number; std: number; p: number | null }[] }[];
  /** Correlations between factors, by their places in factors. */
  links: { a: number; b: number; r: number; p: number | null }[];
  decimals: number;
}

/** A path model: what leads to what, with a standardised value on each arrow, and what goes together without one. */
export interface FlowChart {
  kind: 'flow';
  title: string;
  /** factor: measured by several questions, so drawn as an oval. r2: the share of it that what leads to it explains. */
  things: { name: string; factor: boolean; r2: number | null }[];
  /** By their places in things. */
  paths: { from: number; to: number; std: number; p: number | null }[];
  links: { a: number; b: number; r: number; p: number | null }[];
  decimals: number;
}

/** The commonest patterns of missing values: a row per pattern, a column per variable, a dark cell where a value is missing. */
export interface MissingnessChart {
  kind: 'missingness';
  title: string;
  variables: string[];
  patterns: { n: number; pct: number; missing: boolean[] }[];
  /** The % of cases missing each variable. */
  pct: number[];
  /** Patterns in all, shown or not. */
  total: number;
  n: number;
}

/** Small line charts stacked on one shared axis, such as a series taken apart into trend, season and remainder. */
export interface PanelsChart {
  kind: 'panels';
  title: string;
  x: string[];
  x_label?: string;
  panels: { name: string; y_label: string; series: { name: string; values: (number | null)[]; dashed?: boolean }[]; ref?: number }[];
}

/** Kaplan-Meier curves: steps with a band, censoring ticks, and the numbers at risk below. */
export interface SurvivalChart {
  kind: 'survival';
  title: string;
  x_label: string;
  y_label: string;
  groups: {
    name: string;
    /** [time, % surviving, band low, band high], from time zero; each holds until the next. */
    steps: [number, number, number, number][];
    /** [time, % surviving] for each censored time. */
    censored: [number, number][];
    /** Still at risk at each of times. */
    at_risk: number[];
  }[];
  /** Where the numbers at risk are counted; also the axis ticks. */
  times: number[];
  note?: string;
}

export interface TreeNode {
  /** The rule that led here from the box above; empty for the first box. */
  rule: string;
  n: number;
  pct: number;
  /** The predicted category, or the mean as written. */
  label: string;
  /** With categories: the share of this box's cases in its predicted category. */
  share?: number;
  children: TreeNode[];
}

/** A decision tree as boxes and splits, read from the top. */
export interface TreeChart {
  kind: 'tree';
  title: string;
  root: TreeNode;
  what: string;
  classify: boolean;
}

/** A scatterplot matrix: every pair of a few variables as a small scatter below the diagonal, its coefficient above. */
export interface SplomChart {
  kind: 'splom';
  title: string;
  variables: string[];
  /** One row of values per case drawn, in the order of variables. */
  rows: number[][];
  /** The coefficient for each pair, from the analysis's table. */
  r: (number | null)[][];
  symbol: string;
  note?: string;
}

/** Estimates, such as means, as dots with their 95% intervals as lines. */
export interface DotChart {
  kind: 'dots';
  title: string;
  /** The intervals are credible ones, from a Bayesian test, not confidence intervals. */
  credible?: boolean;
  x_label: string;
  /** lo and hi are null where no interval was worked out. letters: as on a bar chart, one row's own. */
  rows: { label: string; est: number; lo: number | null; hi: number | null; n?: number; letters?: string }[];
  /** Which comparisons the letters come from. */
  letters_note?: string;
  decimals: number;
  /** The figure the estimates are read against, such as the value a mean is tested against: a dashed line. */
  ref?: { value: number; label: string };
  /** The range the estimates are read against, such as an equivalence test's margin: shaded, and open at an end that is null. */
  band?: { lo: number | null; hi: number | null; label: string };
  /** The intervals' level when it is not 95, such as an equivalence test's 90. */
  level?: number;
}

/**
 * A crosstab as tiles: each column (a group) as wide as its share of the
 * cases, split into the share giving each row's answer within it.
 */
export interface MosaicChart {
  kind: 'mosaic';
  title: string;
  x_label: string;
  y_label: string;
  rows: string[];
  cols: string[];
  /** Each column's share of the cases, in %. */
  widths: number[];
  /** For each column, the % giving each row's answer within it. */
  heights: number[][];
  decimals: number;
}

/**
 * The words around a chart, from version 2 of the engine's description
 * (#78). All are optional: a chart from an older result has none of them,
 * and the engine writes the headline and description one family of analyses
 * at a time. The title stays the chart's plain label.
 */
export interface ChartWords {
  version?: number;
  /** The finding, as a title: "Women worried more than men about crime". */
  headline?: string;
  /** Who was counted: the file, its weight, selection, split and base. */
  subtitle?: string;
  /** The source, and the cases behind the chart when the analysis says. */
  footer?: { source: string; n?: number; n_label?: string };
  /** The text description, written by the engine from templates. */
  description?: string;
  /** The first and the last year of a chart whose figures are years, which have no comma. */
  years?: [number, number];
}

export type Chart = (BarChart | BoxChart | HistChart | HeatChart | LineChart | ScatterChart | SegmentsChart | ForestChart | DivergingChart | MosaicChart | DotChart | RainChart | EstimationChart | SlopeChart | ResidualsChart | PathsChart | SplomChart | TreeChart | SurvivalChart | PanelsChart | MissingnessChart | FactorsChart | FlowChart) & ChartWords;
