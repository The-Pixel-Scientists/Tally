"""Missing data: how much is missing and in what patterns, whether it is
missing completely at random (Little's test), and multiple imputation."""

from __future__ import annotations

import inspect
import math

import numpy as np
import pandas as pd
from scipy import stats

from ..datasets import Problem
from ..models import fit_ols
from ..results import (
    Result,
    bar_chart,
    col,
    fmt_effect,
    fmt_n,
    fmt_num,
    fmt_p,
    in_a_line,
    in_step,
    listed,
    rain_chart,
    significant,
    told,
)
from . import Opt, Slot, procedure

NUM = ("scale", "ordinal")
ANY = dict(measures=("nominal", "ordinal", "scale"), types=("number", "text", "date"))


def em_mvn(X: np.ndarray, max_iter: int = 1000, tol: float = 1e-9) -> tuple[np.ndarray, np.ndarray]:
    """Maximum-likelihood mean and covariance of a multivariate normal from
    data with gaps, by the EM algorithm."""
    n, p = X.shape
    miss = np.isnan(X)
    mu = np.nanmean(X, axis=0)
    filled = np.where(miss, mu, X)
    sigma = np.cov(filled, rowvar=False, bias=True).reshape(p, p) + 1e-9 * np.eye(p)
    patterns = {}
    for i, key in enumerate(map(bytes, np.packbits(miss, axis=1))):
        patterns.setdefault(key, []).append(i)
    for _ in range(max_iter):
        sum_x, sum_xx = np.zeros(p), np.zeros((p, p))
        for rows in patterns.values():
            m = miss[rows[0]]
            obs = ~m
            Xr = X[rows]
            if not m.any():
                sum_x += Xr.sum(axis=0)
                sum_xx += Xr.T @ Xr
                continue
            if not obs.any():
                sum_x += len(rows) * mu
                sum_xx += len(rows) * (sigma + np.outer(mu, mu))
                continue
            B = np.linalg.solve(sigma[np.ix_(obs, obs)], sigma[np.ix_(obs, m)])          # regression of missing on observed
            cond = sigma[np.ix_(m, m)] - sigma[np.ix_(m, obs)] @ B
            full = Xr.copy()
            full[:, m] = mu[m] + (Xr[:, obs] - mu[obs]) @ B
            sum_x += full.sum(axis=0)
            sum_xx += full.T @ full
            sum_xx[np.ix_(m, m)] += len(rows) * cond
        new_mu = sum_x / n
        new_sigma = sum_xx / n - np.outer(new_mu, new_mu)
        change = max(np.max(np.abs(new_mu - mu)), np.max(np.abs(new_sigma - sigma)))
        mu, sigma = new_mu, new_sigma
        if change < tol * max(1.0, np.max(np.abs(sigma))):
            break
    return mu, sigma


def little_mcar(X: np.ndarray) -> dict:
    """Little's test that data are missing completely at random: do the
    means of each variable differ between the patterns of missingness by
    more than chance allows?"""
    X = X[~np.isnan(X).all(axis=1)]
    n, p = X.shape
    mu, sigma = em_mvn(X)
    miss = np.isnan(X)
    patterns = {}
    for i, key in enumerate(map(bytes, np.packbits(miss, axis=1))):
        patterns.setdefault(key, []).append(i)
    d2, dfree = 0.0, -p
    for rows in patterns.values():
        obs = ~miss[rows[0]]
        diff = X[rows][:, obs].mean(axis=0) - mu[obs]
        d2 += len(rows) * float(diff @ np.linalg.solve(sigma[np.ix_(obs, obs)], diff))
        dfree += int(obs.sum())
    return {"chi": d2, "df": dfree, "p": float(stats.chi2.sf(d2, dfree)) if dfree > 0 else None, "patterns": len(patterns), "mu": mu, "sigma": sigma}


