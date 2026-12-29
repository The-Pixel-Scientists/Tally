"""The same method in R, for someone whose team works in it. Like the Python
beside it (sketch.py) it is a short account and not the script that repeats
a result, and it says what it leaves out.

It is written from the person's choices alone, one maker for each analysis,
with the packages statisticians already use for it. With a survey weight on
it follows the sample's design (the survey package), which the short Python
cannot. ../../tests/reference/make_r_sketches.py runs every one in R and
holds what it prints to Tally's own figures."""

from __future__ import annotations

import re

from ..results import resting
from . import plain_code, within_words

MAKERS: dict = {}
strict = False                      # the tests turn this on: a maker that fails is then an error
SURVEY: set[str] = set()            # those whose lines follow the weight
PLAIN = re.compile(r"^[A-Za-z][A-Za-z0-9_.]*$")
RESERVED = {"if", "else", "repeat", "while", "function", "for", "next", "break", "TRUE", "FALSE", "NULL", "Inf", "NaN", "NA", "in", "T", "F"}


def maker(*ids: str, survey: bool = False):
    def keep(fn):
        for i in ids:
            MAKERS[i] = fn
            if survey:
                SURVEY.add(i)
        return fn
    return keep


def name(n: str) -> str:
    """A variable as R's code has it."""
    return n if PLAIN.match(n) and n not in RESERVED else f"`{n}`"


def value(v) -> str:
    """A code or a word as R's code has it."""
    v = v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else plain_code(v)
    if v is None:
        return "NA"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v).replace("inf", "Inf").replace("nan", "NA")
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def vector(vs) -> str:
    return "c(" + ", ".join(value(v) for v in vs) + ")"


class Lines:
    """What a maker writes with: the file, the choices, and R for each."""

    def __init__(self, ctx, slots: dict, options: dict):
        self.ctx, self.slots, self.o = ctx, slots, options
        self.weighted = bool(ctx is not None and ctx.weighted)
        self.out: list[str] = []
        self.packages: list[str] = []
        self.unsaid: list[str] = []

    def add(self, *lines: str) -> None:
        self.out += [line for line in lines if line]

    def use(self, package: str) -> None:
        if package not in self.packages:
            self.packages.append(package)

    def one(self, slot: str) -> str | None:
        return (self.slots.get(slot) or [None])[0]

    def new(self, wanted: str) -> str:
        """A name for a variable these lines make, which the file has not."""
        while wanted in self.ctx.vars:
            wanted += "_"
        return wanted

    def groups(self, *names: str) -> None:
        """Variables whose codes are groups and not amounts."""
        for n in names:
            order = self.ctx.worded.get(n)
            self.add(f"df${name(n)} <- factor(df${name(n)}{', levels = ' + vector(order) if order else ''})")
            if n in self.ctx.against:
                self.add(f"df${name(n)} <- relevel(df${name(n)}, ref = {value(str(plain_code(self.ctx.against[n])))})")

    def complete(self, *names: str) -> None:
        self.add(f"df <- df[complete.cases(df[{vector(names)}]), ]")

    def without_ones(self, v: str, by: str) -> str:
        """Where some group has one answer to v, which Tally leaves out as
        it says nothing of the spread, a file without it: its name in R."""
        n = self.ctx.frame([v, by], numeric=[v]).groupby(by).size()
        if not (n == 1).any():
            return "df"
        if self.weighted:
            self.unsaid.append("leaving out a group of one case")
            return "df"
        self.add(f"d <- na.omit(df[c({value(v)}, {value(by)})])", f"d <- droplevels(d[ave(d${name(v)}, d${name(by)}, FUN = length) > 1, ])  # a group of one says nothing of the spread")
        return "d"

    def design(self) -> None:
        """The sample's design, once the groups are made."""
        self.use("survey")
        c = self.ctx
        ids, strata = name(c.cluster) if c.cluster else "1", f", strata = ~{name(c.strata)}" if c.strata else ""
        self.add(f"design <- svydesign(ids = ~{ids}{strata}, weights = ~{name(c.weight)}, data = df{', nest = TRUE' if c.strata or c.cluster else ''})")
        if c.strata:
            self.out.insert(0, "options(survey.lonely.psu = \"adjust\")")

    def level(self, n: str, asked: str = "", first: bool = False) -> object:
        """The answer of n that counts as "yes": the one asked for, or the
        higher of its two (the first of them, for an analysis that takes that)."""
        levels = self.ctx.levels(n, self.ctx.frame([n])[n])
        for l in levels:
            if asked and str(asked).strip().lower() in (str(plain_code(l)).lower(), self.ctx.vlabel(n, l).lower()):
                return l
        return levels[0 if first else -1]


def opening(ctx, names: list[str]) -> list[str]:
    lines = ["# Download this file from Tally as CSV (codes, not labels), then:", 'df <- read.csv("your-file.csv", check.names = FALSE, na.strings = "")']
    kept = set(ctx.shared.get("codes_counted", ()))
    for n in dict.fromkeys(names):
        v, col = ctx.vars.get(n) or {}, f"df${name(n)}"
        if n in kept:
            lines.append(f"# {n}: its marked codes stay in, because the file's percentages are of everyone asked")
            continue
        if v.get("missing"):
            lines.append(f"{col}[{col} %in% {vector(v['missing'])}] <- NA  # its missing codes")
        if v.get("missing_range"):
            lo, hi = v["missing_range"]
            inside = " & ".join(x for x in (f"{col} >= {value(lo)}" if lo is not None else "", f"{col} <= {value(hi)}" if hi is not None else "") if x)
            lines.append(f"{col}[which({inside})] <- NA  # its missing range")
    if ctx.filter:
        lines.append(f"# Select cases first, which these lines do not do: {' '.join(str(ctx.filter).split())}")
    if ctx.within:
        lines.append(f"df <- df[df${name(ctx.within['var'])} %in% {value(ctx.within['value'])}, ]  # one group: {within_words(ctx)}")
    for n, k in (ctx.group or {}).items():
        lines.append(f"df <- df[df${name(n)} %in% {value(k)}, ]  # the first group; the file is split by {n}")
    if ctx.weight:
        w = f"df${name(ctx.weight)}"
        lines.append(f"df <- df[which({w} > 0), ]  # cases without a weight are left out")
        if ctx.counted:
            lines.append(f"df <- df[rep(seq_len(nrow(df)), {w}), ]  # each case as many times as its weight says")
    return lines


def write(proc, ctx, slots: dict, options: dict) -> str:
    """The lines for this result, or nothing where there are none yet."""
    make = MAKERS.get(proc.id)
    if make is None or ctx is None and proc.needs_file:
        return ""
    c = Lines(ctx, slots, options)
    if not proc.needs_file:                     # no data to open first
        return "" if make(c) is False else "\n".join([*(f"library({p})" for p in c.packages), "", *c.out]) + "\n"
    before = dict(ctx.shared)           # a maker reads the file for its answers, which must not change what the result says it rests on
    rests = resting.set(resting.get())
    try:
        if make(c) is False:
            return ""
    finally:
        resting.reset(rests)
        ctx.shared.clear()
        ctx.shared.update(before)
    chosen = list(dict.fromkeys(n for box in slots.values() for n in box))
    own = "\n".join(c.out)
    bare = re.sub(r"#.*", "", own)
    left = [n for n in chosen if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", bare)]
    unsaid = list(c.unsaid)
    if ctx.weighted and proc.weights == "survey":
        if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(ctx.weight)}(?![A-Za-z0-9_])", bare):
            unsaid.insert(0, f"the weight ({ctx.weight})" + (" and the sample's strata and clusters" if ctx.complex else ""))
        elif ctx.matched:
            unsaid.append("the population figures the weight was matched to")
    if left:
        unsaid.append(", ".join(left[:6]) + (f" and {len(left) - 6} more" if len(left) > 6 else ""))
    lines = [f"library({p})" for p in c.packages] + ([""] if c.packages else []) + opening(ctx, chosen) + c.out
    return "\n".join(lines) + "\n" + (f"\n# Not in these lines: {'; '.join(unsaid)}.\n" if unsaid else "")


def each(vs: list[str], body: list[str], v: str = "v") -> list[str]:
    """Lines for one variable, or a loop over several."""
    return [f"for ({v} in {vector(vs)}) {{", *(f"  {b}" for b in body), "}"]


def formula(left: str, right: list[str]) -> str:
    return f"{left} ~ {' + '.join(right) or '1'}"


# ---------------------------------------------------------------- describe

@maker("frequencies", survey=True)
def frequencies(c: Lines):
    vs = c.slots["vars"]
    if c.weighted:
        c.groups(*vs)
        c.design()
        c.add(*(f"print(svytotal(~{name(v)}, design, na.rm = TRUE)); print(100 * coef(svymean(~{name(v)}, design, na.rm = TRUE)))" for v in vs))
        if c.o.get("ci"):
            c.add(*(f"for (k in levels(df${name(v)})) print(100 * attr(svyciprop(as.formula(bquote(~I({name(v)} == .(k)))), design, df = degf(design), na.rm = TRUE), \"ci\"))  # made on the logit scale" for v in vs))
        return
    c.add(*each(vs, ["n <- table(df[[v]])", "print(cbind(n, percent = 100 * n / nrow(df), valid = 100 * prop.table(n)))",
                     *(["for (k in names(n)) print(100 * prop.test(n[[k]], sum(n), correct = FALSE)$conf.int)  # Wilson's intervals"] if c.o.get("ci") else [])]))


@maker("descriptives", survey=True)
def descriptives(c: Lines):
    vs = c.slots["vars"]
    if c.weighted:
        c.design()
        c.add(*(f"m <- svymean(~{name(v)}, design, na.rm = TRUE); print(m); print(confint(m, df = degf(design))); print(sqrt(coef(svyvar(~{name(v)}, design, na.rm = TRUE))))" for v in vs))
        return
    c.add(*each(vs, ["x <- na.omit(df[[v]])", "print(c(n = length(x), mean = mean(x), sd = sd(x), min = min(x), median = median(x), max = max(x)), digits = 7)", "print(t.test(x)$conf.int, digits = 7)"]))


@maker("explore")
def explore(c: Lines):
    c.add(*(f"print(aggregate({name(v)} ~ {name(c.one('by'))}, df, function(x) c(n = length(x), mean = mean(x), sd = sd(x), median = median(x), IQR = IQR(x, type = 6))), digits = 7)" if c.one("by") else
            f"x <- na.omit(df${name(v)}); print(c(n = length(x), mean = mean(x), sd = sd(x), median = median(x), IQR = IQR(x, type = 6)), digits = 7); print(shapiro.test(x))" for v in c.slots["vars"]))


@maker("crosstabs", survey=True)
def crosstabs(c: Lines):
    if c.slots.get("layer"):
        c.unsaid.append("the layer")
    pairs = [(r, k) for r in c.slots["rows"] for k in c.slots["cols"]]
    if c.weighted:
        c.groups(*dict.fromkeys(n for p in pairs for n in p))
        c.design()
        c.add(*(f"t <- svytable(~{name(r)} + {name(k)}, design); print(t); print(100 * prop.table(t, 2), digits = 6); print(svychisq(~{name(r)} + {name(k)}, design))" for r, k in pairs))
        return
    c.groups(*[n for n in dict.fromkeys(n for p in pairs for n in p) if n in c.ctx.worded])
    for r, k in pairs:
        c.add(f"t <- table(df${name(r)}, df${name(k)})", "print(addmargins(t)); print(100 * prop.table(t, 2), digits = 6)  # column percentages", "print(chisq.test(t, correct = FALSE))")


