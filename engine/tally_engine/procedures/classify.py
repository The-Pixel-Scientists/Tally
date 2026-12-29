"""Classify: put cases into groups (cluster analysis), tell known groups
apart (discriminant analysis, decision trees) and judge a score that is
meant to pick out an outcome (ROC curve)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from .. import memory
from ..datasets import Problem
from ..models import auc, made_of_the_rest, roc_points, the_repeat
from ..results import Result, as_named, as_said, bar_chart, chance, col, confusion_chart, fmt_n, fmt_num, fmt_p, in_a_line, line_chart, listed, scatter_chart, significant, told
from . import ONE_PREDICTOR, Opt, Slot, procedure
from .sketch import target
from .compare import oneway_anova
from .predict import binary_outcome

NUM = ("scale", "ordinal")
CAT = dict(measures=("nominal", "ordinal", "scale"), types=("number", "text"))

CHECKED_TWICE = 3000             # as many cases as are sorted both ways round, to see if the order of the file matters


def standardise(X: np.ndarray) -> np.ndarray:
    sd = X.std(axis=0, ddof=1)
    sd[sd == 0] = 1.0
    return (X - X.mean(axis=0)) / sd


def first_met(labels: np.ndarray) -> np.ndarray:
    """The same clusters, numbered in the order their first cases stand in the file."""
    _, first, at = np.unique(labels, return_index=True, return_inverse=True)
    return np.argsort(np.argsort(first))[at]


def by_size(labels: np.ndarray) -> np.ndarray:
    """The same clusters, the biggest first. Of two as big, the one the file comes to first."""
    met = first_met(labels)
    order = np.argsort(-np.bincount(met), kind="stable")
    return np.argsort(order)[met]


def otherwise(a: np.ndarray, b: np.ndarray) -> int:
    """How many cases two sortings into groups put apart, however the groups
    are numbered."""
    from scipy.optimize import linear_sum_assignment

    both = np.zeros((a.max() + 1, b.max() + 1), dtype="int64")
    np.add.at(both, (a, b), 1)
    return len(a) - int(both[linear_sum_assignment(-both)].sum())


def best_of_ten(Z: np.ndarray, k: int, seed: int) -> tuple[np.ndarray, int]:
    """K-means from ten starts, and the clusters that lie closest together,
    with the rounds it took to find them.

    Answers on a scale of whole numbers often have two ways of sorting that
    are exactly as good. Which of them came out then turned on the last
    figure of a sum, and that can change from one run to the next. So of
    those as good as the best, the one taken is settled by who is in it."""
    from sklearn.cluster import KMeans

    rng = np.random.RandomState(seed)               # one source for all ten, as KMeans(n_init=10) draws them
    runs = [KMeans(n_clusters=k, n_init=1, random_state=rng).fit(Z) for _ in range(10)]
    best = min(r.inertia_ for r in runs)
    return min(((first_met(r.labels_), int(r.n_iter_)) for r in runs if r.inertia_ <= best * (1 + 1e-9)), key=lambda x: (x[0].astype(">u2").tobytes(), x[1]))


def cluster_tables(ctx, res, names, X, labels, k):
    """Sizes, each cluster's means, and which variables separate them."""
    n = len(X)
    sizes = np.bincount(labels, minlength=k)
    res.table("Cluster sizes", [col("cluster", "Cluster", "text"), col("n", "N", "int"), col("pct", "%", "pct")], [{"cluster": str(c + 1), "n": int(sizes[c]), "pct": 100 * sizes[c] / n} for c in range(k)] + [{"cluster": "Total", "n": n, "pct": 100.0, "_total": True}])
    rows = []
    for j, name in enumerate(names):
        a = oneway_anova(X[:, j], labels)
        rows.append({"variable": ctx.short(name, 40), **{f"c{c}": float(X[labels == c, j].mean()) for c in range(k)}, "F": a["F"], "p": a["p"], "eta": a["eta2"]})
    res.table("Cluster means", [col("variable", "", "text")] + [col(f"c{c}", f"Cluster {c + 1}") for c in range(k)] + [col("F", "F"), col("p", "p", "p"), col("eta", "Eta squared", "num3")], rows,
              ["Means are in each variable's own units. The F tests only describe which variables separate the clusters most: the clusters were built to differ, so the p values prove nothing."])
    return rows


def silhouette(Z: np.ndarray, labels: np.ndarray, seed: int) -> float | None:
    from sklearn.metrics import silhouette_score

    if len(set(labels)) < 2:
        return None
    return float(silhouette_score(Z, labels, sample_size=min(len(Z), 5000), random_state=seed))


def cluster_chart(ctx, names, Z, labels, k):
    series = [{"name": f"Cluster {c + 1}", "values": [float(Z[labels == c, j].mean()) for j in range(len(names))]} for c in range(k)]
    return bar_chart("Cluster profiles (standardised means)", [ctx.short(v, 24) for v in names], series, y_label="Standard deviations from the overall mean", decimals=2, horizontal=len(names) > 6)


def sorted_plain(n: int, labels, top: list[dict], sil: float | None) -> str:
    """What a sorting into clusters came to, in everyday words (#275): how
    many of each, what sets them apart, and how far they are real."""
    sizes = [fmt_n(c) for c in np.bincount(labels)]
    clear = ("" if sil is None else " The groups are clear of one another." if sil >= 0.5 else " The groups run into one another at the edges." if sil >= 0.25
             else " The groups are barely there: take them as a handy way to cut these cases up, and not as kinds of case.")
    return f"The {fmt_n(n)} cases were sorted into {len(sizes)} groups, of {in_a_line(sizes, 6)}. They differ most on {in_a_line(r['variable'] for r in top)}.{clear}"


KEEP = "Save each case's cluster as a new variable"


