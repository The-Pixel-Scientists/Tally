"""Weights that match a population (procedures/weighting.py), against R's
survey package (reference/make_weighting_reference.R)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from conftest import data
from test_compare import KNOWN

from tally_engine.procedures.weighting import rake, shares, smallest_cap

R = json.loads((Path(__file__).parent / "reference" / "weighting_reference.json").read_text())
GENDER = {"vars": ["gender"], "cells": [{"at": ["1"], "share": 60.0}, {"at": ["2"], "share": 40.0}]}
REGION = {"vars": ["region"], "cells": [{"at": ["1"], "share": 40.0}, {"at": ["2"], "share": 30.0}, {"at": ["3"], "share": 10.0}, {"at": ["4"], "share": 20.0}]}
WORRY = {"vars": ["worry"], "cells": [{"at": ["1"], "share": 20.0}, {"at": ["2"], "share": 30.0}, {"at": ["3"], "share": 50.0}]}
CELLS = [10, 15, 12, 13, 18, 12, 11, 9]


def margin(name, *figures):
    return {"vars": [name], "cells": [{"at": [str(i)], "share": float(x)} for i, x in enumerate(figures, 1)]}


@pytest.fixture()
def s(study):
    return study(data("study"), known=KNOWN)


def weights_of(st, options, **slots):
    """Run it as the page does, keeping the weight, and read it back."""
    out = st.run(*("rake", options), **slots)
    kept = st.run_keeping("rake", options, **slots)
    meta = st.files.read_meta(st.meta["id"])
    return out, st.files.read_frame(meta)[kept.result["saved"][0]].to_numpy(), kept


def same(w, r, out):
    w = w / np.nanmean(w)
    np.testing.assert_allclose(w[:15], r["first"], rtol=1e-8)
    row = out.table("The weights")["rows"][0]
    assert row["lo"] == pytest.approx(r["lo"], rel=1e-8) and row["hi"] == pytest.approx(r["hi"], rel=1e-8) and row["deff"] == pytest.approx(r["deff"], rel=1e-8)


def test_raking_two_variables(study):
    s = study(data("study"), known=KNOWN)
    out = s.run("rake", {"targets": [{"vars": ["gender"], "cells": [{"at": ["1"], "share": 60}, {"at": ["2"], "share": 40}]},
                                     {"vars": ["region"], "cells": [{"at": ["1"], "share": 40}, {"at": ["2"], "share": 30}, {"at": ["3"], "share": 10}, {"at": ["4"], "share": 20}]}],
                         "keep": False}, vars=["gender", "region"])
    assert "saved" not in out.result
    row = out.table("The weights")["rows"][0]
    assert row["deff"] == pytest.approx(R["rake_two"]["deff"], rel=1e-8)
    out, w, _ = weights_of(s, {"targets": [GENDER, REGION]}, vars=["gender", "region"])
    same(w, R["rake_two"], out)
    # Every category has the population's share.
    for r in out.table("sample and the population")["rows"]:
        assert r["weighted"] == pytest.approx(r["population"], abs=1e-6)


def test_raking_from_a_design_weight(s):
    options = {"targets": [WORRY, REGION, GENDER]}               # in any order
    out, w, _ = weights_of(s, options, vars=["gender", "region", "worry"], start=["wt"])
    same(w, R["rake_from_weight"], out)


def test_post_stratification(s):
    cells = [{"at": [str(1 + i % 4), str(1 + i // 4)], "share": x} for i, x in enumerate(CELLS)]
    out, w, _ = weights_of(s, {"method": "cells", "targets": [{"vars": ["region", "gender"], "cells": cells}]}, vars=["gender", "region"], start=["wt"])
    same(w, R["cells"], out)
    assert out.table("sample and the population")["rows"][0]["category"] == "Women, North"


def test_a_cap_keeps_the_shares_and_stays_as_close_as_it_can(s):
    wide = [GENDER, margin("region", 20, 10, 55, 15), margin("worry", 55, 15, 30)]
    slots = {"vars": ["gender", "region", "worry"]}
    out, w, _ = weights_of(s, {"targets": wide}, **slots)
    same(w, R["uncapped"], out)
    assert w.max() > 2.5
    out, w, _ = weights_of(s, {"targets": wide, "limit": True, "cap": 2.5}, **slots)
    same(w, R["capped"], out)
    assert int(np.sum(w > 2.5 - 1e-9)) == R["capped"]["at_cap"]
    for r in out.table("sample and the population")["rows"]:
        assert r["weighted"] == pytest.approx(r["population"], abs=1e-6)
    # A cap no weights can keep to says what the lowest one is, and that one works.
    with pytest.raises(Exception, match=r"The lowest cap that allows them is about (\d\.\d+)") as e:
        s.run("rake", {"targets": wide, "limit": True, "cap": 1.5}, **slots)
    least = float(str(e.value).split("is about ")[1].split(". ")[0])
    assert s.run("rake", {"targets": wide, "limit": True, "cap": least + 0.01}, **slots).table("The weights")["rows"][0]["hi"] <= least + 0.01 + 1e-9


def test_a_cap_when_cases_start_from_different_weights():
    """The answer is min(d exp(x'b), cap): under the cap, the weights over
    their starts are products of one factor for each category."""
    d = data("study")
    base, codes = d["wt"].to_numpy(), [d["gender"].to_numpy() - 1, d["region"].to_numpy() - 1]
    w, _, gap = rake(base, codes, [np.array([0.65, 0.35]), np.array([0.4, 0.3, 0.1, 0.2])], cap=2.2)
    assert gap < 1e-9 and w.max() == pytest.approx(2.2) and np.sum(w > 2.2 - 1e-9) > 5
    free = w < 2.2 - 1e-9
    X = np.column_stack([codes[0] == 0, *(codes[1] == i for i in range(4))]).astype(float)
    y = np.log(w / base)
    b = np.linalg.lstsq(X[free], y[free], rcond=None)[0]
    np.testing.assert_allclose(X[free] @ b, y[free], atol=1e-7)
    assert np.all((X @ b)[~free] >= y[~free] - 1e-7)


def test_cases_with_no_answer(study):
    d = data("study")
    d.loc[d["age"].isna() | (d["id"] % 37 == 0), "region"] = np.nan
    gone = int(d["region"].isna().sum())
    s = study(d, known=KNOWN)
    options = {"targets": [GENDER, REGION]}
    out, w, _ = weights_of(s, options, vars=["gender", "region"])
    same(w, R["unanswered"], out)
    table = out.table("sample and the population")
    assert any(f"{gone} cases have no answer on Region" in f for f in table["footnotes"])
    assert out.row("sample and the population", category="North")["weighted"] == pytest.approx(40)
    out, w, kept = weights_of(s, {**options, "missing": "leave"}, vars=["gender", "region"])
    assert np.isnan(w).sum() == gone and np.nanmean(w) == pytest.approx(1)
    assert any(f"{gone} cases get no weight ({gone} with no answer on one of the variables)" in x for x in out.notices())


def test_figures_may_be_percentages_shares_or_numbers_of_people(s):
    slots = {"vars": ["gender"]}
    of = lambda *x, **o: s.run("rake", {"targets": [margin("gender", *x)], **o}, **slots)
    a, b, c = of(60, 40), of(0.6, 0.4), of(6_000_000, 4_000_000)
    assert a.tables() == b.tables() == c.tables()
    assert any("add up to 96, not 100" in f for f in of(56, 40).table("sample and the population")["footnotes"])
    # A population size makes the weights add up to it.
    _, w, _ = weights_of(s, {"targets": [margin("gender", 60, 40)], "total": 10_000_000}, **slots)
    assert w.sum() == pytest.approx(10_000_000) and w[data("study")["gender"] == 1].sum() == pytest.approx(6_000_000)


def test_the_weight_goes_on_the_file_and_undo_takes_it_off(study):
    s = study(data("study"), known=KNOWN, weight="wt", design={"kind": "survey", "strata": "region", "cluster": "clinic"})
    options = {"targets": [GENDER], "name": "census weight"}
    out = s.run("rake", options, vars=["gender"])
    assert any("weighted by wt, which played no part" in n for n in out.notices())
    assert out.result["context"]["weight"] is None
    kept = s.run_keeping("rake", options, vars=["gender"], start=["wt"])
    meta = s.files.read_meta(s.meta["id"])
    assert kept.result["saved"] == ["census_weight"] and meta["weight"] == "census_weight"
    assert meta["design"] == {"kind": "survey", "strata": "region", "cluster": "clinic"}, "the sample was still drawn that way"
    assert any("The file is now weighted by census_weight" in n for n in kept.notices())
    assert s.files.undo(meta["id"])["weight"] == "wt"
    s.run_keeping("rake", {**options, "use": False}, vars=["gender"])
    meta = s.files.read_meta(s.meta["id"])
    assert meta["weight"] == "wt" and "census_weight" in [v["name"] for v in meta["variables"]]


def test_only_the_cases_in_use_are_weighted(study):
    s = study(data("study"), known=KNOWN, filter={"expr": "age >= 30"}, split=["region"])
    out, w, _ = weights_of(s, {"targets": [GENDER]}, vars=["gender"])
    used = (data("study")["age"] >= 30).to_numpy()
    assert (np.isfinite(w) == used).all() and out.table("The weights")["rows"][0]["n"] == used.sum()
    assert any(f"{(~used).sum()} set aside by the filter" in n for n in out.notices())


def test_what_it_refuses(s, study):
    run = lambda targets, st=s, names=("gender", "region"), **o: st.run("rake", {"targets": targets, **o}, vars=list(names))
    with pytest.raises(Exception, match="Give the population figure for “North”"):
        run([GENDER])
    with pytest.raises(Exception, match="Give the population figure for “East”"):
        run([GENDER, {"vars": ["region"], "cells": [c if c["at"] != ["3"] else {"at": ["3"], "share": None} for c in REGION["cells"]]}])
    with pytest.raises(Exception, match="No case is “5”"):
        run([GENDER, margin("region", 30, 30, 10, 20, 10)])
    run([GENDER, margin("region", 40, 30, 10, 20, 0)])         # nought for a category with no cases is no trouble
    with pytest.raises(Exception, match="is nought, but 118 cases are in it"):
        run([GENDER, margin("region", 40, 40, 20, 0)])
    with pytest.raises(Exception, match="nought or more"):
        run([GENDER, margin("region", 40, 40, 30, -10)])
    with pytest.raises(Exception, match="needs a number for each category"):
        run([{"vars": ["gender"], "cells": [{"at": ["1"], "share": "many"}]}])
    with pytest.raises(Exception, match="cannot also be one of the variables"):
        s.run("rake", {"targets": [GENDER]}, vars=["gender"], start=["gender"])
    with pytest.raises(Exception, match="Cut it into bands"):
        run([], names=["id"])
    # Two variables that are one: their figures contradict each other.
    d = data("study").assign(sex=lambda x: x["gender"])
    with pytest.raises(Exception, match="cannot all be met at once"):
        run([GENDER, margin("sex", 50, 50)], st=study(d, known=KNOWN), names=("gender", "sex"))


def test_text_categories_and_warnings(study):
    d = data("study")
    d["place"] = np.where(d["id"] <= 12, "Orkney", d["transport"])
    s = study(d, known=KNOWN)
    out = s.run("rake", {"targets": [{"vars": ["place"], "cells": [{"at": [k], "share": v} for k, v in {"Orkney": 30, "Car": 40, "Walk": 10, "Bus": 10, "Cycle": 10}.items()]}]}, vars=["place"])
    said = " ".join(out.notices())
    assert "The weights vary a good deal" in said and "Fewer than 30 cases stand for the whole of “Orkney” (12)" in said
    assert "Orkney" in out.charts()[0]["headline"]


def test_the_dialogs_list_of_categories(s):
    s.meta = s.files.read_meta(s.meta["id"])
    one, two = shares(s.files, s.meta, ["gender", "region"], False)
    assert one["vars"] == ["gender"] and one["cells"][0] == {"at": ["1"], "label": "Women", "n": 287, "share": pytest.approx(100 * 287 / 600)}
    (both,) = shares(s.files, s.meta, ["gender", "region"], True, "wt")
    d = data("study")
    assert both["cells"][0]["at"] == ["1", "1"] and both["cells"][0]["label"] == "Women, North"
    assert both["cells"][0]["share"] == pytest.approx(100 * d.loc[(d["gender"] == 1) & (d["region"] == 1), "wt"].sum() / d["wt"].sum())
    assert shares(s.files, s.meta, [], False) == []


def sketch(out, frame):
    """What the lines shown under a result give, run on this file."""
    space = {"DF": frame}
    exec(out.result["code"].replace('pd.read_csv("your-file.csv")', "DF"), space)
    return space["d"]["w"]


def test_the_sketch_gives_the_same_weights(s):
    for options, slots in (({"targets": [GENDER, REGION]}, {"vars": ["gender", "region"], "start": ["wt"]}),
                           ({"method": "cells", "targets": [{"vars": ["region", "gender"], "cells": [{"at": [str(1 + i % 4), str(1 + i // 4)], "share": x} for i, x in enumerate(CELLS)]}]}, {"vars": ["gender", "region"]})):
        out = s.run("rake", options, **slots)
        assert sketch(out, data("study")).max() == pytest.approx(out.table("The weights")["rows"][0]["hi"], rel=1e-9)


@pytest.mark.parametrize("missing", ["keep", "leave"])
@pytest.mark.parametrize("method", ["rake", "cells"])
def test_the_sketch_treats_no_answer_as_the_result_does(study, missing, method):
    d = data("study")
    d.loc[d["id"] % 11 == 0, "region"] = np.nan
    s = study(d, known=KNOWN)
    targets = [GENDER, REGION] if method == "rake" else [{"vars": ["gender", "region"], "cells": [{"at": [str(1 + i // 4), str(1 + i % 4)], "share": x} for i, x in enumerate(CELLS)]}]
    out, w, _ = weights_of(s, {"method": method, "targets": targets, "missing": missing}, vars=["gender", "region"])
    shown = sketch(out, d)
    np.testing.assert_allclose(shown, w[shown.index], rtol=1e-8)
    assert len(shown) == np.isfinite(w).sum()


def test_the_sketch_says_it_leaves_the_cap_out(s):
    options = {"targets": [GENDER, margin("region", 20, 10, 55, 15)]}
    slots = {"vars": ["gender", "region"]}
    assert "cap" not in s.run("rake", options, **slots).result["code"]
    assert "leaves out the cap of 2.5 times the average" in s.run("rake", {**options, "limit": True, "cap": 2.5}, **slots).result["code"]


def test_a_frequency_weight_on_the_file_is_not_blamed_for_the_count(study):
    d = data("study").assign(times=2)
    out = study(d, known=KNOWN, weight="times", design={"kind": "frequency"}).run("rake", {"targets": [GENDER]}, vars=["gender"])
    assert out.table("The weights")["rows"][0]["n"] == 600
    assert not any("number of cases" in n or "stands for" in n for n in out.notices())


def test_the_script_repeats_the_run_as_it_was_made(study):
    """The new weight goes on the file once it has been made, so the script must not start from it."""
    s = study(data("study"), known=KNOWN)
    kept = s.run_keeping("rake", {"targets": [GENDER], "name": "census"}, vars=["gender"])
    assert s.files.read_meta(s.meta["id"])["weight"] == "census"
    assert kept.result["reading"].get("weight") is None


def test_figures_that_contradict_each_other_are_refused_at_once(monkeypatch):
    from tally_engine.procedures import weighting

    monkeypatch.setattr(weighting, "ROUNDS", weighting.SLOW)
    rng = np.random.default_rng(5)
    a = rng.integers(0, 2, 5000)
    b = np.where(rng.random(5000) < 0.5, a, 2)
    with pytest.raises(weighting.NotMet) as e:        # most of a's second group cannot be had with so little of b's
        rake(np.ones(5000), [a, b], [np.array([0.1, 0.9]), np.array([0.6, 0.2, 0.2])])
    assert e.value.least is None


def test_many_cases_are_quick():
    rng = np.random.default_rng(3)
    n = 1_000_000
    codes = [rng.integers(0, k, n) for k in (2, 6, 12, 9)]
    want = [rng.dirichlet(np.full(k, 20.0)) for k in (2, 6, 12, 9)]
    w, rounds, gap = rake(np.ones(n), codes, want)
    assert gap < 1e-9 and rounds < 100 and w.mean() == pytest.approx(1)
    assert np.bincount(codes[2], weights=w)[3] / n == pytest.approx(want[2][3])
    assert smallest_cap(codes, want) < w.max()


def test_the_guide_offers_it(study):
    from tally_engine.chooser import cautions, suggest

    s = study(data("study"), known=KNOWN, weight="wt")
    meta = s.files.read_meta(s.meta["id"])
    (one,) = suggest(meta, "population", {"vars": ["gender", "age", "region"]})
    assert one["procedure"] == "rake" and one["slots"] == {"vars": ["gender", "region"], "start": ["wt"]}
    (said,) = [c for c in cautions(s.files, meta, "population", {"vars": ["gender", "age", "region"]}) if c["kind"] == "needs_bands"]
    assert said["variable"] == "age" and "Cut it into bands first" in said["text"]
    assert suggest(meta, "population", {"vars": ["age"]}) == []