@maker("summary_table", survey=True)
def summary_table(c: Lines):
    from .describe import describe_numbers
    from .overview import as_number, by_median, runs_on
    by, p = c.one("by"), c.new("p")
    df = c.ctx.frame([*c.slots["vars"], *([by] if by else [])], drop=False)
    df = df.dropna(subset=[by]) if by else df
    numbers = {}
    for v in c.slots["vars"]:
        x = df[v].dropna()
        if v == by or c.ctx.vars[v]["type"] == "date" or not len(x):
            continue
        if as_number(c.ctx.vars[v], x.nunique(), c.o["ratings"]):
            x = x.to_numpy(dtype="float64")
            if not runs_on(x):
                numbers[v] = by_median(c.o["numbers"], describe_numbers(x, c.ctx.w(df[df[v].notna()]) if c.weighted else None))
        elif c.ctx.vars[v]["type"] == "number" or x.nunique() < 0.9 * len(x):
            numbers[v] = None
    c.groups(*([by] if by else []), *(v for v, middle in numbers.items() if middle is None))
    if c.weighted:
        c.design()
    if by and c.o["test"] != "none":
        c.add(f"{p} <- c()")
    here = f"~{name(by)}" if by else None
    for v, middle in numbers.items():
        x = name(v)
        if c.weighted:
            what = "svyquantile, quantiles = c(0.25, 0.5, 0.75)" if middle else "svymean"
            fn, more = what.split(",")[0], "".join("," + p for p in what.split(",", 1)[1:])
            c.add(f"print(svyby(~{x}, {here}, design, {fn}{more}, na.rm = TRUE, keep.var = FALSE), digits = 6)" if by else f"print({fn}(~{x}, design{more}, na.rm = TRUE), digits = 6)")
        elif middle is None:
            c.add(f"t <- table(df${x}{', df$' + name(by) if by else ''}); print(t); print(100 * prop.table(t{', 2' if by else ''}), digits = 4)")
        else:
            f = "quantile(x, c(0.25, 0.5, 0.75), type = 6)" if middle else "c(mean = mean(x), sd = sd(x))"
            c.add(f"print(aggregate({x} ~ {name(by)}, df, function(x) {f}), digits = 6)" if by else f"x <- na.omit(df${x}); print({f}, digits = 6)")
        if by and c.o["test"] != "none" and not (c.weighted and middle):
            if c.weighted:
                test = f"svychisq(~{x} + {name(by)}, design)$p.value" if middle is None else f"regTermTest(svyglm({x} ~ {name(by)}, design), ~{name(by)})$p"
            elif middle is None:
                test = "chisq.test(t, correct = FALSE)$p.value"
                if df[v].nunique() == 2 and df[by].nunique() == 2:
                    test = "if (any(chisq.test(t, correct = FALSE)$expected < 5)) fisher.test(t)$p.value else " + test
            else:
                test = f"kruskal.test({x} ~ {name(by)}, df)$p.value" if middle else f"summary(aov({x} ~ {name(by)}, df))[[1]][1, 5]"
            c.add(f"{p}[{value(v)}] <- {test}")
    if by and c.o["test"] != "none":
        c.add(f"print(p.adjust({p}, \"holm\"), digits = 7)" if c.o["test"] == "holm" else f"print({p}, digits = 7)")


@maker("multiple_response")
def multiple_response(c: Lines):
    counted, vs = str(c.o["counted"]).strip(), c.slots["vars"]
    if c.o["kind"] != "dichotomy" or c.one("by") or any(c.ctx.vars[v]["type"] != "number" for v in vs):
        return False
    yes = counted or "1"
    if not re.fullmatch(r"-?\d+(\.\d+)?", yes):
        return False
    left_out = next((s["vars"] for s in c.ctx.meta.get("sets") or [] if set(vs) < set(s.get("vars") or [])), None)
    c.add(f"m <- df[{vector(vs)}] == {yes}", *([f"asked <- df[{vector(left_out)}] == {yes}  # with the answers left out here"] if left_out else []), f"m <- m[rowSums({'asked' if left_out else 'm'}, na.rm = TRUE) > 0, ]", "n <- colSums(m, na.rm = TRUE)", "print(cbind(n, percent_of_responses = 100 * n / sum(n), percent_of_cases = 100 * n / nrow(m)))")


@maker("tables", survey=True)
def tables(c: Lines):
    rows, cols, m, some = c.slots["rows"], c.slots["cols"], c.one("summary"), c.o["stats"] or ["count"]
    said = [s for s in ("mean", "median", "sd", "min", "max", "sum") if s in some] if m else []
    if m and not said and "validn" not in some:
        said = ["mean"]
    if c.ctx.shared.get("codes_counted") or c.weighted and (set(said) - {"mean"} or "validn" in some and m):
        return False
    c.groups(*dict.fromkeys(rows + cols))
    if c.weighted:
        c.design()

    def of_measure(by: str) -> str:
        if c.weighted:
            return f"print(svyby(~{name(m)}, ~{by}, design, svymean, na.rm = TRUE), digits = 7)"
        return f"print(aggregate({name(m)} ~ {by}, df, function(x) c({', '.join([f'{s} = {s}(x)' for s in said] + ['n = length(x)'])})), digits = 7)"

    for k in cols or [None]:
        for r in rows:
            by = f"{name(r)} + {name(k)}" if k else name(r)
            if set(some) & {"count", "colpct", "rowpct"} or not m:
                c.add(f"t <- {f'svytable(~{by}, design)' if c.weighted else 'table(' + ', '.join(f'df${name(x)}' for x in (r, k) if x) + ')'}; print(addmargins(t), digits = 7)",
                      f"print(100 * prop.table(t{', 2' if k else ''}), digits = 7){'  # column percentages' if k else ''}" if "colpct" in some else "",
                      "print(100 * prop.table(t, 1), digits = 7)  # row percentages" if k and "rowpct" in some else "",
                      "print(100 * prop.table(rowSums(t)), digits = 7)  # the total's column" if k and "colpct" in some else "")
            if m:
                c.add(of_measure(by))
    if m and cols:
        c.add("# the totals", *(of_measure(name(x)) for x in dict.fromkeys(rows + cols)))
    if c.o.get("letters", "none") != "none":
        c.unsaid.append("the letters")
    if c.o.get("hide"):
        c.unsaid.append("hiding small counts")
    return None


@maker("question_grid")
def question_grid(c: Lines):
    c.add(*each(c.slots["vars"], ["n <- table(df[[v]])", "cat(v, \"\\n\"); print(100 * prop.table(n), digits = 5); print(mean(df[[v]], na.rm = TRUE), digits = 7)"]))
    if c.o.get("places"):
        c.unsaid.append("the test of whether people agree on the order")
    if any(c.ctx.vars[v]["type"] != "number" for v in c.slots["vars"]):
        return False


@maker("how_many_at_a_time")
def how_many_at_a_time(c: Lines):
    import pandas as pd

    from .stock import EVERY, dates_of, spaced

    start, stop, by = c.one("start"), c.one("end"), c.one("by")
    began, ended = dates_of(c.ctx, start, stop)[1:3]
    every, last = spaced(began, ended, c.o["every"])
    periods = pd.period_range(began.min().to_period(EVERY[every]), last.to_period(EVERY[every]), freq=EVERY[every])
    c.add(f"began <- as.Date(df${name(start)})", f"ended <- as.Date(df${name(stop)})" if stop else "ended <- as.Date(rep(NA, nrow(df)))",
          "keep <- !is.na(began) & !(!is.na(ended) & ended < began)", "at <- function(day, who) sum(who & began <= day & (is.na(ended) | ended > day), na.rm = TRUE)",
          f"ends <- pmin(seq(as.Date({value((periods[0].end_time + pd.Timedelta(days=1)).strftime('%Y-%m-%d'))}), by = {value(every)}, length.out = {len(periods)}) - 1, as.Date({value(last.strftime('%Y-%m-%d'))}))",
          "print(data.frame(day = ends, there = sapply(seq_along(ends), function(i) at(ends[i], keep))))")
    if every == "year" and stop:
        c.add("there <- sapply(seq_along(ends), function(i) at(ends[i], keep)); went <- sapply(format(ends, \"%Y\"), function(y) sum(keep & format(ended, \"%Y\") %in% y & ended <= max(ends)))",
              "print(100 * went / ((c(0, head(there, -1)) + there) / 2), digits = 7)  # turnover")
    if by:
        c.add(f"for (g in sort(unique(df${name(by)}))) print(sapply(seq_along(ends), function(i) at(ends[i], keep & df${name(by)} %in% g)))")


@maker("case_list")
def case_list(c: Lines):
    from .listing import the_yeses

    only, sort, names = c.one("only"), c.one("sort"), list(dict.fromkeys(c.slots["vars"]))
    if only:
        c.add(f"df <- df[df${name(only)} %in% {vector(sorted(the_yeses(c.ctx, only, c.ctx.frame([only], drop=False)[only], c.o['say'])[0], key=str))}, ]")
    if sort:
        c.add(f"df <- df[order(df${name(sort)}{'' if c.o['order'] == 'up' else ', decreasing = TRUE'}), ]")
        if c.ctx.var(sort)["type"] == "text":
            c.unsaid.append("Room 2 going before Room 10")
    c.add(f"print(head(df[{vector(names)}], {int(c.o['most'])}))")


@maker("yes_share", survey=True)
def yes_share(c: Lines):
    from .standard import said_yes

    by, made, said = c.one("by"), c.new("yes"), said_yes(c.ctx, c.slots["vars"])[0]
    if by:
        c.groups(by)
        if len(c.slots["vars"]) > 1:
            c.unsaid.append("Holm's correction of p for the number of questions")
    if c.weighted:
        c.design()
    for v in dict.fromkeys(c.slots["vars"]):
        d = said[v]
        if not len(d):
            continue
        yes, given = vector(sorted(d.loc[d["yes"], v].unique(), key=str)), vector(sorted(d[v].unique(), key=str))
        if c.weighted:
            c.add(f"d <- subset(update(design, {made} = {name(v)} %in% {yes}), {name(v)} %in% {given}); p <- svyciprop(~{made}, d, df = degf(d)); print(p, digits = 7); print(attr(p, \"ci\"), digits = 7)")
            if by:
                c.add(f"print(svyby(~{made}, ~{name(by)}, d, svymean), digits = 7); print(svychisq(~{made} + {name(by)}, d))")
            continue
        c.add(f"d <- df[df${name(v)} %in% {given}, ]; yes <- d${name(v)} %in% {yes}", "print(c(yes = sum(yes), n = length(yes))); print(prop.test(sum(yes), length(yes), correct = FALSE)[c(\"estimate\", \"conf.int\")])  # Wilson's interval")
        if by:
            c.add(f"t <- table(yes, d${name(by)}); print(100 * prop.table(t, 2), digits = 7); print(chisq.test(t, correct = FALSE)$p.value)")


@maker("means", survey=True)
def means(c: Lines):
    by = c.slots["by"]
    c.groups(*by)
    if c.weighted:
        c.design()
        c.add(*(f"print(svyby(~{name(v)}, ~{' + '.join(name(b) for b in by)}, design, {how}, na.rm = TRUE), digits = 7)" for v in c.slots["vars"] for how in ("svymean", *(["svytotal"] if c.o.get("total") else []))))
        return
    for v in c.slots["vars"]:
        c.add(f"print(aggregate({name(v)} ~ {' + '.join(name(b) for b in by)}, df, function(x) c(n = length(x), {'total = sum(x), ' if c.o.get('total') else ''}mean = mean(x), sd = sd(x))), digits = 7)")
        if c.o.get("anova") and len(by) == 1:
            c.add(f"print(summary(aov({name(v)} ~ {name(by[0])}, df)))")