@procedure(
    "missing_analysis", "missing", "Missing value analysis", "How much is missing, in what patterns, and is it missing at random?",
    slots=[Slot("vars", "Variables", **ANY, min=1, max=200)],
    options=[Opt("chart", "Chart of the share missing", "check", True),
             Opt("patterns", "Chart of the patterns", "check", True, hint="A grid of the commonest patterns of gaps, one row per pattern and one column per variable, with how many cases have each. Up to 30 variables.")],
    weights="ignored",
    about="Counts what is missing in each variable, shows which variables go missing together, and runs Little's test of whether the gaps are completely at random.",
)
def missing_analysis(ctx, slots, o):
    names = slots["vars"]
    res = Result("Missing value analysis")
    df = ctx.frame(names, drop=False)[names]
    n = len(df)
    if n == 0:
        raise Problem("No cases are left to look at.")
    miss = df.isna()
    rows = [{"variable": ctx.short(v, 50), "valid": int(n - miss[v].sum()), "missing": int(miss[v].sum()), "pct": 100 * float(miss[v].mean())} for v in names]
    complete = int((~miss.any(axis=1)).sum())
    res.table("By variable", [col("variable", "", "text"), col("valid", "Valid", "int"), col("missing", "Missing", "int"), col("pct", "% missing", "pct")], sorted(rows, key=lambda r: -r["missing"]),
              [f"{n:,} cases; {complete:,} ({100 * complete / n:.1f}%) have every variable. Values set as missing codes count as missing."])
    pat = miss.groupby(names, sort=False).size().sort_values(ascending=False)
    prow = []
    for key, count in pat.head(12).items():
        key = key if isinstance(key, tuple) else (key,)
        prow.append({"n": int(count), "pct": 100 * count / n, "gaps": int(sum(key)), **{f"v{j}": "✗" if k else "" for j, k in enumerate(key)}})
    if len(names) <= 20:
        res.table("Patterns", [col("n", "Cases", "int"), col("pct", "%", "pct"), col("gaps", "Variables missing", "int")] + [col(f"v{j}", ctx.short(v, 14), "text") for j, v in enumerate(names)], prow,
                  [f"✗ marks a missing variable. {len(pat):,} patterns in all" + (", the 12 commonest shown." if len(pat) > 12 else ".")])
    numeric = [v for v in names if ctx.var(v)["type"] == "number" and df[v].notna().sum() > 2 and df[v].std() > 0]
    text = f"{100 * (1 - complete / n):.1f}% of cases were missing at least one of the {len(names)} variables; {max(rows, key=lambda r: r['pct'])['variable']} had the most gaps ({max(r['pct'] for r in rows):.1f}%)."
    if len(numeric) >= 2 and miss[numeric].any().any():
        try:
            lt = little_mcar(df[numeric].to_numpy(dtype="float64"))
        except np.linalg.LinAlgError:
            lt = None
        if lt and lt["p"] is not None:
            res.table("Little's MCAR test", [col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p"), col("patterns", "Patterns", "int")], [{k: lt[k] for k in ("chi", "df", "p", "patterns")}],
                      [f"On the {len(numeric)} numeric variables. A significant result means the gaps are not completely at random: the cases with gaps differ from the rest, so leaving them out may bias results.",
                       "It assumes the variables are roughly normal, so treat it with care for categories and skewed measures."])
            text += f" Little's test {'rejected' if significant(lt['p']) else 'did not reject'} missing completely at random, χ²({lt['df']}) = {fmt_num(lt['chi'])}, {fmt_p(lt['p'])}."
    elif not miss.any().any():
        text = f"Nothing is missing in these {len(names)} variables."
    if not miss.any().any():
        res.plain(f"Nothing is missing: all {fmt_n(n)} cases have an answer to {'both' if len(names) == 2 else 'each'} of these.")
    else:
        gappy = max(rows, key=lambda r: r["pct"])
        tested = next((b["rows"][0]["p"] for b in res.blocks if b.get("title") == "Little's MCAR test"), None)
        res.plain(f"{fmt_n(n - complete)} of the {fmt_n(n)} cases ({100 * (1 - complete / n):.0f}%) lack at least one of these. {gappy['variable']} has the most gaps, {fmt_n(gappy['missing'])}."
                  + ("" if tested is None else " The gaps are not scattered by chance: the cases with gaps differ from the rest, so leaving them out may tilt your results." if significant(tested) else f" Among the {len(numeric)} that are numbers, nothing shows that the cases with gaps differ from the rest."))
    res.sentence(text)
    if o["chart"] and miss.any().any():
        top = sorted(rows, key=lambda r: -r["pct"])[:30]
        res.chart(told(bar_chart("Share missing", [r["variable"] for r in top], [{"name": "% missing", "values": [r["pct"] for r in top]}], suffix="%", horizontal=True, decimals=1),
                       headline=f"{top[0]['variable']} had the most missing, at {fmt_num(top[0]['pct'], 1)}%",
                       description=f"A bar chart of the % of cases missing each variable, most first: {listed([(r['variable'], r['pct']) for r in top])}.",
                       n=len(miss)))
    if o["patterns"] and miss.any().any() and len(names) <= 30:
        shown = pat.head(15)
        plist = [{"n": int(c), "pct": 100 * float(c) / n, "missing": [bool(k) for k in (key if isinstance(key, tuple) else (key,))]} for key, c in shown.items()]
        whole = next((p_ for p_ in plist if not any(p_["missing"])), None)
        res.chart(told({"kind": "missingness", "title": "Patterns of missing values", "variables": [ctx.short(v, 20) for v in names], "patterns": plist,
                        "pct": [100 * float(miss[v].mean()) for v in names], "total": len(pat), "n": n},
                       headline=(f"{len(pat):,} patterns of gaps; {whole['pct']:.1f}% of cases had every variable" if whole else f"{len(pat):,} patterns of gaps; no case had every variable"),
                       description=f"A grid with a row for each of the {len(plist)} commonest patterns of missing values{f' (of {len(pat):,})' if len(pat) > len(plist) else ''}, most common first, and a column for each of the {len(names)} variables. "
                                   "A dark cell is a missing value. Beside each row, how many cases have that pattern; under each column, the % of cases missing that variable.",
                       n=n))
    res.code = ctx.code_intro(names) + f"d = df[{names!r}]\nprint(d.isna().mean() * 100)                      # % missing\nprint(d.isna().value_counts().head(12))            # patterns\n"
    return res


def rubin(q: np.ndarray, u: np.ndarray, dfcom: float = math.inf) -> dict:
    """Rubin's rules for one quantity estimated in each of m imputed data
    sets (q) with its variance (u). Degrees of freedom by Barnard and Rubin."""
    q, u = np.asarray(q, dtype="float64"), np.asarray(u, dtype="float64")
    m = len(q)
    qbar, ubar = float(q.mean()), float(u.mean())
    b = float(q.var(ddof=1)) if m > 1 else 0.0
    t = ubar + (1 + 1 / m) * b
    lam = (1 + 1 / m) * b / t if t > 0 else 0.0
    if lam < 1e-12:
        dfree = dfcom
    else:
        dfold = (m - 1) / lam ** 2
        if math.isinf(dfcom):
            dfree = dfold
        else:
            dfobs = (dfcom + 1) / (dfcom + 3) * dfcom * (1 - lam)
            dfree = dfold * dfobs / (dfold + dfobs)
    r = (1 + 1 / m) * b / ubar if ubar > 0 else float("nan")
    fmi = (r + 2 / (dfree + 3)) / (r + 1) if math.isfinite(dfree) and r == r else lam
    return {"est": qbar, "ubar": ubar, "b": b, "t": t, "se": math.sqrt(t), "df": dfree, "lambda": lam, "fmi": fmi}


def filled_in(X, m, seed, rounds=10):
    """Rubin's normal model by chained regressions: each gap is drawn from what the other
    variables predict. The coefficients and the spread are drawn first, once for all the
    gaps of a variable, so that sets differ by as much as is not known."""
    n, p = X.shape
    gone, mid, sd = np.isnan(X), np.nanmean(X, axis=0), np.nanstd(X, axis=0)
    Z = (X - mid) / sd
    low, high = 2 * np.nanmin(Z, axis=0) - np.nanmax(Z, axis=0), 2 * np.nanmax(Z, axis=0) - np.nanmin(Z, axis=0)
    gaps = {j: np.flatnonzero(gone[:, j]) for j in np.argsort(gone.sum(axis=0), kind="stable").tolist() if gone[:, j].any()}
    sets = []
    for i in range(m):
        draw = np.random.default_rng([seed, i])
        F = np.column_stack([np.where(gone, 0.0, Z), np.ones(n)])
        G = F.T @ F
        known = [j for j in range(p + 1) if j not in gaps]
        for turn in range(rounds + 1):
            for j, at in gaps.items():
                # the first time round goes by what is there, and then by all the others
                by = [k for k in (range(p + 1) if turn else known) if k != j]
                there = F[at]
                H = G - there.T @ there                     # sums and products of the cases that have an answer
                size, way = np.linalg.eigh(H[np.ix_(by, by)])
                real = size > 1e-8 * size[-1]               # one variable may repeat another
                size, way, xy = size[real], way[:, real], H[by, j]
                b = way @ (way.T @ xy / size)
                s = np.sqrt(max(H[j, j] - xy @ b, 0.0) / draw.chisquare(max(n - len(at) - len(size), 1)))
                b = b + s * way @ (draw.standard_normal(len(size)) / np.sqrt(size))
                F[at, j] = np.clip(there[:, by] @ b + s * draw.standard_normal(len(at)), low[j], high[j])
                G[j] = G[:, j] = F.T @ F[:, j]
                if turn == 0:
                    known.append(j)
        sets.append(np.where(gone, F[:, :p] * sd + mid, X))
    return sets


@procedure(
    "multiple_imputation", "missing", "Multiple imputation", "Can the gaps be filled in a way that keeps the uncertainty honest?",
    slots=[Slot("vars", "Variables to fill and to fill from", measures=NUM, min=2, max=60, hint="Include anything that helps predict the gaps"),
           Slot("dependent", "Outcome for a pooled regression on the others", measures=NUM, min=0)],
    options=[Opt("m", "Number of imputed data sets", "number", 20, min=2, max=100), Opt("seed", "Random seed", "number", 1, min=0, max=999999),
             Opt("save", "Make a new file holding the imputed data sets, stacked", "check", False),
             Opt("chart", "Charts of observed against imputed values", "check", True, hint="For up to four variables with gaps: the observed values beside the values imputed for the gaps, from every imputed data set, to see whether the filling looks plausible.")],
    weights="ignored",
    about="Fills each gap several times by chained regressions, analyses every filled-in data set and pools the answers by Rubin's rules, so the standard errors allow for what was never observed.",
)
def multiple_imputation(ctx, slots, o):
    names = list(slots["vars"])
    dep = slots["dependent"][0] if slots["dependent"] else None
    if dep and dep not in names:
        names.append(dep)
    res = Result("Multiple imputation")
    df = ctx.frame(names, drop=False, numeric=names)[names]
    df = df[~df.isna().all(axis=1)]
    X = df.to_numpy(dtype="float64")
    n, p = X.shape
    miss = np.isnan(X)
    if not miss.any():
        raise Problem("Nothing is missing in these variables, so there is nothing to impute.")
    if n < p + 5:
        raise Problem("There are too few cases for this many variables.")
    if np.any(np.nanstd(X, axis=0) == 0) or np.any((~miss).sum(axis=0) < 3):
        raise Problem("A variable is constant or almost entirely missing; take it out.")
    m, seed = int(o["m"]), int(o["seed"])
    if n * p * m > 40_000_000:
        raise Problem("That is too much to impute in one go. Use fewer variables or fewer imputed data sets.")
    completed = filled_in(X, m, seed)
    res.table("What was filled", [col("variable", "", "text"), col("missing", "Missing", "int"), col("pct", "% missing", "pct")], [{"variable": ctx.short(v, 50), "missing": int(miss[:, j].sum()), "pct": 100 * float(miss[:, j].mean())} for j, v in enumerate(names)],
              [f"{n:,} cases, {m} imputed data sets by chained regressions (seed {seed}). Each gap is drawn from what the other variables predict, with its uncertainty."])
    mrows = []
    for j, v in enumerate(names):
        q = np.array([c[:, j].mean() for c in completed])
        u = np.array([c[:, j].var(ddof=1) / n for c in completed])
        r = rubin(q, u, n - 1)
        obs = X[~miss[:, j], j]
        h = stats.t.ppf(0.975, r["df"]) * r["se"]
        mrows.append({"variable": ctx.short(v, 50), "obs_mean": float(obs.mean()), "mean": r["est"], "se": r["se"], "lo": r["est"] - h, "hi": r["est"] + h, "fmi": 100 * r["fmi"] if miss[:, j].any() else 0.0})
    res.table("Pooled means", [col("variable", "", "text"), col("obs_mean", "Mean of the observed values"), col("mean", "Pooled mean"), col("se", "Std. error"), col("lo", "95% CI from"), col("hi", "to"), col("fmi", "Information lost to the gaps", "pct")], mrows,
              ["Pooled by Rubin's rules. A pooled mean that differs from the observed one shows the gaps were not spread evenly."])
    text = f"{int(miss.sum()):,} gaps in {p} variables were filled {m} times over. "
    moved = max((r for j, r in enumerate(mrows) if miss[:, j].any()), key=lambda r: abs(r["mean"] - r["obs_mean"]) / r["se"] if r["se"] else 0.0)
    fig = in_step([], [moved["obs_mean"], moved["mean"]])
    plain = (f"{fmt_n(int(miss.sum()))} gaps were filled with what each case's other answers suggest, {m} times over, so that the results allow for not knowing the real answers. "
             + (f"The average that moved most is {moved['variable']}: {fig(moved['obs_mean'])} before and {fig(moved['mean'])} after." if fig(moved["obs_mean"]) != fig(moved["mean"]) else "No average moved enough to matter."))
    if dep:
        j = names.index(dep)
        others = [k for k in range(p) if k != j]
        betas, vars_ = [], []
        for c in completed:
            f = fit_ols(c[:, j], np.column_stack([np.ones(n), c[:, others]]))
            betas.append(f.beta)
            vars_.append(np.diag(f.cov))
        betas, vars_ = np.array(betas), np.array(vars_)
        rrows, sig, known = [], [], []
        for t, label in enumerate(["(Intercept)"] + [ctx.short(names[k], 40) for k in others]):
            r = rubin(betas[:, t], vars_[:, t], n - p)
            tval = r["est"] / r["se"]
            pv = float(2 * stats.t.sf(abs(tval), r["df"]))
            h = stats.t.ppf(0.975, r["df"]) * r["se"]
            rrows.append({"term": label, "b": r["est"], "se": r["se"], "stat": tval, "df": r["df"], "p": pv, "lo": r["est"] - h, "hi": r["est"] + h, "fmi": 100 * r["fmi"]})
            if t > 0 and significant(pv):
                known.append(label)
                sig.append(f"{label} (B = {fmt_effect(r['est'])}, {fmt_p(pv)})")
        res.table(f"Pooled regression: {ctx.short(dep, 40)}", [col("term", "", "text"), col("b", "B"), col("se", "Std. error"), col("stat", "t"), col("df", "df", "num1"), col("p", "p", "p"), col("lo", "95% CI from"), col("hi", "to"), col("fmi", "Information lost", "pct")], rrows,
                  ["A linear regression run in each imputed data set and pooled by Rubin's rules."])
        plain += f" With the gaps filled, {in_a_line(known)} {'is' if len(known) == 1 else 'are'} linked with {ctx.short(dep, 40)} more clearly than chance would give." if known else f" With the gaps filled, nothing here is linked with {ctx.short(dep, 40)} more clearly than chance would give."
        text += f"In the pooled regression of {ctx.short(dep, 40)}, " + ("significant predictors were " + "; ".join(sig[:6]) + "." if sig else "no predictor was significant.")
    else:
        worst = max(mrows, key=lambda r: r["fmi"])
        text += f"The gaps cost most information for {worst['variable']} ({worst['fmi']:.0f}% of it)."
    res.plain(plain)
    res.sentence(text)
    if o["chart"]:
        gappy = sorted((j for j in range(p) if miss[:, j].any()), key=lambda j: -miss[:, j].sum())[:4]
        for j in gappy:
            obs = X[~miss[:, j], j]
            filled = np.concatenate([c[miss[:, j], j] for c in completed])
            chart = rain_chart(f"{ctx.short(names[j], 40)}: observed and imputed", [("Observed", obs, None), (f"Imputed ({m} sets)", filled, None)], x_label=ctx.short(names[j]))
            if chart is None:
                continue
            shift = float(np.median(filled) - np.median(obs))
            spread = float(np.std(obs, ddof=1)) or 1.0
            res.chart(told(chart, (f"The imputed values of {ctx.short(names[j], 40)} sat close to the observed ones" if abs(shift) < 0.25 * spread
                                   else f"The imputed values of {ctx.short(names[j], 40)} ran {'higher' if shift > 0 else 'lower'} than the observed ones"),
                           f"The {fmt_n(len(obs))} observed values of {ctx.short(names[j], 40)} beside the {fmt_n(int(miss[:, j].sum()))} gaps filled in each of the {m} imputed data sets ({fmt_n(len(filled))} values), "
                           f"each as a curve for the shape, a box for the middle half and the values as points. Medians: observed {fmt_num(float(np.median(obs)))}, imputed {fmt_num(float(np.median(filled)))}. "
                           "A difference is not wrong in itself: it is what happens when the cases with gaps differ from the rest.", n=n))
    if o["save"]:
        frames = []
        for i, c in enumerate(completed):
            part = pd.DataFrame(c, columns=names)
            part.insert(0, "Imputation_", float(i + 1))
            part.insert(1, "Case_", np.asarray(df.index, dtype="float64") + 1)
            frames.append(part)
        known = {v: {k: ctx.var(v).get(k) for k in ("label", "measure", "decimals") if ctx.var(v).get(k) is not None} for v in names}
        known["Imputation_"] = {"label": "Imputed data set number", "measure": "nominal"}
        known["Case_"] = {"label": "Row in the original file", "measure": "nominal"}
        res.new_file = {"name": f"{ctx.meta.get('name', 'File')} (imputed)", "frame": pd.concat(frames, ignore_index=True), "known": known}
    res.code = (ctx.code_intro(names) + f"\n{inspect.getsource(filled_in)}\n\nd = df[{names!r}].dropna(how='all')\n"
                f"filled = filled_in(d.to_numpy(dtype='float64'), {m}, {seed})\nprint(dict(zip(d.columns, np.mean([f.mean(axis=0) for f in filled], axis=0))))  # pooled means\n")
    return res
