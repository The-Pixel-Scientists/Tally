"""A table of studies, one row each, as a paper or a review gives them, and
the effect and standard error of each that a meta-analysis takes.

What a study reports comes in a few shapes: the number of cases, mean and
standard deviation of two groups; how many of each group something happened
to; a correlation and its number of cases; or an effect with its confidence
interval. columns_of reads which one a file holds from its headings, and
effects works the figures out.

Hedges' g and its variance are from Hedges and Olkin (1985) with the exact
correction; log odds and risk ratios are Woolf's. A half is added to every
cell of a study that has an empty one (Cochrane Handbook, 10.4.4)."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from scipy.special import gammaln
from scipy.stats import norm

SHAPES = {"means": ("n1", "mean1", "sd1", "n2", "mean2", "sd2"), "events": ("events1", "n1", "events2", "n2"), "correlation": ("r", "n"), "interval": ("estimate", "low", "high"),
          "variance": ("estimate", "variance")}
MEASURES = {"smd": "Standardised mean difference", "md": "Mean difference", "rr": "Log risk ratio", "or": "Log odds ratio", "rd": "Risk difference",
            "z": "Fisher's z", "ratio": "Log ratio", "difference": "Difference", "same": "Effect"}
TAKES = {"means": ("smd", "md"), "events": ("rr", "or", "rd"), "correlation": ("z",), "interval": ("ratio", "difference"), "variance": ("same",)}

GIVEN = {"means": "the cases, mean and standard deviation of two groups", "events": "how many it happened to in two groups", "correlation": "a correlation and its cases",
         "interval": "an effect and its confidence interval", "variance": "an effect and its variance"}
PARTS = {**{f"{k}{i}": f"{said} in the {'first' if i == 1 else 'second'} group" for i in (1, 2) for k, said in (("n", "the cases"), ("mean", "the mean"), ("sd", "the standard deviation"), ("events", "how many it happened to"), ("without", "how many it did not happen to"))},
         "r": "the correlation", "n": "the number of cases", "estimate": "the effect", "low": "the lower end of the interval", "high": "the upper end of the interval", "variance": "the variance"}

_STUDY = {"study", "studies", "author", "authors", "trial", "trials", "paper", "article", "publication", "citation"}
_SAYS = {
    "n": {"n", "number", "total", "size", "randomised", "randomized", "participants", "patients", "nobs"},
    "mean": {"mean", "means", "average", "avg", "m"},
    "sd": {"sd", "std", "stdev", "stddev", "s"},
    "events": {"events", "event", "ev", "cases", "deaths", "death", "died", "dead", "responders", "x", "infected", "relapsed", "relapses", "cured"},
    "without": {"without", "nonevents", "alive", "survived"},
}
_FILLER = {"of", "in", "the", "arm", "group", "grp", "per", "no", "sample", "with", "for", "i"}
_CONTROL = {"c", "ctrl", "ctl", "control", "controls", "con", "placebo", "p", "pbo", "usual", "standard", "comparator", "comparison", "untreated", "unexposed", "sham", "none"}
_RATIOS = {"or": "odds ratio", "rr": "risk ratio", "hr": "hazard ratio", "irr": "rate ratio", "aor": "odds ratio", "ahr": "hazard ratio", "arr": "risk ratio"}
_DIFFERENCES = {"md", "smd", "wmd", "diff", "difference", "beta", "coefficient", "coef", "b", "g", "d", "rd"}
_LOW, _HIGH = {"low", "lower", "lb", "lcl", "ll", "lo", "lci", "cil", "from", "min"}, {"high", "upper", "ub", "ucl", "ul", "hi", "uci", "ciu", "to", "max", "up"}
_SHORT = re.compile(r"(n|x|m|sd|e)(t|c|e)i?")                  # nt, xc and sdt, or nti and xci as R's own examples have them
_CELLS = {"tpos": ("events", "t"), "tneg": ("without", "t"), "cpos": ("events", "c"), "cneg": ("without", "c")}


def _words(heading: str) -> list[str]:
    apart = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(heading).replace("_", " "))
    out = []
    for w in re.findall(r"[a-z]+|\d+", apart.lower()):
        out.append(w[:-1] if len(w) > 1 and w.endswith("i") and w[:-1] in {"n", "r", "m", "sd", "x", "a", "b", "c", "d"} else w)
    return out[:-1] if len(out) > 1 and out[-1] == "i" else out


def _part(heading: str) -> tuple[str, str] | None:
    """What a heading holds of which group: "Mean treat" is the mean of treat."""
    words = _words(heading)
    if len(words) == 1 and words[0] in _CELLS:
        return _CELLS[words[0]]
    if len(words) == 1 and (m := _SHORT.fullmatch(words[0])):
        return {"n": "n", "x": "events", "e": "events", "m": "mean", "sd": "sd"}[m[1]], m[2]
    found = [(k, w) for w in words for k, said in _SAYS.items() if w in said]
    kinds = {k for k, _ in found}
    if len(kinds) == 2 and "n" in kinds:                    # number of deaths
        kinds -= {"n"}
    if len(kinds) != 1:
        return None
    of = [w for w in words if w not in _FILLER and not any(w == x for _, x in found)]
    if "no" in words and words.index("no") + 1 < len(words) and words[words.index("no") + 1] in of:      # No brain, and Brain
        of.insert(0, "no")
    return (kinds.pop(), " ".join(of)) if of else None


def _two_groups(parts: dict[str, tuple[str, str]], wanted: tuple[str, ...]) -> tuple[dict, dict] | None:
    """The two groups that have every one of these figures, the treated first and the controls after."""
    held: dict[str, dict[str, str]] = {}
    for name, (kind, of) in parts.items():
        if kind in held.setdefault(of, {}):
            return None                         # two outcomes of one group: which is meant is for the person to say
        held[of][kind] = name
    full = [g for g, has in held.items() if all(k in has for k in wanted)]
    if len(full) != 2:
        return None
    controls = [g for g in full if g.split()[0] == "no" or set(g.split()) & _CONTROL]
    first, second = (next(g for g in full if g not in controls), controls[0]) if len(controls) == 1 else (full[1], full[0]) if full == ["2", "1"] else full
    return held[first], held[second]


def columns_of(headings: dict[str, str], numbers: list[str]) -> dict | None:
    """Which columns hold what, from their headings: {"gives", and one name
    for each part}. headings: each variable's label; numbers: those that hold
    numbers. None where it is not plain."""
    if not any(_STUDY & set(_words(h)) for h in headings.values()):
        return None
    said = {n: headings[n] for n in numbers}
    parts = {n: p for n, h in said.items() if (p := _part(h))}
    if two := _two_groups({n: p for n, p in parts.items() if p[0] in ("n", "mean", "sd")}, ("n", "mean", "sd")):
        return {"gives": "means", **{f"{k}{i + 1}": g[k] for i, g in enumerate(two) for k in ("n", "mean", "sd")}}
    alone = {}
    for n, h in said.items():
        alone.setdefault(" ".join(_words(h)), n)
    if {"a", "c", "n 1", "n 2"} <= alone.keys():
        return {"gives": "events", "events1": alone["a"], "n1": alone["n 1"], "events2": alone["c"], "n2": alone["n 2"]}
    if two := _two_groups({n: p for n, p in parts.items() if p[0] in ("n", "events")}, ("n", "events")):
        return {"gives": "events", **{f"{k}{i + 1}": g[k] for i, g in enumerate(two) for k in ("events", "n")}}
    if two := _two_groups({n: p for n, p in parts.items() if p[0] in ("events", "without")}, ("events", "without")):
        return {"gives": "events", **{f"{k}{i + 1}": g[k] for i, g in enumerate(two) for k in ("events", "without")}}
    words = {n: set(_words(h)) for n, h in said.items()}
    lows, highs = ([n for n, w in words.items() if w & ends and not w & other] for ends, other in ((_LOW, _HIGH), (_HIGH, _LOW)))
    if len(lows) == len(highs) == 1:
        named = [n for n, w in words.items() if n not in (lows[0], highs[0]) and (w & (_RATIOS.keys() | _DIFFERENCES) or "ratio" in w)]
        if len(named) == 1:
            return {"gives": "interval", "estimate": named[0], "low": lows[0], "high": highs[0]}
    r = [n for n, h in said.items() if _words(h) in (["r"], ["correlation"], ["pearson", "r"], ["pearson"], ["cor"])]
    n_ = [n for n, h in said.items() if _words(h) in (["n"], ["sample", "size"], ["samplesize"], ["participants"], ["n", "total"], ["total", "n"])]
    if len(r) == len(n_) == 1:
        return {"gives": "correlation", "r": r[0], "n": n_[0]}
    effect, spread = ([n for n, h in said.items() if _words(h) in ways] for ways in ((["yi"], ["y"], ["effect"], ["effect", "size"], ["es"], ["smd"], ["g"]), (["vi"], ["v"], ["variance"], ["var"], ["sampling", "variance"])))
    if len(effect) == len(spread) == 1 and not ready(headings, numbers):
        return {"gives": "variance", "estimate": effect[0], "variance": spread[0]}
    return None


def usual(gives: str, heading: str = "") -> str:
    """The measure to start from. For an effect with its interval, whether it is a ratio is in its heading."""
    if gives == "interval":
        w = set(_words(heading))
        return "ratio" if w & _RATIOS.keys() or "ratio" in w else "difference"
    return TAKES[gives][0]


def called(measure: str, heading: str = "") -> str:
    if measure == "ratio":
        w = _words(heading)
        found = next((_RATIOS[x] for x in w if x in _RATIOS), None) or next((f"{w[i - 1]} ratio" for i, x in enumerate(w) if x == "ratio" and i), "ratio")
        return f"Log {found}"
    return MEASURES[measure]


def mid(name: str) -> str:
    """A measure's name within a sentence: the log odds ratio, but Fisher's z."""
    return name if name.startswith("Fisher") or not name[1:2].islower() else name[0].lower() + name[1:]


def on_their_own_scale(label: str) -> str | None:
    """What a variable of effects holds once the logs are undone, or as it is: odds ratio, or mean difference."""
    said = label.strip()
    if m := re.fullmatch(r"log ([\w ]*ratio)", said, re.I):
        return m[1].lower()
    return "correlation" if said == MEASURES["z"] else said.lower() if said in MEASURES.values() and said != MEASURES["same"] else None


def confidence(heading: str) -> float:
    m = re.search(r"\b(8\d|9\d(?:\.\d+)?)\s?%", heading.replace("_", " "))
    return float(m[1]) / 100 if m else 0.95


def effects(gives: str, measure: str, got: dict[str, pd.Series], level: float = 0.95) -> tuple[pd.Series, pd.Series, dict[str, int]]:
    """Each study's effect and its standard error, on the scale they are
    pooled on, and how many were left out for each reason."""
    x = {k: v.to_numpy(dtype="float64") for k, v in got.items()}
    index = next(iter(got.values())).index
    left: dict[str, int] = {}

    def drop(bad: np.ndarray, why: str) -> None:
        bad = bad & np.isfinite(np.sum(list(x.values()), axis=0))
        if bad.any():
            left[why] = int(bad.sum())
        for v in x.values():
            v[bad] = np.nan

    x = {k: v.copy() for k, v in x.items()}
    with np.errstate(all="ignore"):
        if gives == "means":
            drop((x["n1"] < 2) | (x["n2"] < 2) | (x["sd1"] < 0) | (x["sd2"] < 0) | (x["sd1"] + x["sd2"] <= 0), "with fewer than two cases in a group, or no spread")
            gap = x["mean1"] - x["mean2"]
            if measure == "md":
                y, v = gap, x["sd1"] ** 2 / x["n1"] + x["sd2"] ** 2 / x["n2"]
            else:
                df = x["n1"] + x["n2"] - 2
                pooled = np.sqrt(((x["n1"] - 1) * x["sd1"] ** 2 + (x["n2"] - 1) * x["sd2"] ** 2) / df)
                y = np.exp(gammaln(df / 2) - gammaln((df - 1) / 2)) / np.sqrt(df / 2) * gap / pooled
                v = 1 / x["n1"] + 1 / x["n2"] + y ** 2 / (2 * (x["n1"] + x["n2"]))
        elif gives == "events":
            for i in "12":
                if f"without{i}" in x:
                    x[f"n{i}"] = x[f"events{i}"] + x.pop(f"without{i}")
            drop((x["events1"] < 0) | (x["events2"] < 0) | (x["events1"] > x["n1"]) | (x["events2"] > x["n2"]) | (x["n1"] <= 0) | (x["n2"] <= 0), "with more events than cases")
            a, c = x["events1"], x["events2"]
            b, d = x["n1"] - a, x["n2"] - c
            if measure == "rd":
                half = np.where((a * b * c * d) == 0, 0.5, 0.0)
                n1, n2 = x["n1"] + 2 * half, x["n2"] + 2 * half
                p, q = (a + half) / n1, (c + half) / n2
                y, v = p - q, p * (1 - p) / n1 + q * (1 - q) / n2
            else:
                drop((a + c == 0) | (b + d == 0), "where it happened to nobody, or to everybody, in both groups, which says nothing of the ratio")
                a, c = x["events1"], x["events2"]
                half = np.where((a * b * c * d) == 0, 0.5, 0.0)
                a, b, c, d = a + half, b + half, c + half, d + half
                if measure == "or":
                    y, v = np.log(a * d / (b * c)), 1 / a + 1 / b + 1 / c + 1 / d
                else:
                    y, v = np.log((a / (a + b)) / (c / (c + d))), 1 / a - 1 / (a + b) + 1 / c - 1 / (c + d)
        elif gives == "correlation":
            drop((np.abs(x["r"]) >= 1) | (x["n"] <= 3), "with a correlation of 1 or more, or three cases or fewer")
            y, v = np.arctanh(x["r"]), 1 / (x["n"] - 3)
        elif gives == "variance":
            drop(x["variance"] <= 0, "with a variance of 0 or below")
            y, v = x["estimate"], x["variance"]
        else:
            wide = 2 * float(norm.ppf((1 + level) / 2))
            drop((x["low"] >= x["high"]) | (x["estimate"] < x["low"]) | (x["estimate"] > x["high"]), "whose effect is not inside its interval")
            if measure == "ratio":
                drop(x["low"] <= 0, "with a ratio of 0 or below")
                y, v = np.log(x["estimate"]), ((np.log(x["high"]) - np.log(x["low"])) / wide) ** 2
            else:
                y, v = x["estimate"], ((x["high"] - x["low"]) / wide) ** 2
        se = np.sqrt(v)
    ok = np.isfinite(y) & np.isfinite(se) & (se > 0)
    return pd.Series(np.where(ok, y, np.nan), index=index), pd.Series(np.where(ok, se, np.nan), index=index), left


_EFFECT, _ERROR = {"y", "yi", "effect", "es", "smd", "md", "g", "d", "logor", "lnor", "logrr", "lnrr", "loghr", "lnhr", "estimate"}, {"se", "sei", "stderr", "effect se", "se effect"}


def ready(headings: dict[str, str], numbers: list[str]) -> tuple[str, str, bool] | None:
    """The effect and the standard error, where the file has one of each, and whether the effects are logs of ratios."""
    es = [n for n in numbers if n.lower() in _EFFECT or re.sub(r"[ _.]", "", headings[n].lower()) in _EFFECT]
    se = [n for n in numbers if n.lower().replace("_", " ") in _ERROR or re.sub(r"[ _.]", " ", headings[n].lower()) in _ERROR]
    if len(es) != 1 or len(se) != 1:
        return None
    said = headings[es[0]].lower()
    return es[0], se[0], bool(re.match(r"(log|ln)[ _]?((odds|risk|hazard|rate)?[ _]?ratio|or|rr|hr)\b", said))


def study_name(headings: dict[str, str], texts: list[str]) -> str | None:
    """The variable that names each study: the study or trial, and otherwise its author."""
    for wanted in ({"study", "trial"}, _STUDY):
        found = next((n for n in texts if wanted & set(_words(headings[n]))), None)
        if found:
            return found
    return None