# ---------------------------------------------------------------- compare

@maker("ttest_one", survey=True)
def ttest_one(c: Lines):
    at = value(c.o["value"])
    if c.weighted:
        c.design()
        c.add(*(f"print(svyttest(I({name(v)} - {at}) ~ 0, subset(design, !is.na({name(v)}))))" for v in c.slots["vars"]))
        return
    c.add(*each(c.slots["vars"], [f"print(t.test(df[[v]], mu = {at}))"]))


def _two(c: Lines, by: str) -> list | None:
    """The two groups compared, first the one Tally puts first."""
    levels = c.ctx.levels(by, c.ctx.frame([by])[by])
    asked = [str(c.o.get(k) or "").strip() for k in ("group1", "group2")]
    if all(asked):
        return [c.level(by, a) for a in asked]
    return levels if len(levels) == 2 else None


@maker("ttest_independent", survey=True)
def ttest_independent(c: Lines):
    by = c.one("by")
    two = _two(c, by)
    if two is None:
        return False
    c.add(f"df <- df[df${name(by)} %in% {vector(two)}, ]", f"df${name(by)} <- factor(df${name(by)}, levels = {vector(two)})")
    if c.weighted:
        c.design()
        c.add(*(f"print(svyttest({name(v)} ~ {name(by)}, design))" for v in c.slots["vars"]))
        return
    for v in c.slots["vars"]:
        f = f"{name(v)} ~ {name(by)}"
        c.add(f"print(t.test({f}, df))  # Welch's, which does not need equal spread", f"print(t.test({f}, df, var.equal = TRUE))  # Student's")


@maker("ttest_paired", survey=True)
def ttest_paired(c: Lines):
    pairs = list(zip(c.slots["first"], c.slots["second"]))
    if c.weighted:
        c.design()
        c.add(*(f"print(svyttest(I({name(a)} - {name(b)}) ~ 0, subset(design, !is.na({name(a)} - {name(b)}))))" for a, b in pairs))
        return
    c.add(*(f"print(t.test(df${name(a)}, df${name(b)}, paired = TRUE))" for a, b in pairs))


@maker("anova_oneway", survey=True)
def anova_oneway(c: Lines):
    by, post = c.one("by"), c.o["posthoc"]
    c.groups(by)
    if post == "auto":
        c.unsaid.append("the comparisons of pairs of groups")
    if c.weighted:
        for v in c.slots["vars"]:
            c.without_ones(v, by)
        c.design()
        c.add(*(f"model <- svyglm({name(v)} ~ {name(by)}, design); print(regTermTest(model, ~{name(by)})); print(summary(model))" for v in c.slots["vars"]))
        return
    for v in c.slots["vars"]:
        d, f = c.without_ones(v, by), f"{name(v)} ~ {name(by)}"
        c.add(f"model <- aov({f}, {d})", "print(summary(model))", f"print(oneway.test({f}, {d}))  # Welch's")
        if post == "tukey":
            c.add("print(TukeyHSD(model))")
        elif post == "games_howell":
            c.use("rstatix")
            c.add(f"print(as.data.frame(games_howell_test({d}, {f})))")
        elif post == "bonferroni":
            c.add(f"print(pairwise.t.test({d}${name(v)}, {d}${name(by)}, p.adjust.method = \"bonferroni\"))")


@maker("anova_factorial")
def anova_factorial(c: Lines):
    fs, blocks = c.slots["factors"], c.slots.get("blocks") or []
    c.groups(*fs, *blocks)
    c.use("car")
    joined = (" * " if c.o.get("interactions") else " + ").join(name(f) for f in fs)
    c.add("options(contrasts = c(\"contr.sum\", \"contr.poly\"))  # what a type III test needs", f"model <- lm({name(c.one('dependent'))} ~ {' + '.join([*(name(v) for v in c.slots['covariates']), *(name(x) for x in blocks), joined])}, df)", "print(Anova(model, type = 3))")


@maker("anova_repeated")
def anova_repeated(c: Lines):
    if c.one("between"):
        return False
    c.use("car")
    ms = c.slots["measures"]
    c.complete(*ms)
    c.add(f"wide <- as.matrix(df[{vector(ms)}])", "time <- data.frame(time = factor(seq_len(ncol(wide))))", "options(contrasts = c(\"contr.sum\", \"contr.poly\"))",
          "print(summary(Anova(lm(wide ~ 1), idata = time, idesign = ~time, type = 3), multivariate = FALSE))")


@maker("manova")
def manova(c: Lines):
    fs = c.slots["factors"]
    c.groups(*fs)
    if len(fs) > 1:
        return False
    c.add(f"model <- manova(cbind({', '.join(name(d) for d in c.slots['dependents'])}) ~ {' + '.join([*(name(v) for v in c.slots['covariates']), name(fs[0])])}, df)",
          "for (test in c(\"Pillai\", \"Wilks\", \"Hotelling-Lawley\", \"Roy\")) print(summary(model, test = test))")


# ---------------------------------------------------------------- relate

@maker("correlations", survey=True)
def correlations(c: Lines):
    vs, method = c.slots["vars"], c.o.get("method") or "pearson"
    if c.o.get("missing") == "listwise":
        c.complete(*vs)
    if c.weighted:
        if method != "pearson":
            return False
        c.design()
        c.unsaid.append("their p values")
        for i, a in enumerate(vs):      # each pair has its own cases, unless the file was cut to the complete ones above
            c.add(*(f"print(cov2cor(as.matrix(svyvar(~{name(a)} + {name(b)}, subset(design, !is.na({name(a)}) & !is.na({name(b)})))))[1, 2], digits = 7)  # {a} and {b}" for b in vs[i + 1:]))
        return
    c.add(f"pairs <- combn({vector(vs)}, 2)",
          f"for (i in seq_len(ncol(pairs))) print(cor.test(df[[pairs[1, i]]], df[[pairs[2, i]]], method = \"{method}\"{', exact = FALSE' if method != 'pearson' else ''}), digits = 7)")


@maker("partial_correlation")
def partial_correlation(c: Lines):
    vs, allow = c.slots["vars"], c.slots["controls"]
    c.complete(*vs, *allow)
    c.add(f"left <- sapply({vector(vs)}, function(v) resid(lm(reformulate({vector(allow)}, v), df)))  # each with the others' part taken out",
          "r <- cor(left); print(r, digits = 7)", f"d <- nrow(df) - 2 - {len(allow)}", "print(2 * pt(-abs(r * sqrt(d / (1 - r^2))), d), digits = 5)")


# ---------------------------------------------------------------- predict

def predictors(c: Lines) -> list[str]:
    return [name(v) for v in c.slots.get("covariates", [])] + [name(f) for f in c.slots.get("factors", [])] + ([":".join(name(v) for v in two)] if len(two := c.slots.get("together") or []) == 2 else [])


def fitted_model(c: Lines, y: str, family: str | None, more: list[str], ratio: str = "", robust: bool = False) -> bool | None:
    """lm, glm or svyglm, with a cluster for the standard errors where one was chosen."""
    cluster, fixed = c.one("cluster"), c.slots.get("fixed") or []
    c.groups(*c.slots["factors"], *fixed)
    f = formula(y, predictors(c) + [name(x) for x in fixed])
    ends = "confint.default(model)" if family and not c.weighted else "confint(model)"
    if c.weighted:
        if cluster:
            return False
        c.design()
        c.add(f"model <- svyglm({f}, design{', family = ' + family if family else ''})", "print(summary(model))")
    else:
        if cluster:
            c.complete(*c.slots["dependent"], *c.slots["covariates"], *c.slots["factors"], *fixed, cluster)
        c.add(f"model <- {'glm' if family else 'lm'}({f}, df{', family = ' + family if family else ''}{more[0] if more else ''})", "print(summary(model))")
        if cluster:
            if family and "Gamma" in family:
                c.unsaid.append("the small-sample part of the clustered standard errors")
            c.add(f"errors <- vcovCL(model, cluster = df${name(cluster)}, type = \"HC1\")  # these allow for the clusters")
        elif robust:
            c.add("errors <- vcovHC(model, type = \"HC3\")  # these allow for an uneven spread")
        if cluster or robust:
            c.use("lmtest")
            c.use("sandwich")
            by = f", df = length(unique(df${name(cluster)})) - 1" if cluster and not family else ""
            c.add(f"print(coeftest(model, vcov = errors{by}))")
            ends = f"coefci(model, vcov = errors{by})"
    if ratio:
        c.add(f"print(exp(cbind({ratio} = coef(model), {ends})))")
    else:
        c.add(f"print({ends})")
    return None


@maker("regression_linear", survey=True)
def regression_linear(c: Lines):
    robust = bool(c.o.get("robust")) and not c.weighted and not c.one("cluster") and not c.slots.get("fixed")
    return fitted_model(c, name(c.one("dependent")), None, [], robust=robust)


@maker("regression_logistic", survey=True)
def regression_logistic(c: Lines):
    y = c.one("dependent")
    yes = c.new("yes")
    c.add(f"df${yes} <- as.integer(df${name(y)} == {value(c.level(y, c.o.get('event') or ''))})")
    return fitted_model(c, yes, "quasibinomial" if c.weighted else "binomial", [], "odds_ratio")


@maker("glm", survey=True)
def glm(c: Lines):
    fam, y, exposure = c.o["family"], name(c.one("dependent")), c.one("exposure")
    offset = f", offset = log({name(exposure)})" if exposure else ""
    if fam == "negbin":
        if c.weighted or c.one("cluster"):
            return False
        c.use("MASS")
        c.groups(*c.slots["factors"], *(c.slots.get("fixed") or []))
        f = formula(y, predictors(c) + [name(x) for x in c.slots.get("fixed") or []] + ([f"offset(log({name(exposure)}))"] if exposure else []))
        c.add(f"model <- glm.nb({f}, df)", "print(summary(model))", "print(exp(cbind(rate_ratio = coef(model), confint.default(model))))")
        return None
    if exposure and c.weighted:
        return False
    family = {"poisson": "quasipoisson" if c.weighted else "poisson", "gamma": "Gamma(link = \"log\")", "logit": "quasibinomial" if c.weighted else "binomial",
              "probit": "quasibinomial(link = \"probit\")" if c.weighted else "binomial(link = \"probit\")", "gaussian": "gaussian"}[fam]
    return fitted_model(c, y, family, [offset], {"poisson": "rate_ratio", "gamma": "ratio", "logit": "odds_ratio"}.get(fam, ""))


@maker("regression_multinomial")
def regression_multinomial(c: Lines):
    y = c.one("dependent")
    c.use("nnet")
    c.groups(y, *c.slots["factors"])
    if str(c.o.get("reference") or "").strip():
        c.add(f"df${name(y)} <- relevel(df${name(y)}, ref = {value(str(plain_code(c.level(y, c.o['reference']))))})")
    c.add(f"model <- multinom({formula(name(y), predictors(c))}, df, trace = FALSE, reltol = 1e-12, maxit = 1000)", "print(summary(model), digits = 6)", "print(exp(coef(model)), digits = 6)  # relative risk ratios")


@maker("regression_ordinal")
def regression_ordinal(c: Lines):
    y = c.one("dependent")
    c.use("ordinal")
    c.groups(y, *c.slots["factors"])
    c.add(f"model <- clm({formula(name(y), predictors(c))}, data = df, link = \"{c.o['link']}\")", "print(summary(model))", "" if c.o["link"] == "probit" else "print(exp(coef(model)))")


