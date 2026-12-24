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
        self.weighted = bool(ctx.weighted)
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

    def complete(self, *names: str) -> None:
        self.add(f"df <- df[complete.cases(df[{vector(names)}]), ]")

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
    if make is None or ctx is None:
        return ""
    c = Lines(ctx, slots, options)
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
        if "design" not in bare:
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


@maker("multiple_response")
def multiple_response(c: Lines):
    counted, vs = str(c.o["counted"]).strip(), c.slots["vars"]
    if c.o["kind"] != "dichotomy" or c.one("by") or any(c.ctx.vars[v]["type"] != "number" for v in vs):
        return False
    yes = counted or "1"
    if not re.fullmatch(r"-?\d+(\.\d+)?", yes):
        return False
    c.add(f"m <- df[{vector(vs)}] == {yes}", "m <- m[rowSums(!is.na(m)) > 0, ]", "n <- colSums(m, na.rm = TRUE)", "print(cbind(n, percent_of_responses = 100 * n / sum(n), percent_of_cases = 100 * n / nrow(m)))")


@maker("question_grid")
def question_grid(c: Lines):
    c.add(*each(c.slots["vars"], ["n <- table(df[[v]])", "cat(v, \"\\n\"); print(100 * prop.table(n), digits = 5); print(mean(df[[v]], na.rm = TRUE), digits = 7)"]))
    if any(c.ctx.vars[v]["type"] != "number" for v in c.slots["vars"]):
        return False


@maker("means", survey=True)
def means(c: Lines):
    by = c.slots["by"]
    c.groups(*by)
    if c.weighted:
        c.design()
        c.add(*(f"print(svyby(~{name(v)}, ~{' + '.join(name(b) for b in by)}, design, svymean, na.rm = TRUE), digits = 7)" for v in c.slots["vars"]))
        return
    for v in c.slots["vars"]:
        c.add(f"print(aggregate({name(v)} ~ {' + '.join(name(b) for b in by)}, df, function(x) c(n = length(x), mean = mean(x), sd = sd(x))), digits = 7)")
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
        c.design()
        c.add(*(f"model <- svyglm({name(v)} ~ {name(by)}, design); print(regTermTest(model, ~{name(by)})); print(summary(model))" for v in c.slots["vars"]))
        return
    for v in c.slots["vars"]:
        f = f"{name(v)} ~ {name(by)}"
        c.add(f"model <- aov({f}, df)", "print(summary(model))", f"print(oneway.test({f}, df))  # Welch's")
        if post == "tukey":
            c.add("print(TukeyHSD(model))")
        elif post == "games_howell":
            c.use("rstatix")
            c.add(f"print(as.data.frame(games_howell_test(df, {f})))")
        elif post == "bonferroni":
            c.add(f"print(pairwise.t.test(df${name(v)}, df${name(by)}, p.adjust.method = \"bonferroni\"))")


@maker("anova_factorial")
def anova_factorial(c: Lines):
    fs = c.slots["factors"]
    c.groups(*fs)
    c.use("car")
    joined = (" * " if c.o.get("interactions") else " + ").join(name(f) for f in fs)
    c.add("options(contrasts = c(\"contr.sum\", \"contr.poly\"))  # what a type III test needs", f"model <- lm({name(c.one('dependent'))} ~ {' + '.join([*(name(v) for v in c.slots['covariates']), joined])}, df)", "print(Anova(model, type = 3))")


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
    return [name(v) for v in c.slots.get("covariates", [])] + [name(f) for f in c.slots.get("factors", [])]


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
        c.use("lme4")
        c.add(f"model <- lmer({f}, df, REML = {'TRUE' if c.o['reml'] else 'FALSE'})" if fam == "gaussian" else
              f"model <- glmer({f}, df, family = {'binomial' if fam == 'logit' else 'poisson'}{'' if slope else ', nAGQ = 25'})")
    c.add("print(summary(model))" + ("  # lme4 gives no p values with these" if fam == "gaussian" else ""), "" if fam == "gaussian" else f"print(exp({'fixef(model)$cond' if fam == 'negbin' else 'fixef(model)'}))  # {'odds' if fam == 'logit' else 'rate'} ratios")


@maker("gee")
def gee(c: Lines):
    fam, cluster = c.o["family"], name(c.one("cluster"))
    c.use("geepack")
    at = c.new("cluster_number")
    c.groups(*c.slots["factors"])
    c.complete(*c.slots["dependent"], *c.slots["covariates"], *c.slots["factors"], c.one("cluster"))
    c.add(f"df <- df[order(df${cluster}), ]", f"df${at} <- as.integer(factor(df${cluster}))",
          f"model <- geeglm({formula(name(c.one('dependent')), predictors(c))}, data = df, id = {at}, family = {dict(gaussian='gaussian', logit='binomial', poisson='poisson')[fam]}, corstr = \"{c.o['structure']}\")",
          "print(summary(model))", "" if c.o["structure"] == "independence" else "# geepack estimates the correlation a little differently, so its last digits can differ")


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
    c.add(f"print(rma(yi = {name(c.one('effect'))}, sei = {name(c.one('se'))}, data = df, method = \"{dict(reml='REML', dl='DL', fixed='EE')[c.o['model']]}\"), digits = 6)")


@maker("cfa")
def cfa(c: Lines):
    if c.one("group") or c.o.get("factors") or str(c.o.get("errors") or "").strip() or c.o["method"] == "steps":
        return False
    c.use("lavaan")
    c.add(f"model <- \"factor =~ {' + '.join(c.slots['items'])}\"", f"fit <- cfa(model, df, estimator = \"{'MLR' if c.o['method'] == 'robust' else 'ML'}\"{', missing = ' + value('fiml') if c.o['gaps'] == 'use' else ''})", "print(summary(fit, fit.measures = TRUE, standardized = TRUE))")
    return None