@procedure(
    "kmeans", "classify", "K-means cluster analysis", "Can the cases be sorted into a number of groups that are alike?",
    slots=[Slot("vars", "Variables to cluster on", measures=NUM, min=1, max=100)],
    options=[Opt("k", "Number of clusters", "number", 3, min=2, max=20), Opt("standardise", "Standardise the variables first (recommended when their units differ)", "check", True),
             Opt("seed", "Random seed", "number", 1, min=0, max=999999), Opt("save", KEEP, "check", False), Opt("chart", "Chart of cluster profiles", "check", True)],
    weights="ignored",
    about="Sorts cases into the number of clusters you ask for, so that cases in a cluster are as alike as possible. Try a few numbers and compare the silhouette.",
)
def kmeans(ctx, slots, o):
    names = slots["vars"]
    k = int(o["k"])
    res = Result("K-means cluster analysis")
    df = ctx.frame(names, numeric=names)
    X = df[names].to_numpy(dtype="float64")
    if len(X) < k * 2:
        raise Problem("There are too few complete cases for that many clusters.")
    Z = standardise(X) if o["standardise"] else X
    if (kinds := len(np.unique(X, axis=0))) < k:
        raise Problem(f"These cases have only {kinds} different sets of values, so they cannot be sorted into {k} clusters.")
    found, rounds = best_of_ten(Z, k, int(o["seed"]))
    labels = by_size(found)
    rows = cluster_tables(ctx, res, names, X, labels, k)
    sil = silhouette(Z, labels, int(o["seed"]))
    total_ss = float(((Z - Z.mean(axis=0)) ** 2).sum())
    # Summed here from the memberships, about each cluster's own mean. The fit's own
    # figure (inertia_) is added up across threads, so its last digit can change from
    # one run to the next, and a result has to come out the same when it is run again.
    within = float(sum(((Z[labels == c] - Z[labels == c].mean(axis=0)) ** 2).sum() for c in range(k)))
    res.table("Fit", [col("within", "Within-cluster sum of squares"), col("share", "Variation between clusters", "pct"), col("sil", "Average silhouette", "num3"), col("iter", "Iterations", "int")],
              [{"within": within, "share": 100 * (1 - within / total_ss) if total_ss > 0 else None, "sil": sil, "iter": rounds}],
              ["The silhouette runs from −1 to 1: above about 0.5 the clusters are clear, below 0.25 they are barely there.", f"Seed {int(o['seed'])}; the best of 10 starts." + (" Variables standardised." if o["standardise"] else "")])
    top = sorted(rows, key=lambda r: -(r["eta"] or 0))[:3]
    res.plain(sorted_plain(len(X), labels, top, sil))
    res.sentence(f"The {len(X):,} cases were sorted into {k} clusters holding {', '.join(f'{c:,}' for c in np.bincount(labels))} cases" + (f" (average silhouette {fmt_num(sil)})" if sil is not None else "") + f". The clusters differed most on {', '.join(r['variable'] for r in top)}.")
    if o["chart"]:
        sizes = np.bincount(labels)
        res.chart(told(cluster_chart(ctx, names, standardise(X), labels, k),
                       f"{fmt_n(len(X))} cases sorted into {k} clusters of " + ", ".join(fmt_n(c) for c in sizes[:-1]) + f" and {fmt_n(sizes[-1])}",
                       f"The standardised mean of each of the {len(names)} variables in each cluster, largest cluster first. A bar above zero means the cluster scores above the overall average.",
                       n=len(X)))
    if not o["save"]:
        res.then(KEEP, options={"save": True})
    else:
        res.save = [{"name": "Cluster", "label": f"K-means cluster ({k})", "measure": "nominal", "values": pd.Series(labels + 1.0, index=df.index), "value_labels": {str(c + 1): f"Cluster {c + 1}" for c in range(k)}}]
    res.code = ctx.code_intro(names) + f"from sklearn.cluster import KMeans\nd = df[{names!r}].dropna()\nz = {'(d - d.mean()) / d.std()' if o['standardise'] else 'd'}\nkm = KMeans(n_clusters={k}, n_init=10, random_state={int(o['seed'])}).fit(z)\nprint(d.groupby(km.labels_).mean())\n"
    res.unsaid.append("which way of sorting is taken when two are exactly as good")
    return res