@maker("mixed")
def mixed(c: Lines):
    y, slope, fam = c.one("dependent"), c.one("slope"), c.o["family"]
    var = c.ctx.vars[y]
    if fam == "auto":
        fam = "logit" if var["measure"] == "nominal" or var["type"] != "number" else "gaussian"
    c.groups(*c.slots["factors"])
    left = name(y)
    if fam == "logit":
        left = c.new("yes")
        c.add(f"df${left} <- as.integer(df${name(y)} == {value(c.level(y, c.o.get('event') or ''))})")
    f = formula(left, predictors(c) + [f"({name(slope) if slope else 1} | {name(c.one('cluster'))})"])
    if fam == "negbin":
        c.use("glmmTMB")
        c.add(f"model <- glmmTMB({f}, df, family = nbinom2)")
    else:
        c.use("lmerTest" if fam == "gaussian" else "lme4")          # lme4 with degrees of freedom and p values
        c.add(f"model <- lmer({f}, df, REML = {'TRUE' if c.o['reml'] else 'FALSE'})" if fam == "gaussian" else
              f"model <- glmer({f}, df, family = {'binomial' if fam == 'logit' else 'poisson'}{'' if slope else ', nAGQ = 25'})")
    c.add("print(summary(model))", "" if fam == "gaussian" else f"print(exp({'fixef(model)$cond' if fam == 'negbin' else 'fixef(model)'}))  # {'odds' if fam == 'logit' else 'rate'} ratios")


@maker("gee")
def gee(c: Lines):
    fam, cluster = c.o["family"], name(c.one("cluster"))
    c.use("geepack")
    at = c.new("cluster_number")
    c.groups(*c.slots["factors"])
    c.complete(*c.slots["dependent"], *c.slots["covariates"], *c.slots["factors"], c.one("cluster"))
    c.add(f"df <- df[order(df${cluster}), ]", f"df${at} <- as.integer(factor(df${cluster}))",
          f"model <- geeglm({formula(name(c.one('dependent')), predictors(c))}, data = df, id = {at}, family = {dict(gaussian='gaussian', logit='binomial', poisson='poisson')[fam]}, corstr = \"{c.o['structure']}\")",
          "print(summary(model))", "# Tally's standard errors allow for how few clusters there are (Mancl and DeRouen), so they are a little larger", "" if c.o["structure"] == "independence" else "# geepack estimates the correlation a little differently, so its last digits can differ")


# ---------------------------------------------------------------- without assumptions of spread

@maker("chisquare_gof")
def chisquare_gof(c: Lines):
    given = [x for x in re.split(r"[,;\s]+", str(c.o.get("expected") or "").strip()) if x]
    c.add(*each(c.slots["vars"], ["n <- table(df[[v]])", f"print(chisq.test(n{', p = c(' + ', '.join(given) + '), rescale.p = TRUE' if given else ''}))"]))


@maker("binomial_test")
def binomial_test(c: Lines):
    for v in c.slots["vars"]:
        c.add(f"yes <- na.omit(df${name(v)}) == {value(c.level(v, c.o.get('category') or '', first=True))}", f"print(binom.test(sum(yes), length(yes), p = {value(c.o['proportion'])}))",
              "print(prop.test(sum(yes), length(yes), correct = FALSE)$conf.int)  # Wilson's interval")


@maker("normality")
def normality(c: Lines):
    c.add(*each(c.slots["vars"], ["print(shapiro.test(df[[v]]))"]))


@maker("mann_whitney")
def mann_whitney(c: Lines):
    by = c.one("by")
    two = _two(c, by)
    if two is None:
        return False
    c.add(f"df <- df[df${name(by)} %in% {vector(two)}, ]", f"df${name(by)} <- factor(df${name(by)}, levels = {vector(two)})")
    c.add(*(f"print(wilcox.test({name(v)} ~ {name(by)}, df, exact = FALSE, correct = FALSE))" for v in c.slots["vars"]))


@maker("kruskal_wallis")
def kruskal_wallis(c: Lines):
    c.add(*(f"print(kruskal.test({name(v)} ~ factor({name(c.one('by'))}), df))" for v in c.slots["vars"]))


@maker("median_test")
def median_test(c: Lines):
    by = name(c.one("by"))
    for v in c.slots["vars"]:
        c.add(f"d <- na.omit(df[c({value(v)}, {value(c.one('by'))})])", f"print(chisq.test(table(d${name(v)} > median(d${name(v)}), d${by}), correct = FALSE))")


@maker("wilcoxon")
def wilcoxon(c: Lines):
    c.add(*(f"print(wilcox.test(df${name(a)}, df${name(b)}, paired = TRUE, exact = FALSE, correct = FALSE))" for a, b in zip(c.slots["first"], c.slots["second"])))


@maker("friedman")
def friedman(c: Lines):
    c.add(f"print(friedman.test(as.matrix(na.omit(df[{vector(c.slots['measures'])}]))))")


@maker("cochran_q")
def cochran_q(c: Lines):
    vs = c.slots["measures"]
    c.add(f"m <- as.matrix(na.omit(df[{vector(vs)}])) == {value(c.level(vs[0]))}", "k <- ncol(m); rows <- rowSums(m); columns <- colSums(m)",
          "Q <- (k - 1) * (k * sum(columns^2) - sum(columns)^2) / (k * sum(rows) - sum(rows^2))", "print(c(Q = Q, df = k - 1, p = pchisq(Q, k - 1, lower.tail = FALSE)), digits = 7)")


@maker("mcnemar")
def mcnemar(c: Lines):
    for a, b in zip(c.slots["first"], c.slots["second"]):
        c.add(f"t <- table(df${name(a)}, df${name(b)}); print(t)", "print(mcnemar.test(t))", "print(binom.test(t[1, 2], t[1, 2] + t[2, 1]))  # the exact test")


# ---------------------------------------------------------------- Bayes

@maker("bayes_ttest_one", "bayes_ttest_paired", "bayes_ttest_independent")
def bayes_ttest(c: Lines):
    if c.o["side"] != "either":
        return False
    c.use("BayesFactor")
    r = f"\"{c.o['prior']}\""
    if "first" in c.slots:
        c.complete(*c.slots["first"], *c.slots["second"])
        c.add(*(f"print(ttestBF(df${name(a)}, df${name(b)}, paired = TRUE, rscale = {r}))" for a, b in zip(c.slots["first"], c.slots["second"])))
    elif c.one("by"):
        by = c.one("by")
        two = _two(c, by)
        if two is None:
            return False
        for v in c.slots["vars"]:
            c.add(f"d <- na.omit(df[c({value(v)}, {value(by)})])", f"print(ttestBF(d${name(v)}[d${name(by)} == {value(two[0])}], d${name(v)}[d${name(by)} == {value(two[1])}], rscale = {r}))")
    else:
        c.add(*each(c.slots["vars"], [f"print(ttestBF(as.numeric(na.omit(df[[v]])), mu = {value(c.o['value'])}, rscale = {r}))"]))
    return None


# ---------------------------------------------------------------- scales and groups

@maker("reliability")
def reliability(c: Lines):
    items = c.slots["items"]
    turned = [x for x in re.split(r"[,\s]+", str(c.o.get("reverse") or "").strip()) if x in items]
    c.use("psych")
    c.complete(*items)
    c.add(f"items <- df[{vector(items)}]", *(f"items${name(v)} <- min(items${name(v)}) + max(items${name(v)}) - items${name(v)}  # worded the other way round" for v in turned),
          "print(alpha(items), digits = 4)")


@maker("rates")
def rates(c: Lines):
    from .rate import _per, apart_by, once_each

    e, n, by, within = (c.one(s) for s in ("events", "base", "by", "within"))
    c.complete(*(v for v in (e, n, by, within) if v))
    df = c.ctx.frame([v for v in (e, n, by, within) if v])
    once = c.o["kind"] == "once" or c.o["kind"] == "auto" and once_each(c.ctx, n, df[e].to_numpy(dtype="float64"), df[n].to_numpy(dtype="float64"))
    exact = "prop.test(e, n, correct = FALSE)" if once else "poisson.test(e, n)"
    if not by:
        per = int(c.o["per"]) if c.o["per"] != "auto" else _per([df[e].sum() / df[n].sum()], once)
        c.add(f"e <- sum(df${name(e)}); n <- sum(df${name(n)})", f"print({per} * c(rate = e / n, {exact}$conf.int), digits = 7)")
        return None
    sums = df.groupby(by, observed=True)[[e, n]].sum()
    if within:
        phi, _ = apart_by(df[e].to_numpy(dtype="float64"), df[n].to_numpy(dtype="float64"), [((df[by] == a) & (df[within] == b)).to_numpy() for a in df[by].unique() for b in df[within].unique()], once)
        if once or phi > 1:             # epiR has it for counts out of a population alone
            return False
        c.use("epiR")
        c.add(f"e <- tapply(df${name(e)}, list(df${name(by)}, df${name(within)}), sum); n <- tapply(df${name(n)}, list(df${name(by)}, df${name(within)}), sum)",
              f"same <- epi.directadj(e, n, matrix(colSums(n), 1, dimnames = list(\"\", colnames(n))), units = {int(c.o['per']) if c.o['per'] != 'auto' else _per(list(sums[e] / sums[n]), once)})",
              "print(same$crude.strata, digits = 7); print(same$adj.strata, digits = 7)")
        return None
    per = int(c.o["per"]) if c.o["per"] != "auto" else _per(list(sums[e] / sums[n]), once)
    c.add(f"t <- aggregate(df[{vector([e, n])}], list(group = df${name(by)}), sum); names(t) <- c(\"group\", \"events\", \"base\")", f"t$rate <- {per} * t$events / t$base; print(t)")
    if once:
        c.add("print(suppressWarnings(chisq.test(cbind(t$events, t$base - t$events), correct = FALSE)))", *(["print(fisher.test(cbind(t$events, t$base - t$events)))"] if df[by].nunique() == 2 else []))
    elif df[by].nunique() == 2:
        c.add("print(poisson.test(t$events, t$base))")
    else:
        c.add("print(chisq.test(t$events, p = t$base / sum(t$base)))")
    levels = c.ctx.levels(by, df[by])
    phi, _ = apart_by(df[e].to_numpy(dtype="float64"), df[n].to_numpy(dtype="float64"), [(df[by] == l).to_numpy() for l in levels], once)
    if phi == 1:
        c.add(f"print({per} * t(mapply(function(e, n) {exact}$conf.int, t$events, t$base)), digits = 7)  # the interval of each")
    first = c.ctx.against.get(by, levels[0])
    c.add(f"df$group <- relevel(factor(df${name(by)}), ref = \"{plain_code(first)}\")")
    if once:
        c.add(f"m <- glm(cbind(df${name(e)}, df${name(n)} - df${name(e)}) ~ group, data = df, family = {'quasi' if phi > 1 else ''}binomial(link = \"log\"), start = c(log(sum(df${name(e)}) / sum(df${name(n)})), rep(0, nlevels(df$group) - 1)))")
    else:
        c.add(f"m <- glm(df${name(e)} ~ group + offset(log(df${name(n)})), data = df, family = {'quasi' if phi > 1 else ''}poisson)")
    c.add("print(summary(m)$coefficients)", "half <- " + ("qt(0.975, df.residual(m))" if phi > 1 else "qnorm(0.975)") + " * summary(m)$coefficients[, 2]",
          "print(exp(cbind(ratio = coef(m), from = coef(m) - half, to = coef(m) + half))[-1, , drop = FALSE], digits = 7)")
    return None


