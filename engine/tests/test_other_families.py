"""Non-parametric tests, scales, classification, survival, time series,
missing data, power, meta-analysis and matching, checked against R."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from conftest import Study, data, ref
from test_compare import KNOWN, close

from tally_engine.datasets import Problem
from tally_engine.models import fit_ols
from tally_engine.procedures import run as run_procedure
from tally_engine.procedures.missing import filled_in, rubin


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def near(a, b, tol):
    assert abs(a - b) <= tol, (a, b)


# ---------------------------------------------------------------- non-parametric

def test_goodness_of_fit(s):
    r = ref("nonparametric")
    t = s.run("chisquare_gof", vars=["transport"]).table("Test")["rows"][0]
    close(t["chi"], r["gof"]); close(t["p"], r["gof_p"])
    t = s.run("chisquare_gof", {"expected": "20, 50, 10, 20"}, vars=["transport"]).table("Test")["rows"][0]
    close(t["chi"], r["gof2"]); close(t["p"], r["gof2_p"])
    with pytest.raises(Exception, match="give 4 expected shares"):
        s.run("chisquare_gof", {"expected": "1, 2"}, vars=["transport"])


def test_binomial(s):
    r = ref("nonparametric")
    t = s.run("binomial_test", {"proportion": 0.6}, vars=["satisfied"]).table("Test")["rows"][0]
    close(t["p"], r["binom_p"]); close(t["lo"], 100 * r["binom_lo"]); close(t["hi"], 100 * r["binom_hi"])


def test_runs_and_normality(s):
    r = ref("nonparametric")
    t = s.run("runs_test", vars=["score1"]).table("Runs test")["rows"][0]
    assert t["runs"] == r["runs"]; close(t["z"], r["runs_z"])
    t = s.run("normality", vars=["score1"]).table("Tests of normality")["rows"][0]
    close(t["ks"], r["lillie_D"]); close(t["sw"], r["shapiro_W"], 1e-5); close(t["sw_p"], r["shapiro_p"], 1e-3)


def test_mann_whitney(s):
    r = ref("nonparametric")
    out = s.run("mann_whitney", vars=["score1"], by=["gender"])
    t = out.table("Test")["rows"][0]
    n = [x["n"] for x in out.table("by Gender")["rows"]]
    assert min(r["mw_W"], n[0] * n[1] - r["mw_W"]) == pytest.approx(t["u"])
    close(t["p"], r["mw_p"])


def test_kruskal_wallis_and_dunn(s):
    r = ref("nonparametric")
    out = s.run("kruskal_wallis", vars=["score1"], by=["region"])
    t = out.table("Test")["rows"][0]
    close(t["h"], r["kw_H"]); close(t["p"], r["kw_p"])
    pair = out.row("Dunn", a="North", b="South")
    close(abs(pair["z"]), abs(r["dunn_z_1_2"])); close(pair["p_raw"], r["dunn_p_1_2"])
    close(out.row("Dunn", a="North", b="West")["p"], r["dunn_padj_1_4"])


def test_median_test(s):
    r = ref("nonparametric")
    t = s.run("median_test", vars=["score1"], by=["region"]).table("Test")["rows"][0]
    close(t["chi"], r["median_chi"]); close(t["p"], r["median_p"])


def test_wilcoxon_and_friedman(s):
    r = ref("nonparametric")
    out = s.run("wilcoxon", first=["score1"], second=["score2"])
    ranks = out.table("Ranks")["rows"]
    close(ranks[1]["sum"], r["wilcoxon_V"]); close(out.table("Test")["rows"][0]["p"], r["wilcoxon_p"])
    t = s.run("friedman", measures=["score1", "score2", "score3"]).table("Test")["rows"][0]
    close(t["chi"], r["friedman"]); close(t["p"], r["friedman_p"])


def test_cochran_and_mcnemar(study):
    r = ref("nonparametric")
    b = study(data("binary"))
    t = b.run("cochran_q", measures=["a", "b", "c"]).table("Test")["rows"][0]
    close(t["q"], r["cochran_q"]); close(t["p"], r["cochran_p"])
    t = b.run("mcnemar", first=["a"], second=["b"]).table("Test")["rows"][0]
    close(t["chi"], r["mcnemar"]); close(t["p"], r["mcnemar_p"])


# ---------------------------------------------------------------- scales

ITEMS = ["q1", "q2", "q3", "q4", "q5", "q6"]


def test_reliability(s):
    r = ref("scale")
    out = s.run("reliability", items=["q1", "q2", "q3"])
    t = out.table("Reliability")["rows"][0]
    close(t["alpha"], r["alpha"]); close(t["std"], r["std_alpha"])
    rows = out.table("What each item adds")["rows"]
    for row, rd, ad in zip(rows, r["r_drop"], r["alpha_drop"]):
        close(row["r"], rd); close(row["alpha"], ad)


def test_reliability_reverses_items(s):
    plain = s.run("reliability", items=["q1", "q2", "q3"]).table("Reliability")["rows"][0]["alpha"]
    flipped = s.run("reliability", {"reverse": "q2"}, items=["q1", "q2", "q3"])
    assert flipped.table("Reliability")["rows"][0]["alpha"] < plain
    assert any("runs against the rest" in n for n in flipped.notices())


def loadings(out, title, names):
    rows = {r["variable"]: r for r in out.table(title)["rows"]}
    return np.array([[abs(rows[n]["f0"] or 0), abs(rows[n]["f1"] or 0)] for n in names])


def same_up_to_order(mine, theirs, tol):
    theirs = np.array(theirs)
    assert min(np.abs(mine - theirs).max(), np.abs(mine - theirs[:, ::-1]).max()) < tol, (mine, theirs)


def test_principal_components(s):
    r = ref("scale")
    out = s.run("factor", {"hide": 0, "count": "fixed", "n": 2}, vars=ITEMS)
    check = out.table("suit factoring")["rows"][0]
    close(check["kmo"], r["kmo"]); close(check["chi"], r["bartlett"]); assert check["df"] == r["bartlett_df"]
    var = out.table("Variance explained")["rows"]
    for row, e in zip(var, r["eigen"]):
        close(row["eig"], e)
    close(var[0]["rot"], r["pca_ss"][0], 1e-5); close(var[1]["rot"], r["pca_ss"][1], 1e-5)
    same_up_to_order(loadings(out, "Rotated loadings", ITEMS), r["pca_loadings"], 1e-5)
    for row, h in zip(sorted(out.table("Rotated loadings")["rows"], key=lambda x: x["variable"]), r["pca_h2"]):
        close(row["h2"], h)
    assert out.charts()[0]["title"] == "Scree plot"


def test_principal_axis_factoring(s):
    r = ref("scale")
    out = s.run("factor", {"method": "paf", "hide": 0, "count": "fixed", "n": 2}, vars=ITEMS)
    same_up_to_order(loadings(out, "Rotated loadings", ITEMS), r["paf_loadings"], 1e-5)
    for row, h in zip(sorted(out.table("Rotated loadings")["rows"], key=lambda x: x["variable"]), r["paf_h2"]):
        close(row["h2"], h, 1e-5)


def test_oblique_rotation(s):
    r = ref("scale")
    out = s.run("factor", {"rotation": "oblimin", "hide": 0, "count": "fixed", "n": 2}, vars=ITEMS)
    same_up_to_order(loadings(out, "Pattern matrix", ITEMS), np.abs(r["oblimin_loadings"]), 1e-4)
    near(out.table("Correlations between")["rows"][0]["f1"], r["oblimin_phi"], 1e-4)        # its sign too
    for rotation in ("oblimin", "promax"):
        # A factor correlates 1 with itself, and the loadings with the correlations give back what the variables share.
        out = s.run("factor", {"rotation": rotation, "hide": 0, "count": "fixed", "n": 2}, vars=ITEMS)
        related = np.array([[row["f0"], row["f1"]] for row in out.table("Correlations between")["rows"]])
        assert np.abs(np.diag(related) - 1).max() < 1e-9, related
        rows = out.table("Pattern matrix")["rows"]
        L = np.array([[row["f0"], row["f1"]] for row in rows])
        assert np.abs(np.diag(L @ related @ L.T) - [row["h2"] for row in rows]).max() < 1e-9
    promax = s.run("factor", {"rotation": "promax", "hide": 0, "count": "fixed", "n": 2}, vars=ITEMS)
    assert 0.05 < abs(promax.table("Correlations between")["rows"][0]["f1"]) < 0.6


def test_factor_scores_are_saved(s):
    out = s.run_keeping("factor", {"save": True, "count": "fixed", "n": 2}, vars=ITEMS)
    assert out.result["saved"] == ["PC1", "PC2"]
    frame = s.files.read_frame(s.files.read_meta(s.meta["id"]))
    scores = frame[["PC1", "PC2"]].dropna()
    assert len(scores) == ref("scale", "n") and abs(scores["PC1"].mean()) < 1e-9 and abs(scores["PC1"].corr(scores["PC2"])) < 1e-6


def test_loadings_heat_map_follows_the_loadings_table(s):
    out = s.run("factor", {"loadings": True, "hide": 0, "count": "fixed", "n": 2}, vars=ITEMS)
    heat = next(c for c in out.charts() if c["kind"] == "heat")
    rows = out.table("Rotated loadings")["rows"]
    assert heat["rows"] == [r["variable"] for r in rows] and heat["cols"] == ["Component 1", "Component 2"]
    assert all(abs(h[0] - r["f0"]) < 1e-12 for h, r in zip(heat["values"], rows)) and heat["min"] == -1 and "scale" not in heat


def test_biplot_places_scores_and_scaled_loadings(s):
    out = s.run_keeping("factor", {"biplot": True, "save": True, "count": "fixed", "n": 2}, vars=ITEMS)
    chart = next(c for c in out.charts() if c.get("arrows"))
    frame = s.files.read_frame(s.files.read_meta(s.meta["id"]))[["PC1", "PC2"]].dropna()
    assert [round(v, 9) for v in chart["points"][0]] == [round(v, 9) for v in frame.iloc[0].tolist()]
    rows = {r["variable"]: r for r in s.run("factor", {"hide": 0, "count": "fixed", "n": 2}, vars=ITEMS).table("Rotated loadings")["rows"]}
    ratio = [a["x"] / rows[a["name"]]["f0"] for a in chart["arrows"]] + [a["y"] / rows[a["name"]]["f1"] for a in chart["arrows"]]
    assert max(ratio) - min(ratio) < 1e-9 and "multiplied by" in chart["note"]


def test_correspondence(s):
    r = ref("correspondence")
    out = s.run("correspondence", row=["region"], column=["transport"])
    dims = out.table("Dimensions")["rows"]
    for row, sv in zip(dims, r["sv"]):
        close(row["sv"], sv)
    rows = out.table("Row points")["rows"]
    for row, c, m in zip(rows, r["row1"], r["mass"]):
        close(abs(row["d0"]), c); close(row["mass"], m)
    for row, c in zip(out.table("Column points")["rows"], r["col1"]):
        close(abs(row["d0"]), c)


# ---------------------------------------------------------------- classify

def test_discriminant(s):
    r = ref("classify")
    out = s.run("discriminant", group=["region"], vars=["score1", "score2", "age"])
    f = out.table("Discriminant functions")["rows"]
    close(f[0]["wilks"], r["wilks"])
    coef = out.table("Standardised coefficients")
    notes = out.table("Classification")["footnotes"][0]
    assert f"{100 * r['lda_acc']:.1f}% of cases classified correctly" in notes and f"{100 * r['lda_cv']:.1f}% when each case is left out" in notes
    assert len(coef["rows"]) == 3
    chart = s.run("discriminant", {"confusion": True}, group=["region"], vars=["score1", "score2", "age"]).charts()[-1]
    table = out.table("Classification")["rows"]
    assert chart["scale"] == "sequential" and chart["min"] == 0 and chart["max"] == 100
    for row, cells in zip(table, chart["values"]):
        total = sum(v for k, v in row.items() if k.startswith("p"))
        assert all(abs(cells[j] - 100 * row[f"p{j}"] / total) < 1e-9 for j in range(len(cells)))
        assert abs(cells[table.index(row)] - row["right"]) < 1e-9


def test_roc(s):
    r = ref("classify")
    row = s.run("roc", tests=["score1"], state=["satisfied"]).table("Area under")["rows"][0]
    close(row["auc"], r["auc"]); close(row["se"], r["auc_se"])
    out = s.run("roc", tests=["score1", "score2"], state=["satisfied"])
    cut = out.table("Best cut-off")["rows"]
    marked = out.charts()[0]["points"]
    assert [m["series"] for m in marked] == ["score1", "score2"] and [m["label"] for m in marked] == [f"Cut-off {c['cut']:g}" for c in cut]
    for m, c in zip(marked, cut):
        assert abs(m["y"] - c["sens"] / 100) < 1e-9 and abs(1 - m["x"] - c["spec"] / 100) < 1e-9


def test_clusters(s, study):
    r = ref("classify")
    out = s.run("kmeans", {"k": 3}, vars=["score1", "score2", "age"])
    fit = out.table("Fit")["rows"][0]
    close(fit["within"], r["kmeans_within"], 2e-3)
    sizes = sorted((x["n"] for x in out.table("Cluster sizes")["rows"][:-1]), reverse=True)
    assert sum(sizes) == r["n"] and max(abs(a - b) for a, b in zip(sizes, r["kmeans_sizes"])) <= 6
    first = data("study").dropna(subset=["score1", "score2", "score3", "age"]).head(200)
    h = study(first).run("hierarchical", {"k": 3}, vars=["score1", "score2", "age"])
    assert sorted((x["n"] for x in h.table("Cluster sizes")["rows"][:-1]), reverse=True) == r["hclust_sizes"]
    for row, height in zip(h.table("last joins")["rows"], r["hclust_top"]):
        close(row["height"], height)
    assert h.charts()[0]["kind"] == "segments"


def test_cluster_membership_is_saved(s):
    out = s.run_keeping("kmeans", {"k": 3, "save": True}, vars=["score1", "age"])
    assert out.result["saved"] == ["Cluster"]
    meta = s.files.read_meta(s.meta["id"])
    var = [v for v in meta["variables"] if v["name"] == "Cluster"][0]
    assert var["measure"] == "nominal" and var["values"]["1"] == "Cluster 1"


def test_a_file_that_lost_rows_keeps_its_values(study):
    kept = data("study").dropna(subset=["score2", "age"])            # row numbers now have gaps
    made = study(kept)
    frame = made.files.read_frame(made.meta)
    assert len(frame) == len(kept) and frame["score2"].notna().all() and frame["score1"].tolist() == kept["score1"].tolist()


def test_tree(s):
    out = s.run("tree", {"depth": 2}, dependent=["satisfied"], covariates=["age", "score1"], factors=["gender", "region"])
    assert out.table("The tree")["rows"][0]["node"] == "All cases" and out.table("Accuracy")["rows"][0]["value"] > 50
    reg = s.run("tree", {"depth": 2}, dependent=["score2"], covariates=["score1", "age"])
    assert reg.table("Accuracy")["rows"][0]["value"] > 0.4        # score2 was made from score1
    out = s.run("tree", {"depth": 2, "confusion": True}, dependent=["satisfied"], covariates=["age", "score1"])
    diagram, conf = (next(c for c in out.charts() if c["kind"] == k) for k in ("tree", "heat"))
    leaves, stack = [], [diagram["root"]]
    while stack:
        node = stack.pop()
        stack.extend(node["children"])
        if not node["children"]:
            leaves.append(node)
        else:
            assert sum(c["n"] for c in node["children"]) == node["n"] and len(node["children"]) == 2
    ends = [r for r in out.table("The tree")["rows"] if r["end"] == "Yes"]
    assert diagram["kind"] == "tree" and sorted(x["n"] for x in leaves) == sorted(r["n"] for r in ends) and diagram["root"]["n"] == out.table("The tree")["rows"][0]["n"]
    assert conf["kind"] == "heat" and conf["scale"] == "sequential" and all(abs(sum(r) - 100) < 1e-9 for r in conf["values"])
    assert [c["kind"] for c in s.run("tree", {"depth": 2, "confusion": True}, dependent=["score2"], covariates=["score1"]).charts()] == ["tree", "bar"]


# ---------------------------------------------------------------- survival

def test_kaplan_meier(s):
    r = ref("survival")
    out = s.run("kaplan_meier", time=["time"], event=["event"])
    row = out.table("Summary")["rows"][0]
    assert (row["n"], row["events"]) == (r["n"], r["events"])
    close(row["median"], r["median"]); close(row["lo"], r["median_lo"]); close(row["hi"], r["median_hi"]); close(row["rmean"], r["rmean"])
    g = s.run("kaplan_meier", time=["time"], event=["event"], by=["gender"])
    rows = g.table("Summary")["rows"]
    close(rows[0]["median"], r["median_g1"]); close(rows[1]["median"], r["median_g2"])
    assert f"= {r['logrank']:.3f}" in g.table("Log-rank")["footnotes"][0]
    g4 = s.run("kaplan_meier", time=["time"], event=["event"], by=["region"])
    assert f"= {r['logrank4']:.3f}" in g4.table("Log-rank")["footnotes"][0]
    chart = g.charts()[0]
    times = chart["times"]
    assert chart["kind"] == "survival" and times[0] == 0 and len(times) >= 4
    trows = g.table("Share still without the event")["rows"]
    for grp, row in zip(chart["groups"], g.table("Summary")["rows"]):
        assert grp["at_risk"][0] == row["n"] and len(grp["censored"]) <= row["censored"]
        mine = [t for t in trows if t["group"] == grp["name"]]
        for t in mine:                            # the curve agrees with the table at each of the table's times
            step = [x for x in grp["steps"] if x[0] <= t["time"]][-1]
            assert abs(step[1] - t["s"]) < 1e-9 and (t["lo"] is None or abs(step[2] - t["lo"]) < 1e-9)
    from tally_engine.procedures.survival import nice_ticks
    assert nice_ticks(37) == [0, 10, 20, 30] and nice_ticks(9.5) == [0, 2, 4, 6, 8] and nice_ticks(0) == [0]


def test_cox(s):
    r = ref("survival")
    out = s.run("cox", time=["time"], event=["event"], covariates=["age"], factors=["gender"])
    for row, b, se, hr in zip(out.table("Coefficients")["rows"], r["cox_b"], r["cox_se"], r["cox_hr"]):
        close(row["b"], b, 1e-5); close(row["se"], se, 1e-5); close(row["exp"], hr, 1e-5)
    tests = {x["test"]: x for x in out.table("Model")["rows"]}
    close(tests["Likelihood ratio"]["chi"], r["cox_lr"], 1e-5); close(tests["Wald"]["chi"], r["cox_wald"], 1e-4)
    assert f"Concordance = {r['cox_concordance']:.3f}" in out.table("Model")["footnotes"][0]
    assert out.table("Cases")["rows"][0]["n"] == r["cox_n"]


def test_survival_counts_each_pair_and_each_time():
    """The running totals against the plain definitions, with ties and without."""
    from tally_engine.procedures.survival import concordance, log_rank

    rng = np.random.default_rng(4)
    for rounded in (0, 1, 6):
        t = rng.exponential(5, 300)
        t = np.round(t, rounded) if rounded < 6 else t
        event, risk, codes = rng.random(300) < 0.6, np.round(rng.normal(size=300), 1), rng.integers(0, 3, 300)
        good = pairs = 0.0
        for i in np.flatnonzero(event):
            later = (t > t[i]) | ((t == t[i]) & ~event)
            good += (risk[later] < risk[i]).sum() + (risk[later] == risk[i]).sum() / 2
            pairs += later.sum()
        assert concordance(t, event, risk) == good / pairs
        expected, V = np.zeros(3), np.zeros((3, 3))
        for u in np.unique(t[event]):
            n = np.array([((t >= u) & (codes == j)).sum() for j in range(3)], dtype=float)
            d, N = ((t == u) & event).sum(), n.sum()
            expected += d * n / N
            if N > 1:
                V += d * (N - d) / (N * N * (N - 1)) * (np.diag(n) * N - np.outer(n, n))
        out = log_rank(t, event, codes, 3)
        np.testing.assert_allclose(out["expected"], expected, rtol=1e-10)
        gap = (out["observed"] - expected)[:2]
        assert out["chi"] == pytest.approx(gap @ np.linalg.solve(V[:2, :2], gap), rel=1e-9)
    assert np.isnan(concordance(np.array([1.0, 2.0]), np.array([False, False]), np.zeros(2)))


def test_big_files_finish(study):
    """Time that grew with the square of the cases, or a step in Python for each time, kept these going for minutes."""
    import time

    rng = np.random.default_rng(1)
    n = 60_000
    d = pd.DataFrame({"t": rng.exponential(10, n), "e": rng.integers(0, 2, n), "x": rng.normal(size=n), "y": rng.normal(size=n), "g": rng.integers(1, 4, n)})
    s = study(d, known={"g": {"measure": "nominal"}})
    start = time.perf_counter()
    s.run("kaplan_meier", time=["t"], event=["e"], by=["g"])
    s.run("cox", time=["t"], event=["e"], covariates=["x"], factors=["g"])
    s.run("regression_linear", dependent=["y"], covariates=["x"], factors=["g"])
    assert time.perf_counter() - start < 45         # about 3 seconds here, and several minutes before


# ---------------------------------------------------------------- time series

@pytest.fixture()
def ts(study):
    return study(data("series"))


def test_autocorrelation(ts):
    r = ref("series")
    out = ts.run("autocorrelation", {"lags": 12}, series=["sales"], time=["month"])
    rows = out.tables()[0]["rows"]
    for row, a, p in zip(rows, r["acf"], r["pacf"]):
        close(row["acf"], a); close(row["pacf"], p)
    close(rows[-1]["q"], r["ljung"]); close(rows[-1]["p"], r["ljung_p"])
    acf = out.charts()[0]
    assert acf["bounds"][0] == -acf["bounds"][1] and abs(acf["bounds"][1] - 1.959964 / len(data("series").dropna(subset=["sales"])) ** 0.5) < 1e-3 and acf["bounds_name"].startswith("95% bounds")


def test_decomposition(ts):
    r = ref("series")
    out = ts.run("decomposition", series=["sales"], time=["month"])
    for row, e in zip(out.table("Seasonal pattern")["rows"], r["seasonal"]):
        close(row["effect"], e)
    mult = ts.run("decomposition", {"model": "multiplicative"}, series=["sales"], time=["month"])
    for row, e in zip(mult.table("Seasonal pattern")["rows"], r["seasonal_mult"]):
        close(row["effect"], e)
    assert out.table("Seasonal pattern")["rows"][0]["first"] == "2014-01-01"
    (parts,) = out.charts()
    season = parts["panels"][2]["series"][0]["values"]
    assert parts["kind"] == "panels" and [p["name"] for p in parts["panels"]] == ["Observed", "Trend", "Season", "Left over"] and len(parts["x"]) == len(season)
    assert all(abs(season[i] - row["effect"]) < 1e-9 for i, row in enumerate(out.table("Seasonal pattern")["rows"]))
    assert parts["panels"][2]["ref"] == 0 and mult.charts()[0]["panels"][2]["ref"] == 1


def test_arima(ts):
    r = ref("series")
    out = ts.run("arima", {"p": 1, "d": 1, "q": 1, "horizon": 6}, series=["sales"], time=["month"])
    rows = out.table("ARIMA(1, 1, 1)")["rows"]
    close(rows[0]["b"], r["arima_coef"][0], 2e-3); close(rows[1]["b"], r["arima_coef"][1], 2e-3); close(rows[0]["se"], r["arima_se"][0], 2e-2)
    assert f"Log likelihood = {r['arima_ll']:.3f}" in out.table("ARIMA(1, 1, 1)")["footnotes"][0]
    fc = out.table("Forecast")["rows"]
    assert [x["period"] for x in fc][:2] == ["1 January 2026", "1 February 2026"]
    for row, m, se in zip(fc, r["arima_fc"], r["arima_fc_se"]):
        close(row["mean"], m, 1e-3); close((row["hi"] - row["lo"]) / (2 * 1.959964), se, 1e-2)
    fan = out.charts()[0]["series"][2]
    for row, lo2, hi2 in zip(fc, fan["lo2"][-6:], fan["hi2"][-6:]):   # the 80% interval: the same standard error, 1.28 of them each side
        close((hi2 - lo2) / (2 * 1.281552), (row["hi"] - row["lo"]) / (2 * 1.959964), 1e-6)
    assert fan["bands"] == ["95% interval", "80% interval"]


def test_seasonal_arima(ts):
    r = ref("series")
    out = ts.run("arima", {"p": 1, "d": 0, "q": 0, "sp": 0, "sd": 1, "sq": 1, "period": 12}, series=["sales"], time=["month"])
    rows = out.tables()[0]["rows"]
    close(rows[0]["b"], r["sarima_coef"][0], 5e-3); close(rows[1]["b"], r["sarima_coef"][1], 5e-3)
    assert abs(float(out.tables()[0]["footnotes"][0].split("Log likelihood = ")[1].split(";")[0]) - r["sarima_ll"]) < 0.05


def test_smoothing(ts):
    out = ts.run("smoothing", series=["sales"], time=["month"])
    assert out.table("Models compared")["rows"] and len(out.table("Forecast")["rows"]) == 12
    chosen = [x for x in out.table("Models compared")["rows"] if x["chosen"]][0]
    assert "Holt-Winters" in chosen["model"]                 # the series was made with a season
    assert out.charts()[0]["series"][2]["name"] == "Forecast"


def test_a_series_without_a_time_order_says_it_took_the_file_order(ts):
    """No time variable: the cases are taken as periods in file order, and
    the result says so (#193). With one, it says nothing of the kind."""
    for proc in ("autocorrelation", "decomposition", "smoothing", "arima"):
        said = [b["text"] for b in ts.run(proc, series=["sales"]).result["blocks"] if b["type"] == "notice"]
        assert any("order of the cases in the file" in t for t in said), proc
        timed = [b["text"] for b in ts.run(proc, series=["sales"], time=["month"]).result["blocks"] if b["type"] == "notice"]
        assert not any("order of the cases in the file" in t for t in timed), proc


def test_series_needs_one_case_a_period(s):
    with pytest.raises(Exception, match="one case for each period"):
        s.run("autocorrelation", series=["score1"], time=["region"])


# ---------------------------------------------------------------- missing data

def test_em_and_little(study):
    from tally_engine.procedures.missing import em_mvn, little_mcar

    r = ref("missing")
    X = data("gaps").to_numpy(dtype="float64")
    mu, sigma = em_mvn(X[~np.isnan(X).all(axis=1)])
    assert np.allclose(mu, r["em_mu"], rtol=1e-4) and np.allclose(sigma, np.array(r["em_sigma"]), rtol=2e-3)
    lt = little_mcar(X)
    close(lt["chi"], r["little_chi"], 2e-3); assert lt["df"] == r["little_df"] and lt["patterns"] == r["patterns"]
    out = study(data("gaps")).run("missing_analysis", vars=["score1", "score2", "income"])
    close(out.table("Little")["rows"][0]["chi"], r["little_chi"], 2e-3)
    assert out.table("By variable")["rows"][0]["variable"] == "income"
    grid = next(c for c in out.charts() if c["kind"] == "missingness")
    table = out.table("Patterns")["rows"]
    assert grid["variables"] == ["score1", "score2", "income"] and len(grid["patterns"]) == min(15, grid["total"])
    for p_, row in zip(grid["patterns"], table):                  # the same patterns, in the same order, as the table
        assert p_["n"] == row["n"] and p_["missing"] == [row[f"v{j}"] == "✗" for j in range(3)]
    by = {r["variable"]: r["pct"] for r in out.table("By variable")["rows"]}
    assert all(abs(v - by[name]) < 1e-9 for name, v in zip(grid["variables"], grid["pct"]))


def test_rubins_rules():
    from tally_engine.procedures.missing import rubin

    r = ref("missing")
    got = rubin([10.1, 10.4, 9.8, 10.6, 10.0], [0.25, 0.27, 0.24, 0.26, 0.25], 99)
    close(got["est"], r["pool_est"]); close(got["t"], r["pool_t"]); close(got["df"], r["pool_df"]); close(got["b"], r["pool_b"]); close(got["fmi"], r["pool_fmi"])


def test_filled_gaps_are_as_uncertain_as_they_should_be():
    """A value drawn for each case by itself, about one line for them all,
    leaves out that the line is not known, and gives intervals that are too narrow."""
    theirs_all = json.loads((Path(__file__).parent / "reference" / "missing_reference.json").read_text())
    d = data("gaps").loc[:149, ["score1", "score2", "income"]].astype("float64")
    d.loc[(np.arange(150) % 5 != 4) & (d["score1"] > 60), "score2"] = np.nan
    d.loc[np.arange(150) % 4 == 0, "income"] = np.nan
    assert d.isna().sum().tolist() == theirs_all["gaps"]
    # the same twice over, in thousands and exactly: it adds nothing, and must not upset anything
    for extra in ({}, {"again": d["score1"] / 1000}):
        filled = np.array(filled_in(d.assign(**extra).to_numpy(), 500, 1))
        q = rubin(filled[:, :, 1].mean(axis=1), filled[:, :, 1].var(axis=1, ddof=1) / 150, 149)
        got = [(q, theirs_all["mean"])]
        fits = [fit_ols(c[:, 1], np.column_stack([np.ones(150), c[:, [0, 2]]])) for c in filled]
        got += [(rubin([f.beta[t] for f in fits], [f.cov[t, t] for f in fits], 147), {k: v[t] for k, v in theirs_all["slopes"].items()}) for t in range(3)]
        for ours, theirs in got:
            assert abs(ours["est"] - theirs["est"]) < 0.15 * theirs["se"]
            assert ours["se"] == pytest.approx(theirs["se"], rel=0.05) and ours["fmi"] == pytest.approx(theirs["fmi"], abs=0.06)
        assert all(np.array_equal(c[:, :3][d.notna().to_numpy()], d.to_numpy()[d.notna().to_numpy()]) for c in filled[:3])         # and what was answered stays as it was


def test_multiple_imputation(study):
    g = study(data("gaps"))
    out = g.run_keeping("multiple_imputation", {"m": 5, "save": True}, vars=["score1", "score2", "income"], dependent=["score2"])
    means = {x["variable"]: x for x in out.table("Pooled means")["rows"]}
    assert abs(means["score2"]["mean"] - means["score2"]["obs_mean"]) < 1.5 and means["score1"]["fmi"] == 0
    reg = {x["term"]: x for x in out.table("Pooled regression")["rows"]}
    assert 0.8 < reg["score1"]["b"] < 1.2 and reg["score1"]["p"] < 0.001          # score2 was made as score1 plus noise
    made = out.result["new_file"]
    stacked = g.files.read_frame(g.files.read_meta(made["id"]))
    assert len(stacked) == 5 * 600 and stacked[["score1", "score2", "income"]].isna().sum().sum() == 0 and made["name"] == "Test (imputed)"
    gaps = data("gaps")[["score1", "score2", "income"]].isna().sum()
    charts = out.charts()
    assert [c["title"].split(":")[0] for c in charts] == [v for v in gaps.sort_values(ascending=False, kind="stable").index if gaps[v] > 0][:4]
    for c in charts:
        name = c["title"].split(":")[0]
        observed, imputed = c["groups"]
        assert observed["n"] == 600 - gaps[name] and imputed["n"] == 5 * gaps[name] and imputed["name"] == "Imputed (5 sets)"


# ---------------------------------------------------------------- plan

def power(**options):
    result = run_procedure("power", {"options": options})
    rows = {r["what"]: r["value"] for r in [b for b in result["blocks"] if b["type"] == "table"][0]["rows"]}
    return result, rows


def test_power_matches_pwr():
    from tally_engine.procedures.plan import power_of, solve_effect, solve_n

    r = ref("power")
    close(solve_n("ttest_ind", 0.5, 0.8, 0.05), r["t_n"], 1e-5); close(power_of("ttest_ind", 0.3, 60, 0.05), r["t_power"]); close(solve_effect("ttest_ind", 40, 0.9, 0.05), r["t_d"], 1e-5)
    close(power_of("ttest_ind", 0.5, 30, 0.05, ratio=2), r["t2n"]); close(solve_n("ttest_paired", 0.4, 0.8, 0.05), r["paired_n"], 1e-5)
    close(solve_n("anova", 0.25, 0.8, 0.05, k=4), r["anova_n"], 1e-5); close(power_of("anova", 0.2, 40, 0.05, k=3), r["anova_power"])
    close(solve_n("correlation", 0.3, 0.8, 0.05), r["r_n"], 1e-5); close(power_of("correlation", 0.2, 100, 0.05), r["r_power"])
    close(power_of("proportions", 0.3, 80, 0.05), r["p_power"]); close(solve_n("chisquare", 0.3, 0.8, 0.05, df=3), r["chi_n"], 1e-5); close(power_of("chisquare", 0.2, 150, 0.05, df=2), r["chi_power"])


def test_power_needs_no_file():
    result, rows = power(test="ttest_ind", solve="n", effect=0.5, power=0.8)
    assert rows["Cases in each group"] == "64" and rows["Cases in total"] == "128"
    chart = next(b["chart"] for b in result["blocks"] if b["type"] == "chart")
    (mark,) = chart["points"]
    assert mark["x"] == 64 and abs(mark["y"] - 80.15) < 0.01 and chart["series"][1]["name"] == "80%, the power wanted"
    assert "needs 64 cases in each group" in result["blocks"][1]["text"] and result["blocks"][0].get("plain")
    result, rows = power(test="proportions", solve="n", p1=0.6, p2=0.45, power=0.8)
    assert rows["Cases in each group"] == str(int(np.ceil(ref("power", "p_n"))))


def test_power_allows_for_a_design_effect():
    """A weighted survey's cases are worth cases / design effect, so a plan
    needs that many times more of them, and has the power of the fewer."""
    from tally_engine.procedures.plan import power_of, solve_effect, solve_n

    exact = solve_n("ttest_ind", 0.5, 0.8, 0.05)                      # 63.77 in each group for a simple random sample
    result, rows = power(test="ttest_ind", solve="n", effect=0.5, power=0.8, deff=1.5)
    need = int(np.ceil(exact * 1.5))
    assert need == 96 and rows["Cases in each group"] == "96" and rows["Cases in total"] == "192" and rows["Design effect"] == "1.5" and rows["Effective sample size in each group"] == "64"
    close(float(rows["Power"]), power_of("ttest_ind", 0.5, need / 1.5, 0.05), 1e-4)
    assert "needs 96 cases in each group (192 in total), allowing for a design effect of 1.5" in result["blocks"][1]["text"]
    result, rows = power(test="ttest_ind", solve="power", effect=0.3, n=120, deff=2)
    close(float(rows["Power"]), power_of("ttest_ind", 0.3, 60, 0.05), 1e-4)
    result, rows = power(test="correlation", solve="effect", n=300, power=0.8, deff=1.5)
    assert rows["Effect size (r)"].startswith(f"{solve_effect('correlation', 200, 0.8, 0.05):.4g}")
    chart = [b for b in result["blocks"] if b["type"] == "chart"][0]["chart"]
    assert all(0 <= v <= 100 for v in chart["series"][0]["values"]) and min(chart["x"]) / 1.5 >= 5
    # left at 1, nothing about a design effect is said and the figures are the old ones
    result, rows = power(test="ttest_ind", solve="n", effect=0.5, power=0.8)
    assert "Design effect" not in rows and "design effect" not in result["blocks"][1]["text"] and rows["Cases in each group"] == "64"


def test_power_makes_up_for_cases_that_are_lost():
    result, rows = power(test="ttest_ind", solve="n", effect=0.3, power=0.8, lost=20)
    assert rows["Cases in each group"] == "220" and rows["Cases left in each group"] == "176" and rows["Share lost"] == "20%"
    assert "440 in all, which leaves 352 once 20% are lost" in result["blocks"][0]["text"]
    assert power(test="ttest_ind", solve="n", effect=0.3, power=0.8, lost=0.2)[1] == rows
    # shares as percentages are the same shares
    assert power(test="proportions", solve="n", p1=60, p2=45)[1] == power(test="proportions", solve="n", p1=0.6, p2=0.45)[1]


def test_power_where_whole_classes_are_allocated():
    """The power the sums give is the power a t-test or an ANOVA of the class
    averages has when the study is run many times over."""
    from tally_engine.procedures.plan import power_of_whole

    rng = np.random.default_rng(4)
    size, icc, runs = 25, 0.1, 20_000
    worth = size / (1 + (size - 1) * icc)
    def averages(k, by):
        return by + rng.normal(0, np.sqrt(icc), (runs, k)) + rng.normal(0, np.sqrt((1 - icc) / size), (runs, k))
    p = stats.ttest_ind(averages(9, 0.0), averages(9, 0.5), axis=1).pvalue
    assert abs((p < 0.05).mean() - power_of_whole("ttest_ind", 0.5, 9, worth, 0.05)) < 0.012
    p = stats.ttest_ind(averages(6, 0.0), averages(12, 0.5), axis=1).pvalue
    assert abs((p < 0.05).mean() - power_of_whole("ttest_ind", 0.5, 6, worth, 0.05, ratio=2)) < 0.012
    p = stats.f_oneway(averages(7, 0.0), averages(7, 0.3), averages(7, 0.6), axis=1).pvalue
    assert abs((p < 0.05).mean() - power_of_whole("anova", np.std([0.0, 0.3, 0.6]), 7, worth, 0.05, groups=3)) < 0.012

    result, rows = power(test="ttest_ind", solve="n", effect=0.3, power=0.8, whole=True, size=25, icc=0.1)
    k = int(rows["Classes, practices or the like in each group"])
    assert power_of_whole("ttest_ind", 0.3, k, worth, 0.05) >= 0.8 > power_of_whole("ttest_ind", 0.3, k - 1, worth, 0.05)
    assert rows["Cases in each group"] == str(k * 25) and f"You need {k} classes, practices or the like in each group, with 25 cases in each" in result["blocks"][0]["text"]
    assert f"worth = {worth:.6g} " in result["code"] and f"print(power({k}))" in result["code"]
    # part of a class is no class, and one class cannot be told from its group
    assert power(test="ttest_ind", solve="power", effect=0.3, n=210, whole=True, size=25)[1]["Cases in each group"] == "200"
    with pytest.raises(Problem, match="fewer than two of them"):
        power(test="ttest_ind", solve="power", effect=0.3, n=30, whole=True, size=25)
    # it is of no account to a test that has no groups
    assert power(test="correlation", solve="n", effect=0.3, whole=True)[1] == power(test="correlation", solve="n", effect=0.3)[1]



def test_meta_analysis(study):
    r = ref("meta")
    m = study(data("studies"))
    out = m.run("meta_analysis", {"few": False}, effect=["yi"], se=["sei"], study=["study"])
    pooled = out.table("Pooled result")["rows"][0]
    close(pooled["est"], r["reml"]["est"], 1e-5); close(pooled["lo"], r["reml"]["lo"], 1e-5); close(pooled["pi_lo"], r["reml"]["pi_lo"], 1e-5); close(pooled["pi_hi"], r["reml"]["pi_hi"], 1e-5)
    h = out.table("agree")["rows"][0]
    close(h["tau2"], r["reml"]["tau2"], 1e-5); close(h["I2"], r["reml"]["I2"], 1e-5); close(h["H2"], r["reml"]["H2"], 1e-5); close(h["Q"], r["reml"]["Q"]); close(h["Q_p"], r["reml"]["Qp"])
    for row, w in zip(out.table("Studies")["rows"], r["reml"]["weights"]):
        close(row["w"], w, 1e-5)
    eg = out.table("Egger")["rows"][0]
    close(eg["t"], r["egger_t"]); close(eg["p"], r["egger_p"])
    dl = m.run("meta_analysis", {"model": "dl"}, effect=["yi"], se=["sei"])
    close(dl.table("Pooled result")["rows"][0]["est"], r["dl"]["est"]); close(dl.table("agree")["rows"][0]["tau2"], r["dl"]["tau2"]); close(dl.table("agree")["rows"][0]["I2"], r["dl"]["I2"])
    fe = m.run("meta_analysis", {"model": "fixed"}, effect=["yi"], se=["sei"]).table("Pooled result")["rows"][0]
    close(fe["est"], r["fixed"]["est"]); close(fe["p"], r["fixed"]["p"])
    assert [c["kind"] for c in out.charts()] == ["forest", "scatter"] and out.charts()[0]["rows"][-1]["summary"] is True


def test_matching_takes_the_nearest_free_control_as_a_scan_of_every_one_would():
    """#32: the matching sorts the controls once instead of scanning them all
    for each treated case. It must pick the same pairs as the scan, ties and
    calipers included."""
    from tally_engine.procedures.plan import greedy_matches

    def scan(tps, cps, cal):
        free, out = np.ones(len(cps), bool), []
        for k, p in enumerate(tps):
            if not free.any():
                break
            d = np.where(free, np.abs(cps - p), np.inf)
            j = int(np.argmin(d))
            if d[j] <= cal:
                free[j] = False
                out.append((k, j))
        return out
    rng = np.random.default_rng(0)
    for trial in range(300):
        n1, n0, grid = rng.integers(1, 50), rng.integers(1, 50), rng.integers(2, 12)
        tps, cps = (np.round(rng.random(n) * grid) / grid if trial % 2 else rng.random(n) for n in (n1, n0))   # many ties half the time
        tps = -np.sort(-tps)
        cal = (np.inf, 0.05, 0.2, 0.0)[trial % 4]
        assert greedy_matches(tps, cps, cal) == scan(tps, cps, cal), trial


def test_effects_too_large_to_be_logs_are_refused_in_words(files):
    df = pd.DataFrame({"es": [900.0, 1000.0, 1100.0], "se": [1.0, 2.0, 3.0]})
    with pytest.raises(Problem, match="too large to be the log of a ratio"):
        Study(files, df).run("meta_analysis", {"exp": True}, effect=["es"], se=["se"])


def test_propensity_matching_says_what_stayed_out_of_balance(s):
    """What is furthest out can be the score itself or one group of a factor, which are not variables of the file."""
    out = s.run("propensity", {"caliper": 0, "treated": "0"}, treatment=["satisfied"], covariates=["age", "score1"], factors=["gender"])
    chart = next(b["chart"] for b in out.result["blocks"] if b["type"] == "chart")
    assert chart["headline"].startswith("Propensity score was still out of balance after matching")


def test_propensity_matching_says_when_which_case_was_taken_was_down_to_the_files_order(s):
    """Whole years of age tie often, and which of two equal people is taken changes the outcome's gap and not the balance."""
    slots = {"treatment": ["satisfied"], "factors": ["gender"], "outcome": ["score3"]}
    said = next(b["text"] for b in s.run("propensity", covariates=["age"], **slots).result["blocks"] if b["type"] == "notice")
    assert "exactly as near" in said and "do not lean on a small one" in said
    fine = s.run("propensity", covariates=["age", "score1"], **slots)
    assert not any("exactly as near" in b.get("text", "") for b in fine.result["blocks"])


def test_propensity_matching(s):
    r = ref("propensity")
    out = s.run_keeping("propensity", {"save": True}, treatment=["satisfied"], covariates=["age", "score1"], factors=["gender"], outcome=["score3"])
    cases = out.table("Cases")["rows"]
    assert cases[0]["matched"] == r["n_matched"]
    bal = {x["term"]: x for x in out.table("Balance")["rows"]}
    close(bal["age"]["smd_before"], r["smd_age_before"], 1e-5); close(bal["age"]["smd_after"], r["smd_age_after"], 1e-5); close(bal["score1"]["smd_after"], r["smd_score_after"], 1e-5)
    close(bal["Propensity score"]["t_before"], r["ps_mean_treated"], 1e-5)
    close(out.table("Outcome")["rows"][1]["diff"], r["outcome_diff"], 1e-5)
    made = s.files.read_frame(s.files.read_meta(out.result["new_file"]["id"]))
    assert len(made) == 2 * r["n_matched"] and made["Pair_"].value_counts().eq(2).all()
    assert out.charts()[0]["bounds"] == [0.1]


def test_median_interval_from_order_statistics():
    from tally_engine.procedures.nonparametric import median_ci

    # n = 10: k = qbinom(0.025, 10, 0.5) = 2, so the 2nd smallest and 2nd largest (DescTools::MedianCI(1:10), "exact").
    assert median_ci(np.arange(1, 11)) == (2.0, 9.0)
    # The interval covers at least 95%, and a group of five is too small to have one.
    assert median_ci([5, 1, 4, 2, 3]) == (None, None)
    lo, hi = median_ci(np.r_[np.arange(1, 6), np.arange(1, 6)])
    assert lo <= 3 <= hi


def test_kruskal_wallis_medians_with_intervals_come_from_the_table(s):
    out = s.run("kruskal_wallis", {"chart": False, "medians": True}, vars=["score1"], by=["region"])
    rows = out.table("by Region")["rows"]
    [c] = out.charts()
    assert c["kind"] == "dots" and [r["label"] for r in c["rows"]] == [r["group"] for r in rows]
    for dot, r in zip(c["rows"], rows):
        assert (dot["est"], dot["lo"], dot["hi"]) == (r["median"], r["median_lo"], r["median_hi"]) and dot["lo"] <= dot["est"] <= dot["hi"]
    assert "Dunn" in c["description"]
    plain = s.run("kruskal_wallis", vars=["score1"], by=["region"])
    assert "median_lo" not in [col["key"] for col in plain.table("by Region")["columns"]]
    mw = s.run("mann_whitney", {"chart": False, "medians": True}, vars=["score1"], by=["gender"])
    assert [d["est"] for d in mw.charts()[0]["rows"]] == [r["median"] for r in mw.table("by Gender")["rows"]]


def test_wilcoxon_slope_chart_counts_match_the_ranks_table(s):
    out = s.run("wilcoxon", {"slope": True}, first=["score1"], second=["score2"])
    [c] = out.charts()
    ranks = {r["what"]: r["n"] for r in out.table("Ranks")["rows"]}
    assert c["kind"] == "slope" and c["centre"] == "median"
    assert (c["counts"]["down"], c["counts"]["up"], c["counts"]["same"]) == (ranks["score2 lower than score1"], ranks["score2 higher than score1"], ranks["No change"])
    assert all(m["lo"] <= m["mean"] <= m["hi"] for m in c["means"])


def test_friedman_medians_with_intervals_come_from_the_table(s):
    out = s.run("friedman", {"medians": True}, measures=["score1", "score2", "score3"])
    rows = out.table("Ranks")["rows"]
    [c] = out.charts()
    assert [(d["est"], d["lo"], d["hi"]) for d in c["rows"]] == [(r["median"], r["median_lo"], r["median_hi"]) for r in rows]


def test_correlation_scatter_band_is_the_least_squares_confidence_band(s):
    import statsmodels.api as sm

    out = s.run("correlations", vars=["age", "score1"])
    [c] = out.charts()
    pts = np.array(c["band"]["points"])
    xy = np.array(c["points"])
    fit = sm.OLS(xy[:, 1], sm.add_constant(xy[:, 0])).fit()
    ci = fit.get_prediction(sm.add_constant(pts[:, 0])).conf_int(alpha=0.05)
    assert pts[:, 1] == pytest.approx(ci[:, 0]) and pts[:, 2] == pytest.approx(ci[:, 1])
    # The line runs through the middle of the band at both ends.
    (_, y0), (_, y1) = c["lines"][0]["points"]
    assert (y0, y1) == pytest.approx(((pts[0, 1] + pts[0, 2]) / 2, (pts[-1, 1] + pts[-1, 2]) / 2))
    assert "confidence band" in c["description"]


def test_linear_regression_coefficient_plot_reads_the_coefficients_table(s):
    out = s.run("regression_linear", {"chart": False, "effects": False, "coefficients": True}, dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    [c] = out.charts()
    rows = [r for r in out.table("Coefficients")["rows"] if r["term"] != "(Intercept)"]
    assert c["kind"] == "forest" and c["ref"] == 0
    assert [(d["label"], d["est"], d["lo"], d["hi"]) for d in c["rows"]] == [(r["term"], r["beta"], r["beta_lo"], r["beta_hi"]) for r in rows]
    for r in rows:
        # Beta's interval is B's, scaled as Beta is.
        assert r["beta_lo"] / r["lo"] == pytest.approx(r["beta"] / r["b"]) and r["beta_hi"] / r["hi"] == pytest.approx(r["beta"] / r["b"])
    clear = sum(1 for r in rows if r["lo"] > 0 or r["hi"] < 0)
    assert c["headline"].startswith(f"{clear} of the {len(rows)}") if clear else c["headline"].startswith("No coefficient")


def test_linear_regression_draws_its_answer_before_its_checks(s):
    out = s.run("regression_linear", dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    c, checks = out.charts()
    assert checks["kind"] == "residuals" and c["kind"] == "forest" and c["ref"] == 0
    rows = [r for r in out.table("Coefficients")["rows"] if r["term"] != "(Intercept)"]
    assert len(rows) == len(c["rows"])
    steps = {}
    for drawn, r in zip(c["rows"], rows):
        # A group is drawn as its B, a measure as its B for about one standard deviation more, as its label says.
        more = drawn["label"].removeprefix(r["term"])
        step = float(more.split()[1].replace(",", "")) if more else 1.0
        assert [drawn[k] for k in ("est", "lo", "hi")] == pytest.approx([r["b"] * step, r["lo"] * step, r["hi"] * step])
        assert bool(more) == (r["term"] in ("age", "income"))
        steps[r["term"]] = drawn["est"] / r["beta"]
    assert steps["age"] == pytest.approx(steps["income"], rel=0.1), "each about one standard deviation, as Beta is"
    assert c["note"].startswith("Each group is compared with its reference group: Gender = ")


def test_linear_regression_on_one_measure_draws_the_cases_and_the_line(s):
    out = s.run("regression_linear", {"chart": False}, dependent=["score1"], covariates=["age"])
    b = {r["term"]: r["b"] for r in out.table("Coefficients")["rows"]}
    [c] = out.charts()
    assert c["kind"] == "scatter" and c["band"]
    for x, y in c["lines"][0]["points"]:
        assert y == pytest.approx(b["(Intercept)"] + b["age"] * x)


def test_correlation_matrix_as_circles_keeps_the_table_values(s):
    out = s.run("correlations", {"circles": True}, vars=["age", "score1", "score2"])
    [c] = out.charts()
    assert c["kind"] == "heat" and c["marks"] == "circles" and c["rows"] == c["cols"]
    plain = s.run("correlations", vars=["age", "score1", "score2"]).charts()[0]
    assert "marks" not in plain and plain["values"] == c["values"]


def test_linear_regression_four_checks_agree_with_the_unusual_cases_table(s):
    from tally_engine.results import ppoints

    # R: ppoints(5) and ppoints(20).
    assert ppoints(5) == pytest.approx([0.1190476, 0.3095238, 0.5, 0.6904762, 0.8809524], abs=1e-7)
    assert ppoints(20)[0] == pytest.approx(0.025)
    out = s.run("regression_linear", {"effects": False}, dependent=["score1"], covariates=["age", "income"], factors=["gender"])
    [c] = out.charts()
    unusual = {r["what"]: r["value"] for r in out.table("Unusual cases")["rows"]}
    assert c["kind"] == "residuals" and c["n"] == len(c["points"])
    assert c["summary"]["max_cook"] == pytest.approx(unusual["Largest Cook's distance"])
    assert c["summary"]["max_leverage"] == pytest.approx(unusual["Largest leverage"])
    assert c["summary"]["beyond3"] == unusual["Cases with a standardised residual beyond ±3"]
    pts = np.array(c["points"])
    # On the Q-Q plot the smallest standardised residual sits at the lowest normal quantile.
    assert pts[np.argmin(pts[:, 2]), 5] == pts[:, 5].min()
    assert [k["cook"] for k in c["contours"]] == [0.5, 1.0]


def test_johnson_neyman_band_is_the_models_and_its_bounds_sit_where_it_leaves_zero(s):
    import statsmodels.api as sm
    from scipy import stats as st

    out = s.run("moderation", {"jn": True, "chart": False}, x=["age"], w=["income"], y=["score1"])
    [c] = out.charts()
    assert c["kind"] == "line" and c["series"][1]["dashed"]
    eff = c["series"][0]
    raw = data("study")[["age", "income", "score1"]].apply(lambda v: v.where(v >= 0)).dropna()
    x, w, y = (raw[v].to_numpy(dtype=float) for v in ("age", "income", "score1"))
    xc, wc = x - x.mean(), w - w.mean()
    fit = sm.OLS(y, np.column_stack([np.ones(len(y)), xc, wc, xc * wc])).fit()
    V = fit.cov_params()
    t = st.t.ppf(0.975, fit.df_resid)
    for g, b, lo in zip(c["x"], eff["values"], eff["lo"]):
        at = g - w.mean()
        se = np.sqrt(V[1, 1] + 2 * at * V[1, 3] + at * at * V[3, 3])
        assert b == pytest.approx(fit.params[1] + fit.params[3] * at) and lo == pytest.approx(b - t * se)
    for row in out.table("Johnson-Neyman")["rows"]:
        if row["value"] is not None:
            at = row["value"] - w.mean()
            b = fit.params[1] + fit.params[3] * at
            se = np.sqrt(V[1, 1] + 2 * at * V[1, 3] + at * at * V[3, 3])
            assert min(abs(b - t * se), abs(b + t * se)) < 0.01 * se


def test_scatterplot_matrix_draws_cases_with_every_value(s):
    out = s.run("correlations", {"pairs": True, "chart": False}, vars=["age", "score1", "score2"])
    [c] = out.charts()
    assert c["kind"] == "splom" and c["variables"] == ["age", "score1", "score2"] and len(c["rows"][0]) == 3
    assert all(not np.isnan(v) for row in c["rows"] for v in row) and len(c["rows"]) == c["footer"]["n"] <= 600


def test_a_forecast_is_the_same_on_every_computer(study):
    """Moving the data by one in their 16th figure, as another processor's
    sums do, moved a forecast in its sixth: a script gave 1,291.42 where the
    page said 1,291.41 (issue #118)."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    i, r = np.arange(60), np.random.default_rng(1)
    y = 1000 + 5 * i + 80 * np.sin(i * np.pi / 6) + r.normal(size=60) * 10
    for kind, spec in (("simple", {}), ("holt", {"trend": "add"}), ("damped", {"trend": "add", "damped_trend": True}), ("hw_add", {"trend": "add", "seasonal": "add", "seasonal_periods": 12}), ("hw_mul", {"trend": "add", "seasonal": "mul", "seasonal_periods": 12})):
        said = []
        for wobble in (0, *(r.choice([-1, 0, 1], 60) * 2.2e-16 for _ in range(3))):
            said.append([row["mean"] for row in study(pd.DataFrame({"y": y * (1 + wobble)})).run("smoothing", {"kind": kind}, series=["y"]).table("Forecast")["rows"]])
        assert np.allclose(said[1:], said[0], rtol=1e-11, atol=0), kind
        # statsmodels' own search stops a little short of the top, and how short differs by computer (1.3e-5 on Windows).
        assert np.allclose(said[0], ExponentialSmoothing(y, initialization_method="estimated", **spec).fit().forecast(12), rtol=1e-4, atol=0), f"{kind}: still the model statsmodels finds"


@pytest.mark.parametrize("kind", ["simple", "holt", "damped"])
def test_a_forecast_with_a_season_nobody_named_is_the_same_on_every_computer(study, kind):
    """These models follow such a series from peak to peak, and the last steps
    towards them were so short of the lowest place that an interval moved in
    its seventh figure between the page and its own script, on an Intel Mac."""
    r = np.random.default_rng(4)
    y = (10 + 8 * np.sin(np.arange(60) * np.pi / 6) + r.normal(size=60)).round(1)
    said = []
    for wobble in (0, *(r.choice([-1, 0, 1], 60) * 2.2e-16 for _ in range(4))):
        said.append([[row[k] for k in ("mean", "lo", "hi")] for row in study(pd.DataFrame({"y": y * (1 + wobble)})).run("smoothing", {"kind": kind}, series=["y"]).table("Forecast")["rows"]])
    assert np.allclose(said[1:], said[0], rtol=0, atol=1e-10)


def test_a_tree_that_tells_nothing_has_no_empty_chart_of_what_mattered(study):
    out = study(pd.DataFrame({"y": ["a", "b"] * 60, "x": [1.0, 1.0, 2.0, 2.0] * 30})).run("tree", dependent=["y"], covariates=["x"])
    assert not [t for t in [*out.tables(), *out.charts()] if "Importance" in t["title"]], "its splits improve on nothing"


def test_a_tree_of_clusters_says_when_the_order_of_the_file_made_it(study):
    rng = np.random.default_rng(2)
    names = [f"q{i}" for i in range(4)]
    said = lambda X, **o: " ".join(b["text"] for b in study(pd.DataFrame(X, columns=names), known={q: {"measure": "scale"} for q in names}).run("hierarchical", {"k": 3, **o}, vars=names).result["blocks"] if b["type"] == "notice")
    assert "With the file the other way up, " in said(rng.integers(1, 6, (200, 4)).astype(float), method="complete")
    assert "other way up" not in said(rng.normal(size=(200, 4)), method="complete")
    apart = np.repeat([[1, 1, 1, 1], [5, 5, 5, 5], [1, 1, 5, 5]], 40, axis=0) + rng.integers(0, 2, (120, 4))
    assert "other way up" not in said(apart.astype(float), method="average")


def answers(files, labels):
    rng = np.random.default_rng(8)
    skill, hard = rng.normal(0, 1, 300), np.linspace(-1.5, 1.5, 8)
    X = (rng.random((300, 8)) < 1 / (1 + np.exp(-1.6 * (skill[:, None] - hard)))).astype(int)
    X[:, 4] = rng.random(300) < 0.5                                   # one that nobody could do but by guessing
    df = pd.DataFrame(X, columns=[f"Q{i}" for i in range(1, 9)])
    return df, files.adopt("Quiz", df.copy(), {c: {"values": labels} for c in df} if labels else {}, {"kind": "upload"})


@pytest.mark.parametrize("labels, share, said", [(None, "Share with 1", "Q1 has the most answers of 1"), ({"0": "Wrong", "1": "Right"}, "Share right", "Q1 was the easiest, with"), ({"0": "No", "1": "Yes"}, "Share Yes", "Q1 has the most answers of 1")])
def test_reliability_of_a_test_marked_right_or_wrong(files, labels, share, said):
    df, meta = answers(files, labels)
    result = run_procedure("reliability", {"slots": {"items": list(df)}, "options": {"chart": True}}, files, meta)
    each = next(b for b in result["blocks"] if b["type"] == "table" and b["title"] == "What each item adds")
    assert [c["label"] for c in each["columns"]] == ["", share, "Correlation with the rest", "Alpha if item deleted"]
    for row, name in zip(each["rows"], df):
        close(row["mean"], 100 * df[name].mean()); close(row["r"], df[name].corr(df.drop(columns=name).sum(axis=1)))
    assert said in " ".join(b["text"] for b in result["blocks"] if b.get("text"))
    chart = next(b["chart"] for b in result["blocks"] if b["type"] == "chart")
    assert chart["kind"] == "scatter" and chart["named"] and chart["labels"] == list(df) and chart["headline"] == "Q5 goes least with the rest"
