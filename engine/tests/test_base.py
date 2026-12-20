"""The base of percentages (datasets.base_of_file): what a share is a share
of when a variable has codes marked as missing.

Many surveys publish their percentages out of everyone who was asked
a question, "don't know" and "refused" included, and leaves out only the
people the question was not put to. A file whose base is "asked" must give
those figures from Frequencies, Crosstabs and Tables, while every average
and model goes on leaving the marked codes out.

The check is against the engine's own, R-checked reading of a plain
category. A file with its codes marked and the base set to "asked" must give
the very table, intervals and test that the same data gives with the codes
not marked at all, where "don't know" is a category like any other. And for
everything that is not a count of categories, it must give what the file
gives with the usual base."""

import numpy as np
import pandas as pd
import pytest

VALUES = {"1": "Very serious", "2": "Somewhat serious", "3": "Not a threat", "98": "(DK)", "99": "(Refused)"}


def poll(n: int = 900) -> pd.DataFrame:
    """A made-up poll: a question put to everyone, a follow-up put to some,
    and a weight."""
    rng = np.random.default_rng(23)
    threat = rng.choice([1.0, 2.0, 3.0, 98.0, 99.0], n, p=[.40, .30, .15, .10, .05])
    asked = rng.random(n) < 0.7
    df = pd.DataFrame({
        "threat": threat,
        "harmed": np.where(asked, rng.choice([1.0, 2.0, 98.0], n, p=[.25, .65, .10]), np.nan),      # blank where it was not asked
        "gender": rng.choice([1.0, 2.0], n),
        "region": rng.choice([1.0, 2.0, 3.0], n),
        "age": rng.integers(18, 90, n).astype(float),
        "wt": np.round(rng.uniform(0.3, 3.0, n), 4),
    })
    return df


def known(marked: bool) -> dict:
    return {"threat": {"label": "Climate change as a threat", "measure": "ordinal", "values": VALUES, **({"missing": [98, 99]} if marked else {})},
            "harmed": {"label": "Harmed by severe weather", "measure": "nominal", "values": {"1": "Yes", "2": "No", "98": "(DK)"}, **({"missing": [98]} if marked else {})},
            "gender": {"measure": "nominal", "values": {"1": "Women", "2": "Men"}}, "region": {"measure": "nominal"}}


@pytest.fixture()
def three(study):
    """The poll read three ways: codes marked and counted in the base, codes
    marked and left out, and codes not marked at all."""
    return (study(poll(), known=known(True), weight="wt", base="asked"), study(poll(), known=known(True), weight="wt", base="valid"),
            study(poll(), known=known(False), weight="wt"))


def figures(table: dict, skip=("_total",)) -> list:
    return [[None if isinstance(v, float) and v != v else (round(v, 9) if isinstance(v, float) else v) for k, v in sorted(r.items()) if k not in skip] for r in table["rows"]]


def test_a_percentage_of_everyone_asked_is_the_published_kind(three):
    asked, valid, plain = three
    df = poll()
    by_hand = 100 * df.wt[df.threat == 1].sum() / df.wt.sum()
    of_answers = 100 * df.wt[df.threat == 1].sum() / df.wt[df.threat < 90].sum()
    a = asked.run("frequencies", {"ci": True}, vars=["threat"])
    v = valid.run("frequencies", {"ci": True}, vars=["threat"])
    assert a.row("Climate", value="Very serious")["valid_pct"] == pytest.approx(by_hand) and v.row("Climate", value="Very serious")["valid_pct"] == pytest.approx(of_answers)
    assert by_hand < of_answers - 5, "the two bases must be far enough apart here for the test to tell them apart"
    assert [r["value"] for r in a.table("Climate")["rows"]] == ["Very serious", "Somewhat serious", "Not a threat", "(DK)", "(Refused)", "Total asked"]
    assert [r["value"] for r in v.table("Climate")["rows"]] == ["Very serious", "Somewhat serious", "Not a threat", "Total valid", "Missing", "Total"]
    assert f"{by_hand:.1f}% of the 900 cases asked, “(DK)” and “(Refused)” included" in a.sentences()[0] and "cases with an answer" in v.sentences()[0]
    assert any("everyone asked" in f and "Base for percentages" in f for f in a.table("Climate")["footnotes"]) and not any("everyone asked" in f for f in v.table("Climate")["footnotes"])
    assert a.result["context"]["base"] == "asked" and "base" not in v.result["context"]
    assert a.result["reading"]["base"] == "asked" and "base" not in v.result["reading"]
    assert a.charts()[0]["series"][0]["name"] == "Percent of those asked" and len(a.charts()[0]["categories"]) == 5


def test_the_asked_base_is_the_plain_reading_of_the_same_codes(three):
    """Counted in the base, a marked code is a category like any other: the
    table, the intervals and the test are the ones the file gives when the
    code was never marked."""
    asked, _, plain = three
    a, p = asked.run("frequencies", {"ci": True}, vars=["threat", "harmed"]), plain.run("frequencies", {"ci": True}, vars=["threat", "harmed"])
    for title in ("Climate", "Harmed"):
        rows_a, rows_p = figures(a.table(title)), figures(p.table(title))
        # the figures, row for row; the words differ ("Total asked" for "Total valid")
        assert [[x for x in r if not isinstance(x, str)] for r in rows_a] == [[x for x in r if not isinstance(x, str)] for r in rows_p], title
    a, p = asked.run("crosstabs", {"percentages": ["row", "col", "total"], "expected": True, "residuals": True}, rows=["threat"], cols=["gender"], layer=["region"]), \
        plain.run("crosstabs", {"percentages": ["row", "col", "total"], "expected": True, "residuals": True}, rows=["threat"], cols=["gender"], layer=["region"])
    assert len(a.tables()) == len(p.tables()) == 9
    for ta, tp in zip(a.tables(), p.tables()):
        assert figures(ta) == figures(tp), ta["title"]
    a, p = asked.run("tables", {"stats": ["count", "colpct", "rowpct"]}, rows=["threat", "harmed"], cols=["gender"]), plain.run("tables", {"stats": ["count", "colpct", "rowpct"]}, rows=["threat", "harmed"], cols=["gender"])
    assert figures(a.tables()[0]) == figures(p.tables()[0])