@maker("agreement")
def agreement(c: Lines):
    from .agree import _answers, as_numbers

    vs = c.slots["raters"]
    c.complete(*vs)
    if as_numbers(c.ctx, vs, c.o):
        c.use("psych")
        c.add(f"print(ICC(df[{vector(vs)}], lmer = FALSE)$results, digits = 7)  # ICC(A,1) is ICC2 here, and ICC(C,1) is ICC3")
        if len(vs) == 2:
            c.add(f"gap <- df${name(vs[0])} - df${name(vs[1])}", "print(t.test(gap))", "print(mean(gap) + c(lower = -1, upper = 1) * qnorm(0.975) * sd(gap))  # the limits of agreement")
        return None
    _, _, ordered, held, another = _answers(c.ctx, vs, c.ctx.frame(vs, drop=False))
    if another:                         # one answer written in two ways, which these lines would take for two
        return False
    c.add(f"answers <- {vector(held)}")
    if len(vs) == 2:
        c.use("vcd")
        c.add(f"t <- table(factor(df${name(vs[0])}, answers), factor(df${name(vs[1])}, answers)); print(t)", "k <- Kappa(t, weights = \"Equal-Spacing\"); print(k); print(confint(k))")
        if ordered:
            c.add("k <- Kappa(t, weights = \"Fleiss-Cohen\"); print(k); print(confint(k))")
    else:                               # Fleiss' kappa, which is a line or two and needs no package
        c.add(f"n <- t(apply(df[{vector(vs)}], 1, function(x) table(factor(x, answers))))", "r <- sum(n[1, ])",
              "same <- mean((rowSums(n^2) - r) / (r * (r - 1))); chance <- sum((colSums(n) / sum(n))^2)", "print(c(same = 100 * same, kappa = (same - chance) / (1 - chance)), digits = 7)")
    return None


@maker("factor")
def factor(c: Lines):
    if c.o.get("count") != "fixed":
        c.unsaid.append("how many factors to take, which is set to 2 here")
    n = int(c.o["n"]) if c.o.get("count") == "fixed" else 2
    turn = c.o["rotation"] if n > 1 else "none"
    if turn == "promax":        # R's own promax weighs the variables another way
        return False
    c.use("psych")
    if turn in ("oblimin", "quartimax"):
        c.use("GPArotation")
    c.complete(*c.slots["vars"])
    x = f"df[{vector(c.slots['vars'])}]"
    c.add(f"print(eigen(cor({x}))$values, digits = 6)", f"print(KMO({x})$MSA, digits = 6)",
          f"loadings <- unclass(fa({x}, {n}, rotate = \"none\", fm = \"pa\", max.iter = 1000, min.err = 1e-9)$loadings)" if c.o["method"] == "paf" else f"loadings <- unclass(principal({x}, {n}, rotate = \"none\")$loadings)",
          {"none": "print(loadings, digits = 6)", "varimax": "print(unclass(varimax(loadings, eps = 1e-12)$loadings), digits = 6)"}.get(turn) or f"turned <- {turn}(loadings, normalize = TRUE, eps = 1e-8)",
          "print(unclass(turned$loadings), digits = 6)" if c.packages[-1] == "GPArotation" else "",
          "print(turned$Phi, digits = 6)  # correlations between factors" if turn == "oblimin" else "")
    return None


@maker("roc")
def roc(c: Lines):
    y = c.one("state")
    c.use("pROC")
    c.add(f"yes <- df${name(y)} == {value(c.level(y, c.o.get('event') or ''))}", *(f"curve <- roc(yes, df${name(v)}, quiet = TRUE); print(auc(curve)); print(ci.auc(curve))  # whichever way round the scores run" for v in c.slots["tests"]))


# ---------------------------------------------------------------- survival and the rest

@maker("kaplan_meier", "cox")
def survival(c: Lines):
    t, e, by = c.one("time"), c.one("event"), c.one("by")
    c.use("survival")
    hit = c.new("happened")
    c.add(f"df${hit} <- df${name(e)} == {value(c.level(e, c.o.get('happened') or ''))}")
    if "by" in c.slots:
        c.add(f"curve <- survfit(Surv({name(t)}, {hit}) ~ {name(by) if by else 1}, df, conf.type = \"log-log\")", "print(summary(curve, rmean = \"individual\")$table, digits = 7)", "print(summary(curve, times = pretty(curve$time)))", f"print(survdiff(Surv({name(t)}, {hit}) ~ {name(by)}, df))" if by else "")
        return None
    c.groups(*c.slots["factors"])
    c.add(f"model <- coxph({formula(f'Surv({name(t)}, {hit})', predictors(c))}, df, ties = \"efron\")", "print(summary(model))", "print(cox.zph(model))")
    return None


@maker("meta_analysis")
def meta_analysis(c: Lines):
    c.use("metafor")
    few = ', test = "adhoc"' if c.o["few"] and c.o["model"] != "fixed" else ""
    c.add(f"print(rma(yi = {name(c.one('effect'))}, sei = {name(c.one('se'))}, data = df, method = \"{dict(reml='REML', dl='DL', fixed='EE')[c.o['model']]}\"{few}), digits = 6)")


@maker("cfa")
def cfa(c: Lines):
    if c.one("group") or c.o.get("factors") or str(c.o.get("errors") or "").strip() or c.o["method"] == "steps":
        return False
    c.use("lavaan")
    c.add(f"model <- \"factor =~ {' + '.join(c.slots['items'])}\"", f"fit <- cfa(model, df, estimator = \"{'MLR' if c.o['method'] == 'robust' else 'ML'}\"{', missing = ' + value('fiml') if c.o['gaps'] == 'use' else ''})", "print(summary(fit, fit.measures = TRUE, standardized = TRUE))")
    return None


@maker("path_model", survey=True)
def path_model(c: Lines):
    from .paths import model_lines, shape_of
    shape, things, names = shape_of(c.slots["items"], c.slots["used"], c.o["factors"], c.o["paths"], c.o["errors"], bool(c.o["ends"]))
    # lavaan takes plain names only, so any other variable gets one here.
    called = {}
    for n in names:
        called[n] = n if name(n) == n else c.new(f"v{len(called) + 1}")
        if called[n] != n:
            c.add(f"df${called[n]} <- df${name(n)}")
    c.use("lavaan")
    spread = c.ctx.frame(names, drop=False, numeric=names)[names].std()
    if spread.max() > 1000 * spread.min():
        c.add(f"# {spread.idxmax()} is in far larger units than {spread.idxmin()}. Where lavaan gives no errors for that, divide it by 1,000 first.")
    factors = [f"{x} is F{j + 1}" for j, x in enumerate(things[:shape.real])]
    c.add(f"# {', '.join(factors)}" if factors else "", "model <- '", *(f"  {x}" for x in model_lines(shape, [*things[:shape.real], *(called[x] for x in things[shape.real:])], [called[n] for n in names])), "'")
    robust = c.o["method"] == "robust" or c.weighted
    c.add(f"fit <- sem(model, df, fixed.x = FALSE, auto.cov.lv.x = FALSE, auto.cov.y = FALSE, estimator = \"{'MLR' if robust else 'ML'}\"{', missing = ' + value('fiml') if c.o['gaps'] == 'use' else ''}{', sampling.weights = ' + value(c.ctx.weight) if c.weighted else ''})",
          "print(summary(fit, fit.measures = TRUE, estimates = FALSE)); print(parameterEstimates(fit, standardized = TRUE, rsquare = TRUE), nd = 6)")
    if c.weighted and c.ctx.complex:
        c.unsaid.append("the sample's strata and clusters, which change the errors and not the paths")
    c.unsaid.append("the indirect effects")
    return None


# ---------------------------------------------------------------- scores, waves and near enough the same

@maker("net_score", survey=True)
def net_score(c: Lines):
    from .describe import shared_answers
    from .net import from_nought_to_ten, sides

    by, counted, net = c.one("by"), c.ctx.shared.get("codes_counted") or (), c.new("net")
    if any(v in counted for v in c.slots["vars"]):      # an answer that is no answer is neither high nor low, and stays in
        return False
    if by:
        c.groups(by)
        if len(c.slots["vars"]) > 1:
            c.unsaid.append("Holm's correction of p for the number of questions")
    if c.weighted:
        c.design()
    c.add("# 100 for a high answer, -100 for a low one and nought between: the mean is the net score")
    for v in c.slots["vars"]:
        given = c.ctx.frame([v])[v].unique()
        codes = shared_answers(c.ctx, {v: sorted(float(x) for x in given)})[0] if len(given) else []
        if len(codes) < 2:
            continue
        count = c.o["count"] if c.o["count"] != "auto" else "promoters" if from_nought_to_ten(codes) else "middle"
        high, low = sides(codes, count)
        if c.o["best"] == "low":
            high, low = low, high
        made = f"ifelse(is.na({name(v)}), NA, 100 * ({name(v)} %in% {vector(high)}) - 100 * ({name(v)} %in% {vector(low)}))"
        c.add(f"design <- update(design, {net} = {made})" if c.weighted else f"df${net} <- with(df, {made})")
        if c.weighted:
            c.add(f"print(100 * coef(svymean(~factor({net}), design, na.rm = TRUE)), digits = 7); score <- svymean(~{net}, design, na.rm = TRUE); print(score); print(confint(score, df = degf(design)), digits = 7)")
            if by:
                c.add(f"print(100 * prop.table(svytable(~{net} + {name(by)}, design), 2), digits = 7); each <- svyby(~{net}, ~{name(by)}, design, svymean, na.rm = TRUE); print(each); print(confint(each, df = degf(design)), digits = 7)", f"print(regTermTest(svyglm({net} ~ {name(by)}, design), ~{name(by)}))")
            continue
        c.add(f"print(100 * prop.table(table(df${net})), digits = 7); print(t.test(df${net}))")
        if by:
            c.add(f"print(100 * prop.table(table(df${net}, df${name(by)}), 2), digits = 7); print(tapply(df${net}, df${name(by)}, function(x) t.test(x)[c(\"estimate\", \"conf.int\")]))", f"print(oneway.test({net} ~ {name(by)}, df))  # Welch's")
    return None


@maker("equivalence_independent", "equivalence_paired", survey=True)
def equivalence(c: Lines):
    side, alpha, sd = c.o["side"], float(c.o["level"]), c.o["units"] == "sd"
    given, level = value(c.o["margin"]), f"{1 - 2 * alpha:g}"
    if c.weighted:
        return False
    tests = [("-margin", "greater", "lower")] if side != "higher" else []
    tests += [("margin", "less", "higher")] if side != "lower" else []

    def ask(x: str) -> list[str]:
        return [*(f"print(t.test({x}, mu = {at}, alternative = \"{way}\"))  # not {what} by more than the margin" for at, way, what in tests), f"print(t.test({x}, conf.level = {level}))  # any difference, and the {float(level) * 100:g}% interval"]

    if "first" in c.slots:
        a, b = name(c.one("first")), name(c.one("second"))
        c.add(f"gap <- na.omit(df${a} - df${b})", f"margin <- {given}{' * sd(gap)' if sd else ''}", *ask("gap"))
        return None
    by = c.one("by")
    two = _two(c, by)
    if two is None:
        return False
    for v in c.slots["vars"]:
        c.add(*(f"{x} <- na.omit(df${name(v)}[df${name(by)} %in% {value(g)}])" for x, g in zip("xy", two)),
              f"margin <- {given}{' * sqrt(((length(x) - 1) * var(x) + (length(y) - 1) * var(y)) / (length(x) + length(y) - 2))  # in pooled standard deviations' if sd else ''}", "print(c(difference = mean(x) - mean(y), margin = margin), digits = 7)", *ask("x, y"))
    return None