@procedure(
    "hierarchical", "classify", "Hierarchical cluster analysis", "How do the cases join up into groups, step by step?",
    slots=[Slot("vars", "Variables to cluster on", measures=NUM, min=1, max=100), Slot("label", "Label for each case", measures=("nominal", "ordinal", "scale"), types=("number", "text", "date"), min=0)],
    options=[Opt("method", "How clusters are joined", "select", "ward", (("ward", "Ward's method"), ("average", "Average linkage"), ("complete", "Complete linkage (furthest neighbour)"), ("single", "Single linkage (nearest neighbour)"))),
             Opt("k", "Number of clusters to cut into", "number", 3, min=2, max=20), Opt("standardise", "Standardise the variables first", "check", True),
             Opt("save", KEEP, "check", False), Opt("chart", "Dendrogram", "check", True)],
    weights="ignored",
    about="Joins the two most alike cases, then the next, until all are one tree (the dendrogram). For up to 3,000 cases; use k-means for more.",
)
def hierarchical(ctx, slots, o):
    from scipy.cluster.hierarchy import dendrogram, fcluster, linkage

    names = slots["vars"]
    lab = slots["label"][0] if slots["label"] else None
    k = int(o["k"])
    res = Result("Hierarchical cluster analysis")
    df = ctx.frame(names + ([lab] if lab else []), numeric=names)
    X = df[names].to_numpy(dtype="float64")
    n = len(X)
    most = memory.most_clustered()
    if n > most:
        raise Problem(f"This file has {n:,} complete cases, and on this computer hierarchical clustering takes up to {most:,}: "
                      f"it compares every pair of cases, which takes memory and time that grow with the square of the number. "
                      f"Use k-means, or select a sample of cases under Data.")
    if n < k + 1:
        raise Problem("There are too few complete cases for that many clusters.")
    Z = standardise(X) if o["standardise"] else X
    link = linkage(Z, method=o["method"], metric="euclidean")
    raw = fcluster(link, t=k, criterion="maxclust") - 1
    kk = int(raw.max()) + 1
    labels = by_size(raw)
    if n <= CHECKED_TWICE:
        # Where two pairs of cases are as far apart, the one the file comes to first joins first. So the same again from the end.
        back = fcluster(linkage(Z[::-1], method=o["method"], metric="euclidean"), t=k, criterion="maxclust")[::-1] - 1
        moved = otherwise(raw, back)
        if moved > n / 100:
            res.notice(f"Many of these cases are exactly as far apart as one another, so which join first depends on the order of the file. With the file the other way up, {moved:,} of the {n:,} cases ({100 * moved / n:.0f}%) would be in another cluster. "
                       "Groups that stand clear of one another do not move about like that, so do not make much of these.", "warn")
    rows = cluster_tables(ctx, res, names, X, labels, kk)
    last = link[-min(12, len(link)):][::-1]
    res.table("The last joins", [col("step", "Clusters left", "int"), col("height", "Distance at which they joined"), col("size", "Cases in the new cluster", "int")],
              [{"step": i + 1, "height": float(r[2]), "size": int(r[3])} for i, r in enumerate(last)], ["A big jump in distance between one row and the next suggests stopping before that join."])
    sil = silhouette(Z, labels, 1)
    res.plain(sorted_plain(n, labels, sorted(rows, key=lambda r: -(r["eta"] or 0))[:3], sil))
    res.sentence(f"Cut into {kk} clusters by {dict(ward='Ward’s method', average='average linkage', complete='complete linkage', single='single linkage')[o['method']]}, the {n:,} cases fell into groups of {', '.join(f'{c:,}' for c in np.bincount(labels))}"
                 + (f" (average silhouette {fmt_num(sil)})." if sil is not None else "."))
    if o["chart"]:
        case_labels = [str(ctx.vlabel(lab, v)) for v in df[lab]] if lab else [str(i + 1) for i in range(n)]
        dn = dendrogram(link, no_plot=True, truncate_mode="lastp" if n > 60 else None, p=40, labels=case_labels if n <= 60 else None)
        segs = [[[float(x), float(y)] for x, y in zip(ic, dc)] for ic, dc in zip(dn["icoord"], dn["dcoord"])]
        res.chart(told({"kind": "segments", "title": "Dendrogram", "y_label": "Distance", "segments": segs, "leaves": [str(l) for l in dn["ivl"]], "leaf_step": 10, "leaf_start": 5,
                   "cut": float((link[-kk, 2] + link[-kk + 1, 2]) / 2) if kk > 1 and len(link) >= kk else None,
                   "note": "Each bottom label in brackets is a branch holding that many cases." if n > 60 else ""},
                       f"{fmt_n(n)} cases joined up into {kk} clusters",
                       f"A tree of how the cases joined, from single cases at the bottom to one group at the top. The height of each join is the distance between the groups it joined, and a line marks the cut into {kk} clusters.",
                       n=n))
    if not o["save"]:
        res.then(KEEP, options={"save": True})
    else:
        res.save = [{"name": "Cluster", "label": f"Hierarchical cluster ({kk})", "measure": "nominal", "values": pd.Series(labels + 1.0, index=df.index), "value_labels": {str(c + 1): f"Cluster {c + 1}" for c in range(kk)}}]
    res.code = ctx.code_intro(names) + f"from scipy.cluster.hierarchy import fcluster, linkage\nd = df[{names!r}].dropna()\nz = {'(d - d.mean()) / d.std()' if o['standardise'] else 'd'}\nlink = linkage(z, method={o['method']!r})\nprint(pd.Series(fcluster(link, {k}, 'maxclust')).value_counts())\n"
    return res


# ---------------------------------------------------------------- discriminant analysis

def lda_classify(X: np.ndarray, means: np.ndarray, pooled: np.ndarray, priors: np.ndarray) -> np.ndarray:
    """The group each case is nearest to, by the linear discriminant rule
    with the pooled within-group covariance (as MASS::lda and SPSS)."""
    A = np.linalg.solve(pooled, means.T)                       # p x k
    scores = X @ A - 0.5 * np.einsum("kp,pk->k", means, A) + np.log(priors)
    return scores.argmax(axis=1)