def test_a_question_not_put_to_someone_stays_out_of_the_base(three):
    asked, _, _ = three
    df = poll()
    put = df.harmed.notna()
    out = asked.run("frequencies", vars=["harmed"])
    assert out.row("Harmed", value="Yes")["valid_pct"] == pytest.approx(100 * df.wt[df.harmed == 1].sum() / df.wt[put].sum())
    assert out.row("Harmed", value="Not asked, or blank")["count"] == pytest.approx(df.wt[~put].sum())
    assert f"{int(put.sum())} cases asked, “(DK)” included ({int((~put).sum())} were not asked or left it blank)" in out.sentences()[0]
    cross = asked.run("crosstabs", rows=["harmed"], cols=["gender"])
    assert cross.row("Harmed by", row="Total", stat="Count")["total"] == pytest.approx(df.wt[put].sum())


def test_an_average_never_meets_a_marked_code(three):
    """The base is about counts of categories. A mean, a test on a mean and a
    model read the file as they always have, whatever the base."""
    asked, valid, _ = three
    runs = [("descriptives", {}, {"vars": ["threat", "harmed"]}), ("means", {}, {"vars": ["threat"], "by": ["gender"]}),
            ("ttest_independent", {}, {"vars": ["threat"], "by": ["gender"]}), ("anova_oneway", {}, {"vars": ["threat"], "by": ["region"]}),
            ("regression_linear", {}, {"dependent": ["threat"], "covariates": ["age"], "factors": ["gender"]}),
            ("regression_ordinal", {}, {"dependent": ["threat"], "covariates": ["age"], "factors": []}),
            ("explore", {"normality": False, "plots": []}, {"vars": ["threat"], "by": ["gender"]}),
            ("tables", {"stats": ["mean", "validn"]}, {"rows": ["gender"], "summary": ["threat"]})]
    for proc, options, slots in runs:
        a, v = asked.run(proc, options, **slots), valid.run(proc, options, **slots)
        assert [figures(t) for t in a.tables()] == [figures(t) for t in v.tables()], proc
        assert "base" not in a.result["context"], f"{proc} counted no marked code, so its result must not say it did"
    df = poll()
    real = df.threat < 90
    assert asked.run("descriptives", vars=["threat"]).tables()[0]["rows"][0]["mean"] == pytest.approx(np.average(df.threat[real], weights=df.wt[real]))
    # Frequencies' own statistics and its histogram are about the answers too.
    stats = asked.run("frequencies", {"statistics": True}, vars=["threat"]).table("statistics")["rows"][0]
    assert stats["n"] == int(real.sum()) and stats["max"] == 3 and stats["mean"] == pytest.approx(np.average(df.threat[real], weights=df.wt[real]))


def test_a_filter_and_a_split_read_the_marked_codes_as_missing(study):
    """Select cases and Split file are not counts of categories: under either
    base "threat <> 1" does not pick up the people who said "don't know"."""
    df = poll()
    s = study(df, known=known(True), weight="wt", base="asked", filter={"expr": "threat <> 1"})
    out = s.run("frequencies", vars=["gender"])
    assert out.row("gender", value="Total valid")["count"] == pytest.approx(df.wt[df.threat.isin([2, 3])].sum())
    out = s.run("frequencies", vars=["threat"])
    assert [r["value"] for r in out.table("Climate")["rows"]] == ["Somewhat serious", "Not a threat", "Total asked"]


def test_measures_of_order_are_not_given_over_a_dont_know(study):
    df = poll()
    s = study(df, known=known(True), base="asked")
    out = s.run("crosstabs", {"measures": ["nominal", "ordinal"]}, rows=["threat"], cols=["region"])
    assert any("no place in an order" in n for n in out.notices()) and not [r for r in out.table("strength")["rows"] if "Gamma" in r["measure"]]
    assert not [r for r in out.table("chi-square")["rows"] if "Linear" in r["test"]]
    s = study(df, known=known(True), base="valid")
    out = s.run("crosstabs", {"measures": ["nominal", "ordinal"]}, rows=["threat"], cols=["region"])
    assert [r for r in out.table("strength")["rows"] if "Gamma" in r["measure"]] and [r for r in out.table("chi-square")["rows"] if "Linear" in r["test"]]


def test_the_base_of_a_file(files, study):
    from tally_engine import transforms
    from tally_engine.datasets import base_of_file

    assert base_of_file(None) == "valid" and base_of_file({"source": {"kind": "upload"}}) == "valid"
    assert base_of_file({}) == "valid" and base_of_file({"base": "asked"}) == "asked" and base_of_file({"base": "nonsense"}) == "valid"
    s = study(poll(), known=known(True), weight="wt")
    said = transforms.apply(files, s.meta["id"], "base", {"base": "asked"})
    assert said["meta"]["base"] == "asked" and "everyone asked" in said["say"]
    assert files.undo(s.meta["id"]).get("base") is None, "the base is undone like any change to how a file is read"