@maker("wave_change", survey=True)
def wave_change(c: Lines):
    from . import WEIGHT_COL as W
    from .change import followed, in_order, one_spelling, words_in_steps

    by, wave, hit = c.one("by"), c.new("wave"), c.new("counts")
    vs = [v for v in c.slots["vars"] if v != by]
    if c.ctx.shared.get("codes_counted"):
        return False
    frames = {v: c.ctx.frame([v, by]) for v in vs}
    if any(one_spelling(f[v], c.ctx.vars[v])[1] for v, f in frames.items() if c.ctx.vars[v]["type"] == "text"):
        return False
    in_words, frames = words_in_steps(c.ctx, frames, c.o["follow"])
    waves = in_order(c.ctx, by, {w for f in frames.values() for w in f[by].unique()})
    c.add(f"df${wave} <- factor(df${name(by)}, levels = {vector(waves)})")
    if c.weighted:
        c.design()
        c.add("follow <- function(design, change) {", f"  each <- svyby(~{hit}, ~{wave}, design, svymean, na.rm = TRUE, covmat = TRUE); print(each, digits = 7)",
              "  change <- svycontrast(each, change); print(change); print(confint(change, df = degf(design)), digits = 7)", "  2 * pt(-abs(coef(change) / SE(change)), degf(design))", "}")
    else:
        c.add("wilson <- function(x) 100 * prop.test(sum(x > 0), length(x), correct = FALSE)$conf.int", "follow <- function(x, before, share) {", f"  print(tapply(x, df${wave}, mean, na.rm = TRUE), digits = 7)",
              f"  a <- na.omit(x[df${wave} %in% before]); b <- na.omit(x[df${wave} %in% {value(waves[-1])}]); change <- mean(b) - mean(a)",
              "  if (!share) { test <- t.test(b, a); print(c(change, test$conf.int), digits = 7); return(test$p.value) }",
              "  print(c(change, change - sqrt((mean(b) - wilson(b)[1])^2 + (wilson(a)[2] - mean(a))^2), change + sqrt((wilson(b)[2] - mean(b))^2 + (mean(a) - wilson(a)[1])^2)), digits = 7)  # Newcombe's interval",
              "  t <- table(c(a, b), rep(1:2, c(length(a), length(b)))); test <- suppressWarnings(chisq.test(t, correct = FALSE))", "  if (any(test$expected < 5)) fisher.test(t)$p.value else test$p.value", "}")
    c.add("p <- c()")
    tests = 0
    for v, f in frames.items():
        asked = [w for w in waves if (f[by] == w).any()]
        if waves[-1] not in asked or len(asked) < 2:
            continue
        before, given = asked[-2] if c.o["since"] == "previous" else asked[0], c.ctx.levels(v, f[v])
        kind, answers, _ = followed(c.ctx, v, given, [f.loc[f[v] == g, W].sum() for g in given], c.o["follow"], in_words.get(v))
        none = f" | {name(v)} %in% {vector(in_words[v].beside)}" if v in in_words and in_words[v].beside else ""
        for words, codes in answers or [("the mean", None)]:
            tests += 1
            made = name(v) if codes is None else f"ifelse(is.na({name(v)}){none}, NA, 100 * ({name(v)} {f'== {value(codes[0])}' if len(codes) == 1 else f'%in% {vector(codes)}'}))"
            c.add((f"p <- c(p, follow(update(design, {hit} = {made}), {vector(int(w == waves[-1]) - int(w == before) for w in asked)}))" if c.weighted
                   else f"p <- c(p, follow(with(df, {made}), {value(before)}, share = {'FALSE' if codes is None else 'TRUE'}))") + f"  # {' '.join(f'{c.ctx.short(v)}: {words}'.split())}")
    c.add("print(p.adjust(p, \"holm\"), digits = 6)" if tests else "")
    return None if tests else False


@maker("paired_change", survey=True)
def paired_change(c: Lines):
    import pandas as pd

    from .change import at_times, both_times, in_places

    pairs = [(x["a"], x["b"]) for x in at_times(c.ctx, c.slots)[0]]
    by = c.slots["by"][0] if c.slots.get("by") else None
    held = {(a, b): both_times(c.ctx, a, b, by) for a, b in pairs}
    if any(got["respelt"] for got in held.values()):
        return False
    in_places(c.ctx, held, c.o["follow"])
    groups = c.ctx.levels(by, pd.concat([got["df"][by] for got in held.values()])) if by else []
    if by:
        c.groups(by)
        if c.weighted:
            c.design()
        two = len(groups) == 2
        c.add("follow <- function(before, after, group) {", "  known <- !is.na(before) & !is.na(after) & !is.na(group)",
              *(["  b <- before[known]; a <- after[known]; g <- droplevels(group[known])", "  d <- update(subset(design, known), before = b, after = a, change = a - b, group = g)", "  print(svyby(~before + after + change, ~group, d, svymean), digits = 7)",
                 *(["  test <- svyttest(change ~ group, d); print(-c(test$estimate, rev(test$conf.int)), digits = 7); test$p.value"] if two else ["  regTermTest(svyglm(change ~ group, d), ~group)$p[1, 1]"])] if c.weighted
                else ["  change <- (after - before)[known]; group <- droplevels(group[known])", "  print(cbind(before = tapply(before[known], group, mean), after = tapply(after[known], group, mean), change = tapply(change, group, mean)), digits = 7)",
                      *(["  test <- t.test(change ~ group); print(c(-diff(test$estimate), test$conf.int), digits = 7); test$p.value"] if two else ["  oneway.test(change ~ group)$p.value  # Welch's analysis of variance"])]), "}")
    elif c.weighted:
        c.design()
        c.add("follow <- function(before, after) {", "  known <- !is.na(before) & !is.na(after)", "  d <- update(subset(design, known), before = before[known], after = after[known])",
              "  print(svymean(~before + after, d), digits = 7); test <- svyttest(I(after - before) ~ 0, d); print(test); test$p.value", "}")
    else:
        c.add("follow <- function(before, after, share) {", "  known <- !is.na(before) & !is.na(after); a <- before[known]; b <- after[known]; change <- mean(b) - mean(a); print(c(mean(a), mean(b), change), digits = 7)",
              "  if (!share) { test <- t.test(b, a, paired = TRUE); print(test$conf.int, digits = 7); return(test$p.value) }",
              "  up <- sum(b > a); down <- sum(b < a); n <- length(a); p1 <- (up + 1) / (n + 2); p2 <- (down + 1) / (n + 2)",
              "  print(100 * (p1 - p2 + c(-1, 1) * qnorm(0.975) * sqrt((p1 + p2 - (p1 - p2)^2) / (n + 2))), digits = 7)  # Bonett and Price's interval",
              "  if (up + down == 0) NA else if (up + down < 25) binom.test(up, up + down)$p.value else pchisq((abs(up - down) - 1)^2 / (up + down), 1, lower.tail = FALSE)  # McNemar", "}")
    c.add("p <- c()")
    tests = 0
    for (a, b), got in held.items():
        if len(got["df"]) < 2:
            continue
        for words, codes in got["answers"] or [("the mean", None)]:
            if by:
                if (got["df"].assign(d=[y - x for x, y in zip(*((got["df"][v].isin(codes) if codes else got["df"][v]).astype(float) for v in (a, b)))]).groupby(by)["d"].agg(["count", "nunique"]).reindex(groups).fillna(0).min() < 2).any():
                    return False
            elif codes is None and (got["df"][b] - got["df"][a]).nunique() < 2:
                return False
            tests += 1

            def made(v: str) -> str:
                if got["places"]:  # noqa: B023
                    return f"match({name(v)}, {vector(got['places'])})"  # noqa: B023
                if codes is None:  # noqa: B023
                    return name(v)
                none = f" | {name(v)} %in% {vector(got['beside'])}" if got["beside"] else ""  # noqa: B023
                return f"ifelse(is.na({name(v)}){none}, NA, 100 * ({name(v)} {f'== {value(codes[0])}' if len(codes) == 1 else f'%in% {vector(codes)}'}))"  # noqa: B023
            c.add((f"p <- c(p, with(df, follow({made(a)}, {made(b)}, {name(by)})))" if by else f"p <- c(p, with(df, follow({made(a)}, {made(b)})))" if c.weighted else f"p <- c(p, with(df, follow({made(a)}, {made(b)}, share = {'FALSE' if codes is None else 'TRUE'})))")
                  + f"  # {' '.join(f'{c.ctx.short(b)}: {words}'.split())}")
    c.add("print(p.adjust(p, \"holm\"), digits = 6)")
    c.unsaid.extend(["the intervals in each group"] if by else [])
    c.unsaid.append("how many went up, stayed and went down")
    return None if tests else False


@maker("key_drivers", survey=True)
def key_drivers(c: Lines):
    y, factors = c.one("dependent"), c.slots["factors"]
    vs = c.slots["covariates"] + factors
    c.groups(*factors)
    c.complete(y, *vs)
    c.add(f"predictors <- {vector(name(v) for v in vs)}",
          f"r2 <- function(terms) if (length(terms)) summary(lm(reformulate(terms, {value(name(y))}), df{', weights = ' + name(c.ctx.weight) if c.weighted else ''}))$r.squared else 0",
          "# what each adds to R squared, on average over every order they could be put in",
          "part <- sapply(predictors, function(p) {", "  others <- setdiff(predictors, p)",
          "  mean(sapply(0:length(others), function(k) mean(sapply(combn(others, k, simplify = FALSE), function(s) r2(c(s, p)) - r2(s)))))", "})",
          "print(cbind(share = 100 * part / sum(part), part, alone = sapply(predictors, r2), last = r2(predictors) - sapply(predictors, function(p) r2(setdiff(predictors, p)))), digits = 6)")
    c.unsaid.append("the intervals")


@maker("moderation", survey=True)
def moderation(c: Lines):
    x, w, y, covs = c.one("x"), c.one("w"), c.one("y"), c.slots["covariates"]
    two = len(c.ctx.frame([x, w, y] + covs)[w].unique()) == 2
    new = {n: c.new(n) for n in ("cause", "level")}
    if c.weighted:
        c.design()
        c.add(f"design <- subset(design, complete.cases(df[{vector([x, w, y, *covs])}]))")
    else:
        c.complete(x, w, y, *covs)
    if c.weighted:
        c.add(f"middle <- coef(svymean(~{name(x)} + {name(w)}, design)); spread <- sqrt(coef(svyvar(~{name(w)}, design)))")
    else:
        c.add(f"middle <- c(mean(df${name(x)}), mean(df${name(w)})); spread <- sd(df${name(w)})")
    data = "design" if c.weighted else "df"
    f = formula(name(y), [f"{new['cause']} * {new['level']}"] + [name(v) for v in covs])

    def fit(at: str) -> str:
        made = f"{new['cause']} = {name(x)} - middle[1], {new['level']} = {name(w)} - {at}"
        return f"svyglm({f}, update(design, {made}))" if c.weighted else f"lm({f}, transform({data}, {made}))"

    c.add(f"model <- {fit('middle[2]')}  # both centred on their means", "print(summary(model)); print(confint(model))")
    c.add(f"for (at in {f'sort(unique(df${name(w)}))' if two else 'middle[2] + c(-1, 0, 1) * spread'}) {{  # the effect at {'each of its two values' if two else 'a low, an average and a high level'}",
          f"  model <- {fit('at')}", f"  print(c(at = at, summary(model)$coefficients[2, ], confint(model)[2, ]), digits = 7)", "}")
    if c.o.get("jn"):
        c.unsaid.append("the effect at every value of the moderator")


