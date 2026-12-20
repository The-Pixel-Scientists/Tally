"""A question by every country, and the size of each group's base.

An international survey's most-asked table is one question by its 140-odd
countries: the share of each country giving each answer, ranked, with a
caution on the countries that have few cases. That takes three things of
the engine, each checked here against figures worked out by hand:

  - a crosstab with more groups than fit across the top is turned on its
    side, and its percentages and its example sentence turn with it, while
    the test stays the one the table gives the other way up;
  - the weighted test's covariance of the cells is worked without writing
    out a cases-by-cells matrix (survey.cells_cov), and must equal the
    written-out one (survey.proportions_cov, which the R checks hold);
  - each group shows its cases and its effective sample size (Kish), and a
    group with fewer than 30 cases is flagged."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import survey
from tally_engine.datasets import Problem
from tally_engine.procedures.describe import MOST_COLUMNS, MOST_ROWS, SMALL_BASE

COUNTRIES = 141
ANSWERS = {"1": "Very serious", "2": "Somewhat serious", "3": "Not a threat", "98": "(DK)", "99": "(Refused)"}


def poll() -> pd.DataFrame:
    """A made-up wave: 141 countries of 60 cases, two of them far smaller,
    each leaning its own way on one question."""
    rng = np.random.default_rng(41)
    sizes = np.full(COUNTRIES, 60)
    sizes[7], sizes[19] = 22, 12
    country = np.repeat(np.arange(1.0, COUNTRIES + 1), sizes)
    n = len(country)
    lean = rng.uniform(0.15, 0.7, COUNTRIES)[country.astype(int) - 1]
    u = rng.random(n)
    threat = np.where(u < lean, 1.0, np.where(u < lean + 0.2, 2.0, np.where(u < 0.93, 3.0, np.where(u < 0.98, 98.0, 99.0))))
    return pd.DataFrame({"threat": threat, "country": country, "very": (threat == 1).astype(float), "wt": np.round(rng.lognormal(0, 0.7, n), 4)})


KNOWN = {"threat": {"label": "Climate change as a threat", "measure": "ordinal", "values": ANSWERS, "missing": [98, 99]},
         "country": {"label": "Country", "measure": "nominal", "values": {str(i): f"Country {i:03d}" for i in range(1, COUNTRIES + 1)}}}


def by_hand(df: pd.DataFrame) -> pd.DataFrame:
    """Each country's cases, effective sample size and weighted share of "very serious"."""
    g = df.groupby("country")
    return pd.DataFrame({"n": g.size(), "eff": g.wt.sum() ** 2 / g.wt.apply(lambda w: (w ** 2).sum()),
                         "share": 100 * df[df.threat == 1].groupby("country").wt.sum().reindex(g.size().index, fill_value=0) / g.wt.sum()})


def test_the_cells_covariance_is_the_written_out_one():
    rng = np.random.default_rng(3)
    n, cells = 3000, 12
    cell, w = rng.integers(0, cells, n), rng.uniform(0.2, 5, n)
    written = np.zeros((n, cells))
    written[np.arange(n), cell] = 1.0

    def design(strata, clusters):
        s = np.unique(strata, return_inverse=True)[1]
        c = np.unique(np.stack([s, clusters]), axis=1, return_inverse=True)[1].ravel()
        return survey.Design(s, c, np.array([len(np.unique(c[s == h])) for h in range(s.max() + 1)]))

    strata = rng.integers(0, 7, n)
    strata[0] = 99                                   # a stratum with a single cluster
    clusters = strata * 1000 + rng.integers(0, 30, n)
    one = np.zeros(n, dtype=int)
    some = rng.random(n) < 0.4                       # a domain: cases left out stay in the design
    for weights in (w, survey.Weights(w, design(strata, clusters)), survey.Weights(w, design(strata, np.arange(n))), survey.Weights(w, design(one, clusters))):
        for keep in (slice(None), some):
            p, v = survey.proportions_cov(written[keep], weights[keep])
            q, u = survey.cells_cov(cell[keep], cells, weights[keep])
            assert q == pytest.approx(p, rel=1e-12) and u == pytest.approx(v, rel=1e-9, abs=1e-15)


def test_a_question_by_every_country_runs_down_the_side_ranked(study):
    df, hand = poll(), by_hand(poll())
    s = study(df, known=KNOWN, weight="wt", base="asked")
    out = s.run("crosstabs", {"order": "share"}, rows=["threat"], cols=["country"])
    t = out.table("Country by Climate")
    assert any("141 groups" in n and "runs down the side" in n for n in out.notices())
    shares = [r for r in t["rows"] if r["stat"] == "% within Country" and not r["_total"]]
    counts = [r for r in t["rows"] if r["stat"] == "Count" and not r["_total"]]
    assert len(shares) == COUNTRIES and [c["label"] for c in t["columns"][2:]] == ["Very serious", "Somewhat serious", "Not a threat", "(DK)", "(Refused)", "Total", "Cases", "Effective n"]
    # ranked by the share of each country giving the first answer, the percentages still within each country
    ranked = hand.sort_values("share", ascending=False, kind="stable")
    assert [r["row"] for r in shares[:5]] == [f"Country {int(i):03d}" for i in ranked.index[:5]]
    assert [r["c0"] for r in shares] == pytest.approx(list(ranked.share)) and all(r["total"] == pytest.approx(100) for r in shares)
    # each country's base: its cases and what they are worth under the weights
    assert [r["base_n"] for r in counts] == list(ranked.n) and [r["base_eff"] for r in counts] == pytest.approx(list(ranked.eff))
    assert all("base_n" not in r for r in shares)
    total = [r for r in t["rows"] if r["_total"] and r["stat"] == "Count"][0]
    assert total["base_n"] == len(df) and total["base_eff"] == pytest.approx(df.wt.sum() ** 2 / (df.wt ** 2).sum())
    # the two small countries are flagged, and neither is held up as the example
    flag = [n for n in out.notices() if f"fewer than {SMALL_BASE} cases" in n][0]
    assert flag.startswith("2 groups of Country") and "“Country 008”" in flag and "“Country 020”" in flag
    sentence = out.sentences()[0]
    big = ranked[ranked.n >= SMALL_BASE]
    assert sentence.startswith("Climate change as a threat differed by Country") and "“Very serious” was" in sentence
    assert f"{big.share.iloc[0]:.1f}% among “Country {int(big.index[0]):03d}”" in sentence and f"{big.share.iloc[-1]:.1f}% among “Country {int(big.index[-1]):03d}”" in sentence
    # the test is the table's own, whichever way up it is drawn
    other = s.run("crosstabs", {"percentages": ["row"]}, rows=["country"], cols=["threat"])
    assert not any("runs down the side" in n for n in other.notices())
    f1, f2 = out.table("chi-square")["rows"][0], other.table("chi-square")["rows"][0]
    assert f1["test"] == "Rao-Scott adjusted F" and f1["value"] == pytest.approx(f2["value"]) and f1["p"] == pytest.approx(f2["p"])
    assert [r["c0"] for r in other.table("Country by Climate")["rows"] if r["stat"] == "% within Country" and not r["_total"]] == pytest.approx(list(hand.share))