@procedure(
    "discriminant", "classify", "Discriminant analysis", "Which measures best tell known groups apart, and how well?",
    slots=[Slot("group", "Groups", **CAT, most=20), Slot("vars", "Measures that might tell them apart", measures=NUM, min=1, max=100)],
    options=[Opt("chart", "Chart of the cases on the first two functions", "check", True),
             Opt("confusion", "Chart of who was classified where", "check", False, hint="Each actual group's cases as percentages across the groups they were put in, shaded so the correct ones on the diagonal stand out.")],
    weights="ignored",
    about="Linear discriminant analysis: the combinations of measures that separate the groups most, how significant each is, and how many cases they classify correctly (also leaving each case out in turn).",
)
def discriminant(ctx, slots, o):
    g_name, names = slots["group"][0], slots["vars"]
    res = Result("Discriminant analysis")
    df = ctx.frame([g_name] + names, numeric=names)
    levels = ctx.levels(g_name, df[g_name])
    k, p, n = len(levels), len(names), len(df)
    if k < 2:
        raise Problem(f"{ctx.short(g_name)} has only one group among the cases used.")
    if k > 20:
        raise Problem(f"{ctx.short(g_name)} has {k} groups; this takes up to 20.")
    codes = df[g_name].map({l: i for i, l in enumerate(levels)}).to_numpy()
    sizes = np.bincount(codes, minlength=k)
    if sizes.min() < 2 or n - k < p:
        raise Problem("Some group has too few cases for this many measures.")
    X = df[names].to_numpy(dtype="float64")
    labels = ctx.level_labels(g_name, levels)
    means = np.array([X[codes == i].mean(axis=0) for i in range(k)])
    Wm = sum((X[codes == i] - means[i]).T @ (X[codes == i] - means[i]) for i in range(k))
    Tm = (X - X.mean(axis=0)).T @ (X - X.mean(axis=0))
    Bm = Tm - Wm
    if np.linalg.matrix_rank(Wm) < p:
        spare = made_of_the_rest(X - means[codes])
        raise the_repeat(ctx, names[spare], "other measures") if spare is not None else Problem("Some measures repeat one another exactly within the groups. Take one out.")
    vals, vecs = np.linalg.eig(np.linalg.solve(Wm, Bm))
    idx = np.argsort(-vals.real)[: min(k - 1, p)]
    eig = np.clip(vals.real[idx], 0, None)
    V = vecs.real[:, idx]
    V = V / np.sqrt(np.einsum("ij,jk,ik->i", V.T, Wm / (n - k), V.T))          # within-group variance 1 on each function
    V = V * np.sign(V.sum(axis=0) + 1e-12)
    m = len(eig)
    frows = []
    for j in range(m):
        lam = float(np.prod(1 / (1 + eig[j:])))
        chi = -(n - 1 - (p + k) / 2) * math.log(lam)
        dfree = (p - j) * (k - j - 1)
        frows.append({"f": f"{j + 1}" if j == m - 1 else f"{j + 1} to {m}", "eig": eig[j], "pct": 100 * eig[j] / eig.sum() if eig.sum() > 0 else None, "canon": math.sqrt(eig[j] / (1 + eig[j])), "wilks": lam, "chi": chi, "df": dfree, "p": float(stats.chi2.sf(chi, dfree))})
    res.table("Group means", [col("group", ctx.short(g_name, 30), "text"), col("n", "N", "int")] + [col(f"v{j}", ctx.short(v, 24)) for j, v in enumerate(names)], [{"group": labels[i], "n": int(sizes[i]), **{f"v{j}": means[i, j] for j in range(p)}} for i in range(k)])
    res.table("Discriminant functions", [col("f", "Functions tested", "text"), col("eig", "Eigenvalue", "num4"), col("pct", "% of separation", "pct"), col("canon", "Canonical correlation", "num3"), col("wilks", "Wilks' lambda", "num4"), col("chi", "Chi-square"), col("df", "df", "int"), col("p", "p", "p")], frows,
              ["Eigenvalue, share and canonical correlation are for the first function named in each row; Wilks' lambda tests that function and all after it."])
    sd_within = np.sqrt(np.diag(Wm) / (n - k))
    std = V * sd_within[:, None]
    scores = (X - X.mean(axis=0)) @ V
    struct = np.array([[np.corrcoef(X[:, j] - means[codes, j], scores[:, f] - np.array([scores[codes == i, f].mean() for i in range(k)])[codes])[0, 1] for f in range(m)] for j in range(p)])
    res.table("Standardised coefficients and structure matrix", [col("variable", "", "text")] + [col(f"s{f}", f"Coefficient, function {f + 1}") for f in range(m)] + [col(f"r{f}", f"Correlation, function {f + 1}") for f in range(m)],
              [{"variable": ctx.short(v, 40), **{f"s{f}": std[j, f] for f in range(m)}, **{f"r{f}": struct[j, f] for f in range(m)}} for j, v in enumerate(names)],
              ["A coefficient shows a measure's own weight in the function; a correlation shows how closely the measure follows it. Signs depend on the direction of the function."])
    priors = sizes / n
    pred = lda_classify(X, means, Wm / (n - k), priors)
    pred_cv = np.empty(n, dtype=int)
    if n <= 3000:                                 # leave each case out in turn
        for i in range(n):
            g = codes[i]
            dev = X[i] - means[g]
            m_i = means.copy()
            m_i[g] = (sizes[g] * means[g] - X[i]) / (sizes[g] - 1)
            W_i = Wm - sizes[g] / (sizes[g] - 1) * np.outer(dev, dev)
            pred_cv[i] = lda_classify(X[i:i + 1], m_i, W_i / (n - 1 - k), priors)[0]
    else:                                         # ten folds
        fold = np.random.default_rng(1).permutation(n) % 10
        for f_ in range(10):
            tr = fold != f_
            m_f = np.array([X[tr & (codes == i)].mean(axis=0) for i in range(k)])
            W_f = sum((X[tr & (codes == i)] - m_f[i]).T @ (X[tr & (codes == i)] - m_f[i]) for i in range(k))
            pred_cv[~tr] = lda_classify(X[~tr], m_f, W_f / (tr.sum() - k), priors)
    crows = [{"group": labels[i], **{f"p{j}": int(np.sum((codes == i) & (pred == j))) for j in range(k)}, "right": 100 * float(np.mean(pred[codes == i] == i))} for i in range(k)]
    acc, acc_cv = 100 * float(np.mean(pred == codes)), 100 * float(np.mean(pred_cv == codes))
    res.table("Classification", [col("group", "Actual group", "text")] + [col(f"p{j}", f"Predicted {labels[j]}", "int") for j in range(k)] + [col("right", "% correct", "pct")], crows,
              [f"{acc:.1f}% of cases classified correctly; {acc_cv:.1f}% when each case is left out of the sums that classify it ({'leave-one-out' if n <= 3000 else 'ten-fold'}).", f"By chance alone (always guessing the biggest group): {100 * sizes.max() / n:.1f}%."])
    f1 = frows[0]
    best = names[int(np.argmax(np.abs(struct[:, 0])))]
    res.plain(f"Going by these measures, {acc_cv:.0f}% of cases could be put in the right group of {ctx.short(g_name, 40)}, against {100 * sizes.max() / n:.0f}% by always guessing the biggest. "
              + (f"{ctx.short(best, 40)} does most to tell the groups apart. " if significant(f1["p"]) else "") + chance(f1["p"], "difference between the groups"))
    res.sentence(f"The measures {'told' if significant(f1['p']) else 'did not significantly tell'} the groups of {ctx.short(g_name, 40)} apart, Wilks' Λ = {fmt_num(f1['wilks'], 3)}, χ²({f1['df']}) = {fmt_num(f1['chi'])}, {fmt_p(f1['p'])}. "
                 f"{acc_cv:.1f}% of cases were classified correctly on cross-validation (chance: {100 * sizes.max() / n:.1f}%), and {ctx.short(best, 40)} followed the first function most closely.")
    if o["chart"] and m >= 1:
        y2 = scores[:, 1] if m > 1 else np.zeros(n)
        res.chart(told(scatter_chart("Cases on the discriminant functions", scores[:, 0], y2, x_label="Function 1", y_label="Function 2" if m > 1 else "", groups=codes, group_names=labels),
                       f"The measures told the groups of {ctx.short(g_name, 40)} apart" if significant(f1["p"]) else f"No clear way to tell the groups of {ctx.short(g_name, 40)} apart on these measures",
                       f"Each case placed on the {'first two discriminant functions' if m > 1 else 'discriminant function'}, coloured by its group of {ctx.short(g_name, 40)}."
                       f" Groups that sit apart are easy to tell apart; {acc_cv:.1f}% of cases were classified correctly on cross-validation.", n=n))
    if o["confusion"]:
        res.chart(confusion_chart(codes, pred, [str(l) for l in labels]))
    res.code = ctx.code_intro([g_name] + names) + (
        f"from sklearn.discriminant_analysis import LinearDiscriminantAnalysis\nd = df[{[g_name] + names!r}].dropna()\nX, group = d[{names!r}], d[{g_name!r}]\nlda = LinearDiscriminantAnalysis().fit(X, group)\n"
        "within = (X - X.groupby(group).transform('mean')).T\nwithin = within @ within.T / (len(X) - group.nunique())  # the spread within the groups\n"
        "scale = np.sqrt(np.diag(lda.scalings_.T @ within @ lda.scalings_))\n"
        "print(lda.scalings_ / scale * np.sqrt(np.diag(within))[:, None])  # standardised coefficients; their signs are arbitrary\n"
        "print(lda.score(X, group))  # scikit-learn pools the covariance a little differently, so a case or two may differ\n")
    return res