@maker("mediation")
def mediation(c: Lines):
    x, m, y, covs = c.one("x"), c.one("m"), c.one("y"), c.slots["covariates"]
    c.complete(x, m, y, *covs)
    also = [name(v) for v in covs]
    c.add(f"to_m <- lm({formula(name(m), [name(x)] + also)}, df); to_y <- lm({formula(name(y), [name(x), name(m)] + also)}, df); total <- lm({formula(name(y), [name(x)] + also)}, df)",
          "for (model in list(to_m, to_y, total)) { print(summary(model)); print(confint(model)) }",
          "a <- summary(to_m)$coefficients[2, ]; b <- summary(to_y)$coefficients[3, ]",
          "z <- a[[1]] * b[[1]] / sqrt(a[[1]]^2 * b[[2]]^2 + b[[1]]^2 * a[[2]]^2)",
          "print(c(indirect = a[[1]] * b[[1]], sobel_z = z, sobel_p = 2 * pnorm(-abs(z)), share = 100 * a[[1]] * b[[1]] / coef(total)[[2]]), digits = 7)",
          f"set.seed({int(c.o['seed'])})  # R draws other samples than Tally does, so this interval differs a little",
          f"draws <- replicate({int(c.o['samples'])}, {{ d <- df[sample(nrow(df), replace = TRUE), ]; coef(update(to_m, data = d))[[2]] * coef(update(to_y, data = d))[[3]] }})",
          "print(quantile(draws, c(0.025, 0.975)))")


@maker("runs_test")
def runs_test(c: Lines):
    c.use("tseries")
    c.add(*each(c.slots["vars"], ["x <- na.omit(df[[v]])", f"print(runs.test(factor(x >= {c.o['cut']}(x))))"]))


# ---------------------------------------------------------------- Bayes

@maker("bayes_anova")
def bayes_anova(c: Lines):
    by = c.one("by")
    c.use("BayesFactor")
    c.groups(by)
    for v in c.slots["vars"]:
        if c.without_ones(v, by) == "df":
            c.add(f"d <- na.omit(df[c({value(v)}, {value(by)})])")
        c.add(f"print(anovaBF({name(v)} ~ {name(by)}, d, rscaleFixed = \"{c.o['prior']}\", progress = FALSE))")
        if c.o["posthoc"]:
            c.add(f"for (two in combn(levels(d${name(by)}), 2, simplify = FALSE)) {{ cat(two, \"\\n\"); print(ttestBF(d${name(v)}[d${name(by)} == two[1]], d${name(v)}[d${name(by)} == two[2]], rscale = \"{c.o['prior']}\")) }}")
    c.unsaid.append("the estimates and their intervals")


@maker("bayes_correlation")
def bayes_correlation(c: Lines):
    if c.o["side"] != "either":
        return False
    vs = c.slots["vars"]
    c.use("BayesFactor")
    c.add(*(f"d <- na.omit(df[{vector([a, b])}]); print(cor(d), digits = 6); print(correlationBF(d[[1]], d[[2]], rscale = \"{c.o['prior']}\"))" for i, a in enumerate(vs) for b in vs[i + 1:]))
    c.unsaid.append("the estimates and their intervals")
    return None


@maker("bayes_crosstab")
def bayes_crosstab(c: Lines):
    c.use("BayesFactor")
    how = {"total": 'sampleType = "jointMulti"', "cols": 'sampleType = "indepMulti", fixedMargin = "cols"', "rows": 'sampleType = "indepMulti", fixedMargin = "rows"'}[c.o["fixed"]]
    c.add(*(f"t <- table(df${name(r)}, df${name(k)}); print(t); print(contingencyTableBF(t, {how}, priorConcentration = {value(c.o['prior'])}))" for r in c.slots["rows"] for k in c.slots["cols"]))
    c.unsaid.append("the percentages with their intervals")


@maker("bayes_proportion")
def bayes_proportion(c: Lines):
    if c.o["side"] != "either":
        return False
    c.use("BayesFactor")
    for v in c.slots["vars"]:
        c.add(f"x <- na.omit(df${name(v)}); yes <- sum(x == {value(c.level(v, c.o['category'], first=True))})", f"print(c(yes = yes, n = length(x), percent = 100 * yes / length(x)), digits = 7); print(proportionBF(yes, length(x), p = {value(c.o['proportion'])}, rscale = \"{c.o['prior']}\"))")
    c.unsaid.append("the estimate and its interval")
    return None


@maker("bayes_regression")
def bayes_regression(c: Lines):
    y, vs = c.one("dependent"), c.slots["covariates"]
    c.use("BayesFactor")
    c.complete(y, *vs)
    wide = f"rscaleCont = \"{c.o['prior']}\""
    c.add(f"all <- lmBF({formula(name(y), [name(v) for v in vs])}, df, {wide}, progress = FALSE); print(all)")
    if len(vs) > 1:
        c.add("# each predictor: the model with every one, against the model without it", *(f"print(all / lmBF({formula(name(y), [name(o) for o in vs if o != v])}, df, {wide}, progress = FALSE))" for v in vs))
    c.unsaid.append("the estimates and their intervals")


# ---------------------------------------------------------------- kinds of case

@maker("correspondence")
def correspondence(c: Lines):
    a, b = c.one("row"), c.one("column")
    if c.weighted:
        return False
    c.use("FactoMineR")
    c.add(f"t <- table(df${name(a)}, df${name(b)}); print(chisq.test(t, correct = FALSE))", "map <- CA(unclass(t), graph = FALSE)", "print(sqrt(map$eig[, 1]), digits = 6); print(map$eig, digits = 6)",
          "print(cbind(mass = map$call$marge.row, map$row$coord), digits = 6); print(cbind(mass = map$call$marge.col, map$col$coord), digits = 6)")
    return None


@maker("kmeans", "hierarchical")
def clusters(c: Lines):
    vs, k = c.slots["vars"], int(c.o["k"])
    c.complete(*vs)
    c.add(f"x <- {'scale(' if c.o['standardise'] else 'as.matrix('}df[{vector(vs)}])")
    if "method" in c.o:
        c.add(f"tree <- hclust(dist(x), method = \"{'ward.D2' if c.o['method'] == 'ward' else c.o['method']}\"); print(rev(tail(tree$height, 12)), digits = 6)", f"cluster <- cutree(tree, {k})")
    else:
        c.add(f"set.seed({int(c.o['seed'])}); cluster <- kmeans(x, {k}, nstart = 50, iter.max = 100)$cluster  # the best of 50 starts, which can put a few cases elsewhere than Tally's best of 10")
    c.add("print(table(cluster)); print(100 * prop.table(table(cluster)), digits = 6)",
          f"print(aggregate(df[{vector(vs)}], list(cluster = cluster), mean), digits = 7)", f"for (v in {vector(vs)}) print(summary(aov(df[[v]] ~ factor(cluster))))")


@maker("discriminant")
def discriminant(c: Lines):
    g, vs = c.one("group"), c.slots["vars"]
    c.use("MASS")
    c.complete(g, *vs)
    c.groups(g)
    f = formula(name(g), [name(v) for v in vs])
    c.add(f"fit <- lda({f}, df); print(fit$means, digits = 7)", "g <- length(fit$counts); n <- fit$N; eigenvalue <- fit$svd^2 * (g - 1) / (n - g)",
          "wilks <- rev(cumprod(rev(1 / (1 + eigenvalue)))); at <- seq_along(eigenvalue)", f"chi <- -(n - 1 - ({len(vs)} + g) / 2) * log(wilks); free <- ({len(vs)} - at + 1) * (g - at)",
          "print(cbind(eigenvalue, percent = 100 * eigenvalue / sum(eigenvalue), canonical = sqrt(eigenvalue / (1 + eigenvalue)), wilks, chi, free, p = pchisq(chi, free, lower.tail = FALSE)), digits = 6)",
          f"within <- sapply(df[{vector(vs)}], function(x) summary(lm(x ~ df${name(g)}))$sigma); print(fit$scaling * within, digits = 6)  # standardised coefficients",
          f"guess <- predict(fit)$class; t <- table(actual = df${name(g)}, guess); print(t); print(100 * diag(t) / rowSums(t), digits = 6)",
          f"left_out <- lda({f}, df, CV = TRUE)$class; print(100 * mean(left_out == df${name(g)}), digits = 6)  # each case left out in turn")


@maker("missing_analysis")
def missing_analysis(c: Lines):
    vs = c.slots["vars"]
    c.add(f"gaps <- is.na(df[{vector(vs)}])", "print(cbind(missing = colSums(gaps), percent = 100 * colMeans(gaps)), digits = 6)", "print(sort(table(apply(gaps, 1, function(g) paste(ifelse(g, \"-\", \"x\"), collapse = \" \"))), decreasing = TRUE))  # x given, - missing")
    c.unsaid.append("Little's test of whether the gaps fall at random")


@maker("propensity")
def propensity(c: Lines):
    t, vs, cut = c.one("treatment"), predictors(c), float(c.o["caliper"])
    yes, out = c.new("treated"), c.one("outcome")
    c.use("MatchIt")
    c.complete(t, *c.slots["covariates"], *c.slots["factors"], *(c.slots["outcome"]))
    c.groups(*c.slots["factors"])
    c.add(f"df${yes} <- as.integer(df${name(t)} == {value(c.level(t, c.o['treated']))})", f"matched <- matchit({formula(yes, vs)}, df, method = \"nearest\", distance = \"glm\", m.order = \"largest\"{f', caliper = {cut:g}' if cut > 0 else ''})", "print(summary(matched), digits = 6)")
    if out:
        c.add("# where several cases are equally near, R may take another than Tally does", f"pairs <- match.data(matched); pairs <- pairs[order(pairs$subclass, -pairs${yes}), ]", f"print(t.test(pairs${name(out)}[pairs${yes} == 1], pairs${name(out)}[pairs${yes} == 0], paired = TRUE))")


# ---------------------------------------------------------------- over time

def _series(c: Lines, frequency: bool) -> None:
    at, y, period = c.one("time"), c.one("series"), int((c.ctx.season if c.o.get("period") is None else c.o["period"]) or 1)
    if at:
        if at in c.ctx.worded:
            c.groups(at)
        c.add(f"df <- df[order(df${name(at)}), ]")
    c.add(f"y <- ts(na.omit(df${name(y)}){f', frequency = {period}' if frequency and period > 1 else ''})" if not at else f"y <- ts(df${name(y)}[complete.cases(df[{vector([y, at])}])]{f', frequency = {period}' if frequency and period > 1 else ''})")


@maker("control_chart")
def control_chart(c: Lines):
    from .control import NEXT_TO, limits, settle

    _, base, y, n, _, kind, parts, first = settle(c.ctx, c.slots, c.o)
    at, series = c.one("time"), c.one("series")
    if at:
        if at in c.ctx.worded:
            c.groups(at)
        c.add(f"df <- df[order(df${name(at)}), ]")
    c.complete(*(v for v in (series, base if n is not None else None, at) if v))
    c.add(f"e <- df${name(series)}", f"n <- df${name(base)}" if n is not None else "")
    for a, b in parts:
        of = f"[1:{first}]" if first else ""
        c.add(f"i <- {a + 1}:{b}", "v <- e[i] / n[i]" if n is not None else "v <- e[i]", f"middle <- sum(e[i]{of}) / sum(n[i]{of})" if n is not None else f"middle <- mean(v{of})")
        c.add({"xmr": f"sd <- mean(abs(diff(v{of}))) / {NEXT_TO}", "c": "sd <- sqrt(middle)", "p": "sd <- sqrt(middle * (1 - middle) / n[i])", "u": "sd <- sqrt(middle / n[i])"}[kind])
        if limits(kind, y[a:b], None if n is None else n[a:b], first or b - a)[3] > 1:
            c.add(f"sd <- sd * mean(abs(diff(((v - middle) / sd){of}))) / {NEXT_TO}  # they vary more than chance would have them (Laney)")
        c.add("print(data.frame(figure = v, middle, lower = middle - 3 * sd, upper = middle + 3 * sd), digits = 7)")