def test_a_narrow_table_carries_its_bases_at_the_foot(study):
    df = poll()
    df["half"] = np.where(df.country <= 70, 1.0, 2.0)
    s = study(df, known={**KNOWN, "half": {"measure": "nominal", "values": {"1": "First", "2": "Second"}}}, weight="wt", base="asked")
    t = s.run("crosstabs", {}, rows=["threat"], cols=["half"]).table("Climate change as a threat by half")
    cases, eff = t["rows"][-2], t["rows"][-1]
    assert (cases["row"], cases["stat"], eff["stat"]) == ("Base", "Cases", "Effective n")
    for j, part in enumerate((df[df.half == 1], df[df.half == 2])):
        assert cases[f"c{j}"] == len(part) and eff[f"c{j}"] == pytest.approx(part.wt.sum() ** 2 / (part.wt ** 2).sum())
    assert any(f.startswith("Effective n is the effective sample size") for f in t["footnotes"])
    assert not any(r["row"] == "Base" for r in s.run("crosstabs", {"bases": False}, rows=["threat"], cols=["half"]).tables()[0]["rows"])
    plain = study(df, known=KNOWN)                   # no weight: the counts are the cases
    assert not any(r["row"] == "Base" for r in plain.run("crosstabs", {}, rows=["threat"], cols=["half"]).tables()[0]["rows"])
    # Frequencies says what its cases are worth
    notes = s.run("frequencies", {}, vars=["threat"]).table("Climate")["footnotes"]
    assert any(f"Effective sample size of the {len(df):,} cases asked: {df.wt.sum() ** 2 / (df.wt ** 2).sum():,.0f}." in f for f in notes)


def test_means_ranks_its_groups_and_shows_what_each_is_worth(study):
    df, hand = poll(), by_hand(poll())
    s = study(df, known=KNOWN, weight="wt")
    out = s.run("means", {"order": "mean", "chart": False}, vars=["very"], by=["country"])
    t = out.tables()[0]
    ranked = hand.sort_values("share", ascending=False, kind="stable")
    rows = [r for r in t["rows"] if not r.get("_total")]
    assert [c["label"] for c in t["columns"]][:3] == ["Country", "N", "Effective n"]
    assert [r["g0"] for r in rows[:5]] == [f"Country {int(i):03d}" for i in ranked.index[:5]] and [100 * r["mean"] for r in rows] == pytest.approx(list(ranked.share))
    assert [r["eff"] for r in rows] == pytest.approx(list(ranked.eff))
    assert any(n.startswith("2 groups of Country have fewer than") for n in out.notices())
    coded = s.run("means", {"chart": False}, vars=["very"], by=["country"]).tables()[0]
    assert [r["g0"] for r in coded["rows"][:3]] == ["Country 001", "Country 002", "Country 003"]
    assert "Effective n" not in [c["label"] for c in study(df, known=KNOWN).run("means", {"chart": False}, vars=["very"], by=["country"]).tables()[0]["columns"]]


def test_a_table_takes_every_country_and_still_refuses_what_cannot_be_read(study):
    df = poll()
    s = study(df, known=KNOWN, weight="wt", base="asked")
    rows = s.run("tables", {"stats": ["rowpct"]}, rows=["country"], cols=["threat"]).tables()[0]["rows"]
    assert len([r for r in rows if r.get("stat") == "Row %" and not r.get("_total")]) == COUNTRIES
    rng = np.random.default_rng(1)
    wide = pd.DataFrame({"a": rng.integers(0, MOST_ROWS + 20, 4000).astype(float), "b": rng.integers(0, 3, 4000).astype(float),
                         "c": rng.integers(0, MOST_COLUMNS + 10, 4000).astype(float), "d": rng.integers(0, MOST_COLUMNS + 5, 4000).astype(float)})
    w = study(wide, known={k: {"measure": "nominal"} for k in "abcd"})
    for rows_, cols_ in ((["b"], ["a"]), (["a"], ["b"]), (["c"], ["d"])):      # too many groups either way up, and too many both ways
        with pytest.raises(Problem, match="too large to read"):
            w.run("crosstabs", {}, rows=rows_, cols=cols_)
    with pytest.raises(Problem, match=f"up to {MOST_ROWS} rows"):
        w.run("tables", {}, rows=["a"])