# ---------------------------------------------------------------- decision tree

@procedure(
    "tree", "classify", "Decision tree", "What simple rules best predict an outcome?",
    slots=[Slot("dependent", "Outcome", measures=("nominal", "ordinal", "scale"), types=("number", "text")), Slot("covariates", "Predictors that are measures", measures=NUM, min=0, max=None),
           Slot("factors", "Predictors that are groups", measures=("nominal", "ordinal"), types=("number", "text"), min=0, max=None, most=30)],
    options=[Opt("kind", "The outcome is", "select", "auto", (("auto", "Decide from its measure"), ("class", "Categories (classification)"), ("number", "A measure (regression)"))),
             Opt("depth", "Deepest the tree may go", "number", 3, min=1, max=8), Opt("leaf", "Fewest cases in an end group", "number", 20, min=1, max=100000), Opt("seed", "Random seed", "number", 1, min=0, max=999999),
             Opt("diagram", "Tree diagram", "check", True, hint="The tree drawn as boxes and splits, when it ends in 32 groups or fewer."),
             Opt("confusion", "Chart of who was classified where (categories)", "check", False, hint="For an outcome in categories: each actual category's held-back cases as percentages across the categories the tree predicted for them.")],
    weights="ignored",
    about="A classification and regression tree (CART): splits the cases in two again and again by whichever predictor separates the outcome best. Accuracy is also checked on cases held back from building the tree.",
    one_of=ONE_PREDICTOR,
)
def tree(ctx, slots, o):
    from sklearn.model_selection import cross_val_predict
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

    y_name, covs, factors = slots["dependent"][0], slots["covariates"], slots["factors"]
    if not covs and not factors:
        raise Problem("Add at least one predictor.")
    res = Result("Decision tree")
    df = ctx.frame([y_name] + covs + factors, numeric=covs)
    n = len(df)
    if n < 4:
        raise Problem(f"Only {n} case{'' if n == 1 else 's'} {'has' if n == 1 else 'have'} every variable, too few to grow a tree and check it.")
    v = ctx.var(y_name)
    classify = o["kind"] == "class" or (o["kind"] == "auto" and (v["type"] == "text" or v.get("measure") != "scale"))
    cols, names, kinds = [], [], []
    for c in covs:
        cols.append(df[c].to_numpy(dtype="float64")); names.append(ctx.short(c, 40)); kinds.append(("num", c, None))
    for f in factors:
        levels = ctx.levels(f, df[f])
        if len(levels) > 30:
            raise Problem(f"{ctx.short(f)} has {len(levels)} categories; a tree here takes up to 30 per predictor.")
        if len(levels) == 2:
            cols.append((df[f] == levels[1]).to_numpy(dtype="float64")); names.append(ctx.short(f, 40)); kinds.append(("two", f, levels))
        else:
            for l in levels:
                cols.append((df[f] == l).to_numpy(dtype="float64")); names.append(f"{ctx.short(f, 40)} = {ctx.vlabel(f, l)}"); kinds.append(("is", f, l))
    X = np.column_stack(cols)
    leaf = int(min(o["leaf"], max(1, n // 4)))
    if classify:
        levels = ctx.levels(y_name, df[y_name])
        if len(levels) > 20:
            raise Problem(f"{ctx.short(y_name)} has {len(levels)} categories; choose “A measure” for the outcome, or combine categories.")
        y = df[y_name].map({l: i for i, l in enumerate(levels)}).to_numpy()
        if n == len(levels):
            raise Problem(f"Every case has a {ctx.short(y_name)} of its own, so there is no category to predict. Choose “A measure” for the outcome if it is one.")
        ylab = ctx.level_labels(y_name, levels)
        model = DecisionTreeClassifier(max_depth=int(o["depth"]), min_samples_leaf=leaf, random_state=int(o["seed"]))
    else:
        if v["type"] != "number":
            raise Problem(f"{ctx.short(y_name)} is text, so it can only be predicted as categories.")
        y = df[y_name].to_numpy(dtype="float64")
        model = DecisionTreeRegressor(max_depth=int(o["depth"]), min_samples_leaf=leaf, random_state=int(o["seed"]))
    model.fit(X, y)
    t = model.tree_

    def rule(j: int, right: bool) -> str:
        kind, var, extra = kinds[t.feature[j]]
        if kind == "num":
            return f"{names[t.feature[j]]} {'>' if right else '≤'} {as_named(float(f"{t.threshold[j]:.4g}"))}"
        if kind == "two":
            return f"{names[t.feature[j]]} = {ctx.vlabel(var, extra[1] if right else extra[0])}"
        return f"{ctx.short(var, 40)} {'=' if right else '≠'} {ctx.vlabel(var, extra)}"

    rows = []
    shape = {}                                    # node -> its box in the diagram

    def walk(node: int, depth: int, text: str):
        cnt = int(t.n_node_samples[node])
        is_leaf = t.children_left[node] == -1
        row = {"node": (" " * depth) + (text or "All cases"), "n": cnt, "pct": 100 * cnt / n, "end": "Yes" if is_leaf else ""}
        if classify:
            dist = t.value[node][0]
            dist = dist / dist.sum()
            row.update(pred=ylab[int(np.argmax(dist))], share=100 * float(dist.max()))
        else:
            row.update(pred_num=float(t.value[node][0][0]))
        rows.append(row)
        shape[node] = {"rule": text, "n": cnt, "pct": 100 * cnt / n, "label": str(row["pred"]) if classify else fmt_num(row["pred_num"]),
                       **({"share": row["share"]} if classify else {}), "children": []}
        if node:
            shape[parent[node]]["children"].append(shape[node])
        if not is_leaf:
            walk(t.children_left[node], depth + 1, rule(node, False))
            walk(t.children_right[node], depth + 1, rule(node, True))

    parent = {int(c): j for j in range(t.node_count) for c in (t.children_left[j], t.children_right[j]) if c != -1}
    walk(0, 0, "")
    tcols = [col("node", "Rule", "text"), col("n", "N", "int"), col("pct", "% of cases", "pct")] + ([col("pred", "Predicted", "text"), col("share", "% in that category", "pct")] if classify else [col("pred_num", f"Mean of {ctx.short(y_name, 24)}")]) + [col("end", "End group", "text")]
    res.table("The tree", tcols, rows, ["Each indented row splits the row above it. Read down to an end group to get its rule."])
    imp = sorted(zip(model.feature_importances_, names), reverse=True)
    if imp[0][0] > 0:              # a split can be made that improves on nothing
        res.table("Importance of each predictor", [col("variable", "", "text"), col("imp", "Importance", "pct")], [{"variable": nm, "imp": 100 * float(v_)} for v_, nm in imp if v_ > 0], ["Shares of the tree's total improvement; they add up to 100."])
    folds = min(10, n // max(leaf, 1), n) if n >= 20 else 2
    folds = max(2, min(folds, 10, int(np.bincount(y).max()) if classify else 10))       # no more parts than cases in the largest category
    pred, pred_cv = model.predict(X), cross_val_predict(model, X, y, cv=folds)
    if classify:
        acc, acc_cv, base = 100 * float(np.mean(pred == y)), 100 * float(np.mean(pred_cv == y)), 100 * float(np.bincount(y).max() / n)
        res.table("Accuracy", [col("what", "", "text"), col("value", "% correct", "pct")], [{"what": "On the cases the tree was built from", "value": acc}, {"what": f"On cases held back ({folds}-fold cross-validation)", "value": acc_cv}, {"what": "Always guessing the commonest category", "value": base}])
        if o["confusion"]:
            res.chart(confusion_chart(y, pred_cv, [str(l) for l in ylab], what="held-back cases"))
        if t.n_leaves > 1:
            common, first = ylab[int(np.argmax(np.bincount(y)))], ctx.short(kinds[t.feature[0]][1], 40)
            res.plain(f"From these, {acc_cv:.0f}% of cases can be put in the right group of {ctx.short(y_name, 40)}, against {base:.0f}% by always guessing “{common}”. {as_said(first)[0]} tells them apart first." if acc_cv >= base + 1 else
                      f"These do not help to say who is in which group of {ctx.short(y_name, 40)}: {acc_cv:.0f}% of cases are put in the right one, and always guessing “{common}” would be right for {base:.0f}%.")
        res.sentence(f"The tree found no split worth making: nothing here helps to predict {ctx.short(y_name, 40)}." if t.n_leaves == 1 else f"A tree with {int(t.n_leaves)} end groups predicted {ctx.short(y_name, 40)} correctly for {acc_cv:.1f}% of held-back cases (against {base:.1f}% by guessing the commonest category). The first split was on {names[t.feature[0]] if t.feature[0] >= 0 else 'nothing'}.")
    else:
        sst = float(((y - y.mean()) ** 2).sum())
        r2, r2_cv = 1 - float(((y - pred) ** 2).sum()) / sst, 1 - float(((y - pred_cv) ** 2).sum()) / sst
        res.table("Accuracy", [col("what", "", "text"), col("value", "R squared", "num3")], [{"what": "On the cases the tree was built from", "value": r2}, {"what": f"On cases held back ({folds}-fold cross-validation)", "value": r2_cv}])
        if t.n_leaves > 1:
            res.plain(f"These account for about {100 * r2_cv:.0f}% of the differences in {as_said(ctx.short(y_name, 40))[0]} from case to case. {as_said(ctx.short(kinds[t.feature[0]][1], 40))[0]} tells them apart first." if r2_cv >= 0.01 else
                      f"These say next to nothing about {ctx.short(y_name, 40)}: a tree grown on some of the cases does no better on the rest than giving everyone the average.")
        res.sentence(f"The tree found no split worth making: nothing here helps to predict {ctx.short(y_name, 40)}." if t.n_leaves == 1 else f"A tree with {int(t.n_leaves)} end groups explained {100 * max(r2_cv, 0):.1f}% of the variation in {ctx.short(y_name, 40)} among held-back cases. The first split was on {names[t.feature[0]] if t.feature[0] >= 0 else 'nothing'}.")
    if o["diagram"] and 2 <= t.n_leaves <= 32:
        first = names[t.feature[0]]
        res.chart(told({"kind": "tree", "title": f"Tree for {ctx.short(y_name, 40)}", "root": shape[0],
                        "what": f"% {ctx.short(y_name, 24)} in the commonest category" if classify else f"Mean {ctx.short(y_name, 24)}", "classify": classify},
                       f"The first split was on {first}; the tree ends in {int(t.n_leaves)} groups",
                       f"A tree diagram read from the top: every box is a group of cases, with its {'predicted category and the share of its cases in it' if classify else 'mean of ' + ctx.short(y_name, 40)}, "
                       f"its number of cases and its share of all {fmt_n(n)}. Each split is labelled with its rule, and the {int(t.n_leaves)} boxes at the bottom are the end groups.",
                       n=n))
    used = [(nm, 100 * float(v_)) for v_, nm in imp if v_ > 0]
    if used:
        res.chart(told(bar_chart("Importance of each predictor", [nm for nm, v_ in used][:15], [{"name": "Importance", "values": [v_ for nm, v_ in used][:15]}], suffix="%", horizontal=True, decimals=1),
                       f"{used[0][0]} did most of the tree's work ({used[0][1]:.1f}%)",
                       "Each predictor's share of the tree's total improvement, adding up to 100%: " + listed(used) + ".",
                       n=n))
    res.code = ctx.code_intro([y_name] + covs + factors) + (f"from sklearn.tree import {'DecisionTreeClassifier' if classify else 'DecisionTreeRegressor'}, export_text\nd = df[{[y_name] + covs + factors!r}].dropna()\nX = pd.get_dummies(d[{covs + factors!r}], columns={factors!r})\n"
                                                             f"model = {'DecisionTreeClassifier' if classify else 'DecisionTreeRegressor'}(max_depth={int(o['depth'])}, min_samples_leaf={leaf}, random_state={int(o['seed'])}).fit(X, d[{y_name!r}])\nprint(export_text(model, feature_names=list(X.columns)))\n")
    return res


# ---------------------------------------------------------------- ROC curve

def delong_variance(y: np.ndarray, score: np.ndarray) -> float:
    """DeLong's variance of the area under one ROC curve."""
    pos, neg = score[y == 1], score[y == 0]
    m, n = len(pos), len(neg)
    order_all = stats.rankdata(np.r_[pos, neg])
    v10 = (order_all[:m] - stats.rankdata(pos)) / n
    v01 = 1 - (order_all[m:] - stats.rankdata(neg)) / m
    return float(v10.var(ddof=1) / m + v01.var(ddof=1) / n)


@procedure(
    "roc", "classify", "ROC curve", "How well does a score or test pick out the cases with an outcome?",
    slots=[Slot("tests", "Score or test result", measures=NUM, max=6), Slot("state", "Outcome (two categories)", **CAT)],
    options=[Opt("event", "Category the score should pick out (empty: read from the words, or the higher one)", "text", "", levels_of="state"), Opt("chart", "ROC curve", "check", True)],
    weights="ignored",
    about="The area under the curve with DeLong's confidence interval, and the cut-off that best balances sensitivity and specificity (Youden's index).",
)
def roc(ctx, slots, o):
    tests, state = slots["tests"], slots["state"][0]
    res = Result("ROC curve")
    rows, curves, areas = [], [], []
    for name in res.each(tests, ctx.short):
        df = ctx.frame([name, state], numeric=[name])
        y, yes, no = binary_outcome(ctx, df, state, o["event"])
        s = df[name].to_numpy(dtype="float64")
        a = auc(y, s)
        flipped = a < 0.5
        areas.append(f"print({name!r}, roc_auc_score(d[{state!r}] == {target(df[state], y == 1)}, {'-' if flipped else ''}d[{name!r}]))" + ("  # lower scores go with it, so the sign is turned" if flipped else ""))
        if flipped:
            s, a = -s, 1 - a
        se = math.sqrt(delong_variance(y, s))
        z = (a - 0.5) / se if se > 0 else float("nan")
        pts = roc_points(y, s, limit=100000)
        thr = np.r_[np.inf, np.sort(np.unique(s))[::-1]]
        j = np.array([tp - fp for fp, tp in pts])
        best = int(np.argmax(j))
        cut = thr[best] if best < len(thr) else float("nan")
        none = not math.isfinite(cut) or j[best] <= 1e-9           # no line does better than calling every case the same
        rows.append({"test": ctx.short(name, 40), "auc": a, "se": se, "lo": max(0.0, a - 1.959964 * se), "hi": min(1.0, a + 1.959964 * se), "p": float(2 * stats.norm.sf(abs(z))), "n1": int(y.sum()), "n0": int(len(y) - y.sum()),
                     "cut": None if none else float(-cut if flipped else cut), "_word": None, "dir": None if none else "at or below" if flipped else "at or above", "sens": None if none else 100 * pts[best][1], "spec": None if none else 100 * (1 - pts[best][0]), "_yes": yes})
        thin = roc_points(y, s)
        curves.append({"name": ctx.short(name, 30), "points": thin, "best": pts[best], "cut": rows[-1]["cut"]})           # None where no line is worth drawing
        word = rows[-1]["_word"] = "outstanding" if a >= 0.9 else "excellent" if a >= 0.8 else "acceptable" if a >= 0.7 else "poor" if a >= 0.6 else "little better than chance"
        r = rows[-1]
        r["_told"] = told_apart = not se > 0 or significant(r["p"])
        res.plain(f"Take one “{yes}” case and one other: {ctx.short(name, 40)} is {'lower' if flipped else 'higher'} for the “{yes}” case {round(100 * a)} times in 100, where 50 would be no better than tossing a coin. "
                  + ("" if told_apart or none or round(100 * a) <= 50 else chance(r["p"], "lead over tossing a coin") + " ")
                  + ("No dividing line picks them out any better than that." if none else
                     f"The dividing line that does best is {as_named(r['cut'])} or {'below' if flipped else 'above'}: it finds {r['sens']:.0f}% of the “{yes}” cases, and wrongly picks {100 - r['spec']:.0f}% of the others."))
        res.sentence((f"{ctx.short(name, 40)} picked out “{yes}” with {word} accuracy" if told_apart else f"{ctx.short(name, 40)} was not shown to pick out “{yes}” any better than chance would") + f", AUC = {fmt_num(a, 3)}, 95% CI [{fmt_num(rows[-1]['lo'], 3)}, {fmt_num(rows[-1]['hi'], 3)}]" + (f", {fmt_p(rows[-1]['p'])}. " if se > 0 else ". ")
                     + ("No cut-off did better than chance." if none else f"The best cut-off {'was' if told_apart else 'here was'} a score {r['dir']} {as_named(r['cut'])} (sensitivity {r['sens']:.1f}%, specificity {r['spec']:.1f}%).") + (" Lower scores went with the outcome." if flipped else ""))
    first = next((i for i, b in enumerate(res.blocks) if not b.get("plain")), 0)             # the tables follow the plain words
    res.blocks.insert(first, Result("").table("Area under the curve", [col("test", "", "text"), col("auc", "AUC", "num4"), col("se", "Std. error", "num4"), col("lo", "95% CI from", "num4"), col("hi", "to", "num4"), col("p", "p (against 0.5)", "p"), col("n1", f"With the outcome", "int"), col("n0", "Without", "int")],
                                          [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows], [f"Picking out {ctx.short(state, 40)} = {rows[0]['_yes']}. Standard errors by DeLong's method."]).blocks[0])
    res.blocks.insert(first + 1, Result("").table("Best cut-off (Youden's index)", [col("test", "", "text"), col("dir", "Positive when the score is", "text"), col("cut", "Cut-off", "auto"), col("sens", "Sensitivity", "pct"), col("spec", "Specificity", "pct")],
                                          [{k: r[k] for k in ("test", "dir", "cut", "sens", "spec")} for r in rows], ["The cut-off where sensitivity plus specificity is highest. Whether that balance suits depends on the cost of each kind of mistake."]).blocks[0])
    if o["chart"]:
        grid = [i / 100 for i in range(101)]
        series = [{"name": c["name"], "values": [float(np.interp(g, [p[0] for p in c["points"]], [p[1] for p in c["points"]])) for g in grid]} for c in curves]
        series.append({"name": "Chance", "values": grid, "dashed": True})
        top = max(rows, key=lambda r: r["auc"])
        marked = [{"series": c["name"], "x": float(c["best"][0]), "y": float(c["best"][1]), "label": f"Cut-off {as_named(c['cut'])}"} for c in curves if c["cut"] is not None]
        lines = [r for r in rows if r["cut"] is not None]
        res.chart(told(line_chart("ROC curve", grid, series, x_label="1 − specificity", y_label="Sensitivity", numeric_x=True, studio=False, y_min=0, y_max=1, points=marked),
                       (f"{top['test']} {'picked out' if top['_told'] else 'was not shown to pick out'} “{top['_yes']}” {'with ' + top['_word'] + ' accuracy' if top['_told'] else 'better than chance'} (AUC = {fmt_num(top['auc'], 3)})" if len(rows) == 1
                        else f"Of the {len(rows)} scores, {top['test']} had the largest area under the curve ({fmt_num(top['auc'], 3)})"),
                       f"The share of “{top['_yes']}” cases picked out (sensitivity) against the share of others wrongly picked out, at every cut-off"
                       + (f", for each of the {len(rows)} scores" if len(rows) > 1 else "") + ". The dashed line is chance; a curve nearer the top left picks out the cases better. "
                       + ("The marked point" + ("s are" if len(lines) > 1 else " is") + " the best cut-off by Youden's index: " if lines else "No cut-off did better than chance") + "; ".join(f"{r['test']} {r['dir']} {as_named(r['cut'])} (sensitivity {r['sens']:.1f}%, specificity {r['spec']:.1f}%)" for r in lines) + ".",
                       n=top["n1"] + top["n0"] if len(rows) == 1 else None))
    res.code = ctx.code_intro(tests + [state]) + "from sklearn.metrics import roc_auc_score\n" + "".join(
        f"d = df[[{t!r}, {state!r}]].dropna()\n{area}\n" for t, area in zip(tests, areas))
    return res