@maker("autocorrelation")
def autocorrelation(c: Lines):
    _series(c, False)
    lags = int(c.o["lags"])
    c.add("y <- diff(y)" if c.o["difference"] else "", f"lags <- min({lags}, length(y) %/% 2 - 1)", "print(cbind(lag = 1:lags, acf = acf(y, lags, plot = FALSE)$acf[-1], pacf = pacf(y, lags, plot = FALSE)$acf), digits = 6)",
          "for (k in 1:lags) print(Box.test(y, k, type = \"Ljung-Box\"))")


@maker("decomposition")
def decomposition(c: Lines):
    _series(c, True)
    c.add(f"parts <- decompose(y, \"{c.o['model']}\"); print(parts$figure, digits = 7); plot(parts)")


@maker("arima")
def arima(c: Lines):
    o = c.o
    seasonal = any(int(o[k]) for k in ("sp", "sd", "sq"))
    _series(c, seasonal)
    c.add(f"fit <- arima(y, order = {vector(int(o[k]) for k in 'pdq')}{', seasonal = ' + vector(int(o[k]) for k in ('sp', 'sd', 'sq')) if seasonal else ''}, method = \"ML\"); print(fit)",
          "z <- coef(fit) / sqrt(diag(vcov(fit))); print(cbind(estimate = coef(fit), se = sqrt(diag(vcov(fit))), z, p = 2 * pnorm(-abs(z))), digits = 6)",
          f"ahead <- predict(fit, {int(o['horizon'])}); print(cbind(forecast = ahead$pred, from = ahead$pred - 1.959964 * ahead$se, to = ahead$pred + 1.959964 * ahead$se), digits = 6)")


# ---------------------------------------------------------------- weights

@maker("rake")
def rake(c: Lines):
    vs, start, cells = c.slots["vars"], c.one("start"), c.o["method"] == "cells" and len(c.slots["vars"]) > 1
    everyone = len(c.ctx.frame(vs, drop=False))
    if c.ctx.weight or c.o["limit"] or c.o["missing"] == "keep" and len(c.ctx.frame(vs)) < everyone:
        return False                            # a gap is matched as a category of its own, and a cap in rounds of its own
    c.use("survey")
    c.complete(*vs, *([start] if start else []))
    if start:
        c.add(f"df <- df[df${name(start)} > 0, ]")
    c.add(f"design <- svydesign(ids = ~1, weights = ~{name(start) if start else 1}, data = df)", "# each category's share of the population")
    shares = []
    for t in c.o["targets"] or []:
        total = sum(float(x["share"] or 0) for x in t["cells"])
        given = [x for x in t["cells"] if x["share"]]
        columns = [f"{name(v)} = {vector(_code(c, v, x['at'][i]) for x in given)}" for i, v in enumerate(t["vars"])]
        shares.append((t["vars"], f"data.frame({', '.join(columns)}, Freq = nrow(df) * {vector(float(x['share']) for x in given)} / {total:g}{', check.names = FALSE' if any(name(v) != v for v in t['vars']) else ''})"))
    if cells:
        found = next((s for v, s in shares if set(v) == set(vs)), None)
        if not found:
            return False
        c.add(f"matched <- postStratify(design, ~{' + '.join(name(v) for v in vs)}, {found})")
    else:
        each_ = {v[0]: s for v, s in shares if len(v) == 1}
        if set(vs) - set(each_):
            return False
        c.add(f"matched <- rake(design, list({', '.join(f'~{name(v)}' for v in vs)}), list({', '.join(each_[v] for v in vs)}), control = list(maxit = 500, epsilon = 1e-9))")
    c.add("w <- weights(matched) / mean(weights(matched))", *(f"print(100 * prop.table(svytable(~{name(v)}, design)), digits = 6); print(100 * prop.table(svytable(~{name(v)}, matched)), digits = 6); print(tapply(w, df${name(v)}, mean), digits = 6)" for v in vs),
          "print(quantile(w), digits = 6); print(c(design_effect = length(w) * sum(w^2) / sum(w)^2, effective_size = sum(w)^2 / sum(w^2)), digits = 6)")
    return None


@maker("nonresponse")
def nonresponse(c: Lines):
    who, factors, covs, start = c.one("answered"), c.slots["factors"], c.slots["covariates"], c.one("start")
    if c.ctx.weight:
        return False
    given = c.ctx.frame([who, *factors, *covs, *([start] if start else [])])
    if start:
        given = given[given[start] > 0]
    yes = c.level(who, c.o["event"])
    base = given[start].to_numpy(dtype="float64") if start else None
    c.complete(who, *factors, *covs, *([start] if start else []))
    if start:
        c.add(f"df <- df[df${name(start)} > 0, ]")
    here, said = c.new("answered"), " + ".join(name(v) for v in [*covs, *factors])
    c.add(f"df${here} <- as.numeric(df${name(who)} == {value(yes)})")
    c.groups(*factors)
    c.add(f"base <- {f'df${name(start)}' if start else 'rep(1, nrow(df))'}")
    if start:
        c.use("survey")
        c.add(f"design <- svydesign(ids = ~1, weights = ~{name(start)}, data = df)", f"model <- svyglm({here} ~ {said}, design = design, family = quasibinomial())")
    else:
        c.add(f"model <- glm({here} ~ {said}, data = df, family = binomial())")
    if c.o["model"]:
        c.add("print(coef(summary(model)), digits = 6)", "print(exp(cbind(odds = coef(model), confint(model))), digits = 6)" if start else "print(exp(cbind(odds = coef(model), confint.default(model))), digits = 6)")
    c.add("chance <- as.numeric(fitted(model))")
    if c.o["method"] == "groups":
        import numpy as np

        from ..models import build_design, fit_glm
        from .replies import grouped

        answered = (given[who] == yes).to_numpy()
        f = fit_glm(answered.astype(float), build_design(c.ctx, given, factors=factors, covariates=covs).X, "logit", base / base.mean() if start else None)
        if grouped(f.mu, answered, np.ones(len(given)) if base is None else base, int(c.o["groups"]))[1]:
            return False                        # groups were joined, in rounds of its own
        k = int(c.o["groups"])
        c.add(f"group <- findInterval(round(chance, 10), unique(round(quantile(round(chance, 10), 1:{k - 1} / {k}), 10)), left.open = TRUE)",
              f"rate <- (tapply(base * df${here}, group, sum) / tapply(base, group, sum))[as.character(group)]; print(100 * tapply(rate, group, mean), digits = 6); print(tapply(1 / rate, group, mean), digits = 6)")
    else:
        c.add("rate <- chance")
    c.add(f"kept <- df${here} == 1; w <- (base / rate)[kept]; w <- w / mean(w)",
          *(f"print(cbind(rate = 100 * tapply(base * df${here}, df${name(v)}, sum) / tapply(base, df${name(v)}, sum), everybody = 100 * tapply(base, df${name(v)}, sum) / sum(base), answered = 100 * tapply(base[kept], df${name(v)}[kept], sum) / sum(base[kept]), weighted = 100 * tapply(w, df${name(v)}[kept], sum) / sum(w)), digits = 6)" for v in factors),
          *(f"print(c(everybody = weighted.mean(df${name(v)}, base), answered = weighted.mean(df${name(v)}[kept], base[kept]), weighted = weighted.mean(df${name(v)}[kept], w)), digits = 6)" for v in covs),
          "print(quantile(w), digits = 6); print(c(design_effect = length(w) * sum(w^2) / sum(w)^2, effective_size = sum(w)^2 / sum(w^2)), digits = 6)",
          "print(c(r_indicator = 1 - 2 * sqrt(weighted.mean((chance - weighted.mean(chance, base))^2, base))), digits = 6)")
    return None


def _code(c: Lines, v: str, at: str) -> object:
    """A category as the file holds it, from the text the population figures name it by."""
    return next((l for l in c.ctx.levels(v, c.ctx.frame([v])[v]) if str(plain_code(l)) == str(at)), at)


# ---------------------------------------------------------------- planning a study

@maker("power")
def power(c: Lines):
    o, test, deff, ratio = c.o, c.o["test"], float(c.o.get("deff") or 1), float(c.o["ratio"])
    solve, shares = o["solve"], o["p1"] is not None and o["p2"] is not None
    whole, left = o.get("whole") and test in ("ttest_ind", "proportions", "anova"), 1 - float(o.get("lost") or 0)
    if ratio != 1 and test in ("ttest_ind", "proportions") or whole:
        return False
    down = (f" / {deff:g}" if deff != 1 else "") + (f" * {left:g}" if left != 1 else "")          # from the cases collected to what they are worth
    up = (f" * {deff:g}" if deff != 1 else "") + (f" / {left:g}" if left != 1 else "")
    why = " and ".join([f"a design effect of {deff:g}"] * (deff != 1) + [f"{100 * (1 - left):g}% lost"] * (left != 1))
    call, size, n = {"ttest_ind": ("pwr.t.test", "d", "n"), "ttest_paired": ("pwr.t.test", "d", "n"), "correlation": ("pwr.r.test", "r", "n"), "anova": ("pwr.anova.test", "f", "n"),
                     "proportions": ("pwr.2p.test", "h", "n"), "chisquare": ("pwr.chisq.test", "w", "N")}[test]
    c.use("pwr")
    more = {"ttest_ind": ", type = \"two.sample\"", "ttest_paired": ", type = \"paired\"", "anova": f", k = {int(o['groups'])}", "chisquare": f", df = {int(o['df'])}"}.get(test, "")
    effect = f"abs(ES.h({value(o['p1'])}, {value(o['p2'])}))" if test == "proportions" and shares else value(o["effect"])
    cases, wanted = f"{n} = {value(o['n'])}{down}", f"power = {value(o['power'])}"
    given = {"n": [f"{size} = {effect}", wanted], "power": [f"{size} = {effect}", cases], "effect": [cases, wanted]}[solve]
    c.add(f"found <- {call}({', '.join(given)}, sig.level = {value(o['alpha'])}{more}); print(found, digits = 7)")
    if solve == "n":
        c.add(f"cases <- ceiling(found${n}{up}); print(cases){f'  # for {why}' if why else ''}",
              f"print({call}({size} = {effect}, {n} = cases{down}, sig.level = {value(o['alpha'])}{more})$power, digits = 7)  # the power that many give")
    return None


@maker("careless")
def careless(c: Lines):
    from .careless import PART

    vs, time, run = c.slots["vars"], c.one("time"), c.o["run"]
    k = len(vs)
    c.add(f"answers <- df[{vector(vs)}]", "answered <- rowSums(!is.na(answers))", "longest <- apply(answers, 1, function(x) max(0, rle(x[!is.na(x)])$lengths))  # the most times one answer was given in a row",
          f"same <- longest == answered & answered >= {max(3, k / 2):g}" if run is None else f"same <- longest >= {int(run)}", f"blank <- answered <= {k * (1 - c.o['blank'] / 100):g}")
    signs = ["same", "blank"]
    if time:
        c.add(f"fast <- (df${name(time)} < median(df${name(time)}, na.rm = TRUE) / {round(1 / PART[c.o['fast']][0])}) %in% TRUE")
        signs.append("fast")
    c.add(f"signs <- cbind({', '.join(signs)}); print(cbind(n = colSums(signs), percent = 100 * colMeans(signs)), digits = 7)", "print(table(rowSums(signs))); print(100 * c(any = mean(rowSums(signs) > 0), several = mean(rowSums(signs) > 1)), digits = 7)",
          "print(cbind(all = colMeans(answers, na.rm = TRUE), without = colMeans(answers[rowSums(signs) == 0, ], na.rm = TRUE)), digits = 7)")
