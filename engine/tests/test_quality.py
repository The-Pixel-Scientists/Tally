"""The data check (engine/quality.py): that it finds each fault it is meant
to, leaves alone what only looks like one, that each remedy it offers puts
its finding right and can be undone, that its answer is kept until the file
changes, and that nothing it reads from a file reaches a log."""

import numpy as np
import pandas as pd
import pytest

from conftest import Study

from tally_engine import quality, transforms
from tally_engine.datasets import build_variables, tidy_frame
from test_engine import ME, client, upload  # noqa: F401  (client is a fixture)


def faulty(n: int = 400) -> pd.DataFrame:
    """A made-up survey with one of each fault planted in it."""
    rng = np.random.default_rng(7)
    df = pd.DataFrame({
        "respondent_id": np.arange(1, n + 1).astype(float),
        "age": rng.integers(18, 90, n).astype(float),
        "trust": rng.integers(1, 6, n).astype(float),
        "income": np.round(rng.normal(30000, 4000, n)),
        "region": rng.choice(["North", "South", "East", "West"], n),
        "spend": [f"{v:,}" for v in rng.integers(1000, 9000, n)],
        "notes": [None] * n,
        "country": ["UK"] * n,
        "rare": [np.nan] * n,
        "w": rng.uniform(0.5, 1.5, n),
    })
    df.loc[:29, "trust"] = 99                                        # a "don't know" code among answers of 1 to 5
    df.loc[5, "income"] = 9_000_000                                  # a slip of the decimal point
    df.loc[10:13, "region"] = ["north", "NORTH ", "North", " south"]  # one answer, several spellings
    df.loc[14:16, "region"] = "-"                                    # a placeholder
    df.loc[3, "spend"] = "unknown"                                   # the one word that makes a number column text
    df.loc[:19, "rare"] = rng.integers(1, 4, 20).astype(float)       # 95% missing
    df.loc[7, "respondent_id"] = 9                                   # two people, one identifier
    df.loc[20, "w"] = 0                                              # a case the weight leaves out
    df = pd.concat([df, df.iloc[[50, 51]]], ignore_index=True)       # two records entered twice
    df.loc[len(df)] = [5000.0] + [None] * 9                          # a case with an identifier and nothing else
    return df


def run(df: pd.DataFrame, known: dict | None = None, weight: str | None = None) -> dict:
    df = tidy_frame(df)
    meta = {"id": "x", "rows": len(df), "weight": weight, "tag": "t", "variables": build_variables(df, known or {})}
    out = quality.check(meta, df)
    return {f["id"]: f for f in out["findings"]} | {"_all": out}


def names(finding: dict) -> list[str]:
    return [v["name"] for v in finding["vars"]]


def test_the_check_finds_each_fault_that_was_planted():
    got = run(faulty(), {"trust": {"values": {"1": "Not at all", "5": "A lot"}}}, weight="w")
    out = got.pop("_all")
    assert set(got) == {"duplicate_ids", "weight_unusable", "no_answer_codes", "no_answer_text", "numbers_as_text", "untidy_text",
                        "duplicate_cases", "empty_cases", "empty_variables", "mostly_missing", "far_out", "constant"}
    assert out["counts"] == {"fix": 6, "look": 5, "note": 1} and out["cases"] == 403 and out["variables"] == 10
    assert [f["level"] for f in out["findings"]] == ["fix"] * 6 + ["look"] * 5 + ["note"], "the heaviest findings come first"
    assert names(got["no_answer_codes"]) == ["trust"] and "99 (30 cases)" in got["no_answer_codes"]["vars"][0]["note"]
    assert got["no_answer_codes"]["fix"]["args"] == {"items": [{"name": "trust", "codes": [99.0]}]}
    assert names(got["no_answer_text"]) == ["region"] and got["no_answer_text"]["fix"]["args"] == {"items": [{"name": "region", "codes": ["-"]}]}
    assert names(got["numbers_as_text"]) == ["spend"] and "unknown" in got["numbers_as_text"]["vars"][0]["note"]
    assert names(got["untidy_text"]) == ["region"] and "2 answers" in got["untidy_text"]["vars"][0]["note"]
    assert names(got["duplicate_ids"]) == ["respondent_id"] and "fix" not in got["duplicate_ids"], "which of two people to keep is not a one-click choice"
    assert got["duplicate_cases"]["cases"] == 2 and got["duplicate_cases"]["fix"]["args"] == {"what": "duplicates"}
    assert got["empty_cases"]["cases"] == 1 and "but the identifier" in got["empty_cases"]["detail"]
    assert names(got["empty_variables"]) == ["notes"] and got["empty_variables"]["fix"] == {"label": "Delete it", "op": "delete_variables", "args": {"vars": ["notes"]}}
    assert names(got["mostly_missing"]) == ["rare"] and names(got["constant"]) == ["country"]
    assert names(got["far_out"]) == ["income"] and "9,000,000" in got["far_out"]["vars"][0]["note"]
    assert got["weight_unusable"]["cases"] == 2, "the case with a weight of nought and the case with none"
    for f in out["findings"]:
        assert f["title"] and f["detail"].endswith(".") and "\u2014" not in f["title"] + f["detail"]
        assert all(not k.startswith("_") for v in f["vars"] for k in v), "working figures do not go to the page"


def test_a_large_file_is_checked_a_few_variables_at_a_time(client, monkeypatch):
    """Several survey waves in one file can be too large to hold whole, so the
    check reads it a batch of variables at a time. It must find what it finds
    in the same file held whole: copies of a case, empty cases and all."""
    df = tidy_frame(faulty())
    meta = {"id": "x", "rows": len(df), "weight": "w", "tag": "t", "variables": build_variables(df)}
    whole = quality.check(meta, df)
    monkeypatch.setattr(quality, "BATCH", 3)
    reads = []
    in_batches = quality.check(meta, quality.Columns(list(df.columns), len(df), lambda names: (reads.append(list(names)), df[list(names)])[1]))
    assert in_batches == whole and {f["id"] for f in whole["findings"]} >= {"duplicate_cases", "empty_cases", "duplicate_ids"}
    assert max(len(r) for r in reads) == 3 and len(reads) > len(df.columns) / 3, "never more than a batch at once"
    # Through the page's own route: a file over the size limit goes the same way, and gives the same answer.
    f = upload(client, df)
    url = f"/files/{f['id']}/check"
    usual = client.get(url, headers=ME).json()["check"]
    monkeypatch.setattr(quality, "WHOLE", 10)
    monkeypatch.setattr(quality, "RULES", quality.RULES + 100)       # so the kept answer is not reused
    again = client.get(url, headers=ME).json()["check"]
    assert again["findings"] == usual["findings"] and again["counts"] == usual["counts"] and again["cases"] == len(df)


def test_a_tidy_file_has_nothing_to_report():
    rng = np.random.default_rng(3)
    n = 300
    df = pd.DataFrame({"id": np.arange(n).astype(float), "age": rng.integers(18, 90, n).astype(float), "score": rng.normal(50, 10, n),
                       "group": rng.choice(["a", "b", "c"], n), "seen": pd.Timestamp("2026-01-01") + pd.to_timedelta(rng.integers(0, 300, n), unit="D")})
    out = run(df)["_all"]
    assert out["findings"] == [] and out["counts"] == {"fix": 0, "look": 0, "note": 0}


def test_what_only_looks_like_a_fault_is_left_alone():
    rng = np.random.default_rng(11)
    n = 500
    df = pd.DataFrame({
        "age": np.r_[rng.integers(18, 96, n - 3), [97, 98, 99]].astype(float),      # 99 is an age here, not a code
        "agree": rng.integers(1, 6, n).astype(float),                               # labels on the two ends of a scale only
        "household_id": np.repeat(np.arange(n // 5), 5).astype(float),              # shared on purpose: a household's number
        "phone": rng.choice(["01234 567890", "020 7946 0000", "07700 900123"], n),  # digits that are not a quantity
        "weight": rng.normal(75, 12, n).round(1),                                   # a person's weight
        "answered": rng.choice(["yes", "no"], n),
    })
    got = run(df, {"agree": {"values": {"1": "Strongly disagree", "5": "Strongly agree"}}, "weight": {"label": "Body weight (kg)"}})
    assert got["_all"]["findings"] == [], [f["id"] for f in got["_all"]["findings"]]
    # A handful of questions and many people: the same answers twice is no fault, and there is no remedy to offer when it is rarer.
    few = pd.DataFrame({"q1": rng.integers(1, 3, n).astype(float), "q2": rng.integers(1, 3, n).astype(float)})
    assert "duplicate_cases" not in run(few)
    some = pd.DataFrame({"q1": np.arange(n) % 97.0, "q2": np.arange(n) % 89.0, "q3": rng.choice(["a", "b"], n)})
    some = pd.concat([some, some.iloc[:5]], ignore_index=True)
    again = run(some)["duplicate_cases"]
    assert again["cases"] == 5 and "fix" not in again and "can simply have given the same answers" in again["detail"]
    # A person who refused every question is still a respondent: only a case of blanks is empty.
    refused = pd.DataFrame({"id": [1.0, 2.0, 3.0, 4.0], "q1": [1.0, 2.0, 9.0, np.nan], "q2": [2.0, 1.0, 9.0, np.nan]})
    marked = run(refused, {"q1": {"missing": [9]}, "q2": {"missing": [9]}})
    assert marked["empty_cases"]["cases"] == 1


def test_a_code_is_found_by_its_label_or_by_standing_clear_of_the_answers():
    rng = np.random.default_rng(5)
    n = 300
    df = pd.DataFrame({"safe": rng.choice([1.0, 2.0, 3.0, 8.0], n), "hours": np.r_[rng.integers(0, 60, n - 4), [-9, -9, 999, 999]].astype(float),
                       "marked": rng.choice([1.0, 2.0, 99.0], n), "stray": rng.choice([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], n, p=[.2, .2, .2, .2, .19, .01])})
    known = {"safe": {"values": {"1": "Yes", "2": "No", "3": "Sometimes", "8": "(Don't know)"}}, "marked": {"missing": [99]},
             "stray": {"values": {"1": "a", "2": "b", "3": "c", "4": "d", "5": "e"}}}
    got = run(df, known)
    notes = {v["name"]: v["note"] for v in got["no_answer_codes"]["vars"]}
    assert set(notes) == {"safe", "hours"}, "a code already marked as missing is not reported again"
    assert notes["safe"].startswith("8 (") and notes["hours"].startswith("-9, 999 (4 cases)")
    assert names(got["unlabelled_values"]) == ["stray"] and got["unlabelled_values"]["vars"][0]["note"].startswith("6 (")
    assert "far_out" not in got, "999 in hours is reported once, as a code, and not again as a value far from the rest"


def test_an_answer_the_file_names_and_a_short_code_are_not_faults():
    """What the check once got wrong on a real survey wave: an answer
    labelled "Other" under the number 97, Namibia's country code, and the
    survey weight itself."""
    rng = np.random.default_rng(13)
    n = 600
    iso = ["GB", "FR", "DE", "KE", "MW", "PE", "IN", "BR", "ZA", "NA", "US", "JP"]
    df = pd.DataFrame({
        "source": rng.choice([1.0, 2.0, 3.0, 97.0], n, p=[.4, .3, .2, .1]),      # 97 is labelled "Other": an answer the file names
        "trust": rng.choice([1.0, 2.0, 3.0, 97.0], n, p=[.4, .3, .2, .1]),       # 97 with no label, well clear of 1 to 3: a code
        "worry": rng.choice([1.0, 2.0, 3.0, 97.0], n, p=[.4, .3, .2, .1]),       # 97 labelled "(Refused)": a code by its label
        "iso2": rng.choice(iso, n),                                              # NA is Namibia
        "answer": rng.choice(["Yes", "No", "NA"], n),                            # NA is a blank
        "PROJWT": rng.lognormal(8, 1.3, n),                                      # a survey weight is uneven on purpose
        "WGT": rng.lognormal(0, 1.3, n),
        "income": np.r_[rng.normal(30000, 4000, n - 1), [9_000_000]].round(),    # a slip of the decimal point is still found
    })
    labels = {"1": "Radio", "2": "Television", "3": "Internet"}
    got = run(df, {"source": {"values": {**labels, "97": "Other"}}, "trust": {"values": labels}, "worry": {"values": {**labels, "97": "(Refused)"}}}, weight="PROJWT")
    assert sorted(names(got["no_answer_codes"])) == ["trust", "worry"], "an answer the file gives a name to is an answer, whatever its number"
    assert names(got["no_answer_text"]) == ["answer"], "NA among country codes is Namibia; NA among yes and no is a blank"
    assert names(got["far_out"]) == ["income"], "a survey weight is not a measure with outliers"
    assert "weight_uneven" in got, "what there is to say about an uneven weight is said once, by the weight's own check"
    # A column of short codes with a real placeholder in it keeps its finding.
    mixed = pd.DataFrame({"iso2": rng.choice(iso + ["-"], n)})
    assert names(run(mixed)["no_answer_text"]) == ["iso2"] and "“-”" in run(mixed)["no_answer_text"]["vars"][0]["note"] and "NA" not in run(mixed)["no_answer_text"]["vars"][0]["note"]


def test_a_weight_left_switched_off_and_a_lopsided_one():
    rng = np.random.default_rng(2)
    n = 200
    df = pd.DataFrame({"q": rng.integers(1, 4, n).astype(float), "wgt": rng.uniform(0.4, 2.2, n)})
    off = run(df)["weight_not_set"]
    assert off["fix"] == {"label": "Weight cases by wgt", "op": "weight", "args": {"var": "wgt"}}
    assert "weight_not_set" not in run(df, weight="wgt")
    df.loc[0, "wgt"] = 400.0
    uneven = run(df, weight="wgt")["weight_uneven"]
    assert "equally weighted cases out of 200" in uneven["detail"]


@pytest.mark.parametrize("name, label, weight", [
    ("WTMEC2YR", "Full Sample 2 Year MEC Exam Weight", True), ("WTSSPS", "", True), ("pspwght", "Post-stratification weight", True), ("anweight", "", True), ("PERWT", "", True), ("_LLCPWT", "", True),
    ("w8", "Cross-sectional survey weight", True), ("grossing", "Weighting factor", True),
    ("BMXWT", "Weight (kg)", False), ("weight", "Body weight in pounds", False), ("birthweight", "", False), ("WTLOST", "Weight lost in a year", False), ("WHQ030", "How do you consider your weight", False),
    ("q7", "Respondent's current weight", False), ("currentweight", "", False), ("m4", "Sample member’s weight", False), ("w1", "Respondent weighting", True), ("w2", "Interview weight", True),
    ("swtich", "", False), ("growth", "", False),
])
def test_a_weight_is_known_by_the_names_large_surveys_give_it(name, label, weight):
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"q": rng.integers(1, 4, 200).astype(float), name: rng.uniform(20, 90, 200)})
    assert ("weight_not_set" in run(df, {name: {"label": label}})) is weight


def test_the_strata_and_clusters_a_file_names_are_offered_with_its_weight(client):
    rng = np.random.default_rng(4)
    n = 240
    df = pd.DataFrame({"q": rng.integers(1, 4, n).astype(float), "SDMVSTRA": np.repeat(np.arange(1.0, 7), 40), "SDMVPSU": np.tile(np.repeat([1.0, 2], 20), 6), "WTMEC2YR": rng.uniform(5e3, 9e4, n)})
    f = upload(client, df, "exam.csv")
    url, change = f"/files/{f['id']}/check", f"/files/{f['id']}/transform"

    def found():
        return {x["id"]: x for x in client.get(url, headers=ME).json()["check"]["findings"]}
    off = found()["weight_not_set"]["fix"]
    assert off == {"label": "Weight cases by WTMEC2YR, with strata SDMVSTRA and clusters SDMVPSU", "op": "weight", "args": {"var": "WTMEC2YR", "strata": "SDMVSTRA", "cluster": "SDMVPSU"}}
    client.post(change, json={"op": "weight", "var": "WTMEC2YR"}, headers=ME)
    alone = found()["design_not_set"]
    assert "surer than they are" in alone["detail"] and [v["name"] for v in alone["vars"]] == ["SDMVSTRA", "SDMVPSU"]
    done = client.post(change, json={"op": alone["fix"]["op"], **alone["fix"]["args"]}, headers=ME).json()["file"]
    assert done["design"]["strata"] == "SDMVSTRA" and done["design"]["cluster"] == "SDMVPSU"
    assert not {"design_not_set", "weight_not_set"} & set(found())


def test_half_a_design_is_never_offered_as_the_whole():
    """Two that could be the clusters, or the strata, are not guessed between, and nor is the other half used alone."""
    n = 200
    wt, psu = np.random.default_rng(1).uniform(0.5, 2, n), np.repeat(np.arange(1.0, 21), 10)
    strata = np.repeat(np.arange(1.0, 6), 40)
    for more in ({"psu": psu, "cluster_2": np.repeat(np.arange(1.0, 41), 5)}, {"stratum": strata, "psu": psu, "cluster_2": np.repeat(np.arange(1.0, 41), 5)},
                 {"stratum": strata, "strata_2": np.repeat(np.arange(1.0, 11), 20), "psu": np.tile([1.0, 2], 100)}, {"psu": np.tile([1.0, 2], 100)}):
        df = pd.DataFrame({**more, "wt": wt})
        assert run(df)["weight_not_set"]["fix"]["args"] == {"var": "wt"}, list(more)
        assert "design_not_set" not in run(df, weight="wt"), list(more)
    whole = run(pd.DataFrame({"stratum": strata, "psu": psu, "wt": wt}))["weight_not_set"]["fix"]["args"]
    assert whole == {"var": "wt", "strata": "stratum", "cluster": "psu"}


@pytest.mark.parametrize("name, label", [("Cluster", "K-means cluster"), ("Cluster", "Hierarchical cluster (Ward)")])
def test_the_groups_of_a_cluster_analysis_are_not_the_samples_clusters(name, label):
    n = 200
    r = np.random.default_rng(1)
    df = pd.DataFrame({name: r.integers(1, 9, n).astype(float), "wt": r.uniform(0.5, 2, n)})
    assert "design_not_set" not in run(df, {name: {"label": label}}, weight="wt")


def test_answers_with_labels_that_the_file_calls_numbers(client):
    rng = np.random.default_rng(6)
    n = 200
    known = {"smoke": {"measure": "scale", "values": {"1": "Yes", "2": "No"}}, "health": {"measure": "scale", "values": {str(k): w for k, w in enumerate(["Poor", "Fair", "Good", "Very good"], 1)}},
             "score": {"measure": "scale", "values": {"0": "None at all", "10": "All of it"}}, "sex": {"measure": "nominal", "values": {"1": "Man", "2": "Woman"}}}
    df = pd.DataFrame({"smoke": rng.integers(1, 3, n), "health": rng.integers(1, 5, n), "score": rng.integers(0, 11, n), "sex": rng.integers(1, 3, n)}).astype(float)
    got = run(df, known)["labelled_measures"]
    assert names(got) == ["smoke", "health"] and got["vars"][1]["note"] == "Poor, Fair, Good and so on"
    assert got["fix"] == {"label": "Make them groups of answers", "op": "measures", "args": {"measures": {"smoke": "nominal", "health": "ordinal"}}}
    f = upload(client, df, "answers.csv")
    change = f"/files/{f['id']}/transform"
    done = client.post(change, json={"op": "measures", "measures": {"smoke": "nominal", "health": "ordinal"}}, headers=ME).json()
    kinds = {v["name"]: v["measure"] for v in done["file"]["variables"]}
    assert done["say"] == "smoke, health are now groups of answers." and kinds["smoke"] == "nominal" and kinds["health"] == "ordinal"
    for wrong in ({}, {"smoke": "wide"}, {"nobody": "scale"}):
        assert client.post(change, json={"op": "measures", "measures": wrong}, headers=ME).status_code in (400, 404)


def test_dates_that_cannot_be_right():
    df = pd.DataFrame({"when": pd.to_datetime(["2024-05-01", "2025-01-09", "1899-12-30", "2125-03-01", "2023-08-08"])})
    odd = run(df)["odd_dates"]
    assert odd["vars"][0]["note"] == "1 date before 1900 and 1 date more than a year ahead"


def test_numbers_read_out_of_text_as_a_person_would_read_them():
    got = quality.to_numbers(pd.Series(["1,250", "12,5", "£40", "35%", " 7 ", "1,234,567.5", "-3", "about 4", "", None, "1e3"]))
    assert got.tolist()[:7] == [1250.0, 12.5, 40.0, 35.0, 7.0, 1234567.5, -3.0] and got[10] == 1000.0
    assert got.isna().tolist() == [False] * 7 + [True, True, True, False]


def test_one_word_among_many_numbers_however_often():
    rng = np.random.default_rng(3)
    marks = [str(x) for x in rng.integers(20, 99, 40)]
    some = lambda words, every: [words[i // every % len(words)] if i % every == 0 else m for i, m in enumerate(marks)]
    df = pd.DataFrame({"maths": some(["abs"], 2), "lead": some(["<5"], 4), "visits": some(["once", "a few", "many"], 3), "boat": [*map(str, range(1, 39)), "C", "D"],
                       "code": some(["x"], 2)[:40]})
    df["code"] = ["x" if i % 2 else str(i % 3) for i in range(40)]
    got = run(df)["numbers_as_text"]
    assert names(got) == ["maths", "boat"] and got["vars"][0]["note"] == "every value but “abs” (20 cases)"


def test_each_remedy_puts_its_finding_right_and_can_be_undone(client):
    f = upload(client, faulty().rename(columns={"w": "wt"}), "messy.csv")
    url, change = f"/files/{f['id']}/check", f"/files/{f['id']}/transform"
    first = client.get(url, headers=ME).json()["check"]
    found = {x["id"]: x for x in first["findings"]}
    assert {"no_answer_codes", "no_answer_text", "numbers_as_text", "untidy_text", "duplicate_cases", "empty_cases", "empty_variables", "weight_not_set"} <= set(found)
    left = set(found)
    for kind in ("weight_not_set", "no_answer_codes", "no_answer_text", "numbers_as_text", "untidy_text", "empty_variables", "empty_cases", "duplicate_cases"):
        fix = found[kind]["fix"]
        done = client.post(change, json={"op": fix["op"], **fix["args"]}, headers=ME)
        assert done.status_code == 200, (kind, done.text)
        assert done.json()["say"] and done.json()["file"]["can_undo"] is True
        now = {x["id"] for x in client.get(url, headers=ME).json()["check"]["findings"]}
        assert kind not in now, f"{kind} is still reported after its remedy"
        assert now - left == ({"weight_unusable"} if kind == "weight_not_set" else set()), (kind, now - left)
        left = now
    after = client.get(f"/files/{f['id']}", headers=ME).json()["file"]
    by_name = {v["name"]: v for v in after["variables"]}
    assert after["rows"] == 400 and after["weight"] == "wt" and "notes" not in by_name
    assert by_name["trust"]["missing"] == [99.0] and by_name["region"]["missing"] == ["-"] and by_name["spend"]["type"] == "number"
    freq = client.post(f"/files/{f['id']}/run", json={"procedure": "frequencies", "spec": {"slots": {"vars": ["region"]}}, "keep": False}, headers=ME).json()["result"]
    table = [b for b in freq["blocks"] if b["type"] == "table"][0]
    assert {"North", "South", "East", "West"} <= {r.get("value") or r.get("row") or r.get("label") for r in table["rows"]}
    assert not {"north", "NORTH", " south"} & {str(v) for r in table["rows"] for v in r.values()}
    # the last remedy is taken back like any other change
    back = client.post(f"/files/{f['id']}/undo", headers=ME).json()["file"]
    assert back["rows"] == 402
    assert "duplicate_cases" in {x["id"] for x in client.get(url, headers=ME).json()["check"]["findings"]}
    # a remedy with nothing to do says so, and changes nothing
    client.post(change, json={"op": "clean_cases", "what": "duplicates"}, headers=ME)
    nothing = client.post(change, json={"op": "clean_cases", "what": "duplicates"}, headers=ME)
    assert nothing.status_code == 400 and "nothing to delete" in nothing.json()["error"]
    assert client.post(change, json={"op": "clean_cases", "what": "everything"}, headers=ME).status_code == 404


def test_the_answer_is_kept_until_the_file_changes(client, monkeypatch):
    f = upload(client, faulty(), "messy.csv")
    url = f"/files/{f['id']}/check"
    worked, real = [], quality.check
    monkeypatch.setattr(quality, "check", lambda meta, df: (worked.append(1), real(meta, df))[1])
    one = client.get(url, headers=ME).json()["check"]
    two = client.get(url, headers=ME).json()["check"]
    assert one == two and len(worked) == 1, "opening a file twice works its check out once"
    client.post(f"/files/{f['id']}/transform", json={"op": "variable", "name": "trust", "missing": [99]}, headers=ME)
    three = client.get(url, headers=ME).json()["check"]
    assert len(worked) == 2 and three["signature"] != one["signature"] and "no_answer_codes" not in {x["id"] for x in three["findings"]}
    client.post(f"/files/{f['id']}/transform", json={"op": "variable", "name": "trust", "decimals": 1}, headers=ME)
    client.get(url, headers=ME)
    assert len(worked) == 2, "how many decimals are shown changes nothing the check reads"
    client.post(f"/files/{f['id']}/transform", json={"op": "variable", "name": "trust", "label": "Trust in neighbours"}, headers=ME)
    client.get(url, headers=ME)
    assert len(worked) == 3, "a label says what the figures are"
    monkeypatch.setattr(quality, "RULES", quality.RULES + 1)
    client.get(url, headers=ME)
    assert len(worked) == 4, "an answer kept under older rules is worked out again"


def test_nothing_the_check_reads_reaches_a_log(client, capsys):
    df = faulty()
    df["region"] = df["region"].replace({"North": "Ashby de la Zouch"})
    df.loc[2, "spend"] = "ask Jane Smith"
    f = upload(client, df.rename(columns={"trust": "trust_in_jane"}), "messy.csv")
    capsys.readouterr()
    found = client.get(f"/files/{f['id']}/check", headers=ME).json()["check"]["findings"]
    assert any("trust_in_jane" in [v["name"] for v in x["vars"]] for x in found), "the page is told which variables"
    for x in found:
        if x.get("fix"):
            assert client.post(f"/files/{f['id']}/transform", json={"op": x["fix"]["op"], **x["fix"]["args"]}, headers=ME).status_code == 200, x["id"]
    logged = capsys.readouterr()
    for word in ("jane", "Jane", "Ashby", "respondent_id", "spend", "region"):
        assert word not in logged.out + logged.err, word


@pytest.mark.parametrize("op", ["missing_codes", "as_numbers", "tidy_text"])
def test_a_remedy_with_nothing_chosen_says_so(client, op):
    f = upload(client, faulty(), "messy.csv")
    r = client.post(f"/files/{f['id']}/transform", json={"op": op}, headers=ME)
    assert r.status_code == 400 and r.json()["error"]


def test_a_measure_with_many_values_is_checked_for_codes_the_same_quick_way():
    """Past MANY_VALUES different values, no-answer codes are found by
    counting only the values that could be codes. The answer is the same
    as counting every value."""
    q = quality

    rng = np.random.default_rng(3)
    looked = found = 0
    for trial in range(120):
        n = int(rng.integers(1500, 4000))
        x = [rng.normal(50, 20, n).round(1), rng.integers(0, 5000, n).astype(float), rng.normal(0, 3, n).round(2), rng.integers(-20, 3000, n).astype(float)][trial % 4]
        codes = list(q.NO_ANSWER_HIGH + q.NO_ANSWER_LOW)
        for c in rng.choice(codes, size=int(rng.integers(0, 4)), replace=False):
            x[rng.choice(n, int(rng.integers(1, 30)), replace=False)] = c
        labels = {q.code_key(float(c)): str(rng.choice(["Don't know", "Refused", "Other", ""])) for c in rng.choice(codes, size=3, replace=False)} if trial % 2 else {}
        s = pd.Series(x)
        distinct = int(s.nunique())
        if distinct <= q.MANY_VALUES:
            continue
        looked += 1
        quick = q._no_answer_codes({"values": labels}, s, distinct)
        assert quick == q._no_answer_codes({"values": labels}, s), trial
        found += bool(quick)
    assert looked >= 60 and found >= 20, (looked, found)


def test_a_measure_with_many_values_takes_its_count_from_the_file_when_it_still_holds():
    """The data check does not count every value of a measure with very
    many: the count saved with the file, less one for each missing code,
    is surely past MANY_VALUES. A count that may no longer hold (a range of
    missing codes, or fewer values than it was made from) is not used, and
    the whole check comes out as counting would make it."""
    q = quality
    rng = np.random.default_rng(5)
    x = rng.normal(50, 20, 5000).round(2)
    x[:40] = 99.0
    var = build_variables(tidy_frame(pd.DataFrame({"x": x})))[0]
    s = pd.Series(x)
    assert var["stats"]["distinct"] > q.MANY_VALUES
    assert q._distinct(var, s) == int(s.nunique())
    coded = {**var, "missing": [99]}
    kept = s[s != 99]
    assert q.MANY_VALUES < q._distinct(coded, kept) <= int(kept.nunique())
    assert q._distinct({**var, "missing_range": [90, 100]}, kept) == int(kept.nunique())
    assert q._distinct(var, s.iloc[:4000]) == int(s.iloc[:4000].nunique()), "the count was made from more values than there are now"
    assert q._distinct({**var, "stats": {}}, s) == int(s.nunique())
    assert list(q._among(s, [99, 1e9])) == list(s.isin([99, 1e9]))


SAID = ["The trains are never on time", "More parking near the station", "Fares are far too high now", "A bus after ten at night", "Safer places to lock a bike", "Staff who know what is going on",
        "Boards that tell the truth", "Somewhere dry to wait", "Fewer changes on the way", "Nothing, it was fine", "Let the 42 stop at the hospital", "Clean toilets, please"]


def test_answers_in_peoples_own_words_are_pointed_to_the_sorting(client):
    df = pd.DataFrame({
        "better": (SAID + ["No"] * 6 + ["Late"] * 2) * 2 + [f"Thought number {w} on buses and trains" for w in "abcdefghijklmnopqrst"],
        "name": [f"{chr(97 + i % 26)}{'xyz'[i // 26]}" for i in range(60)],                      # different for everyone, and one word
        "address": [f"{i} High Street, Town" for i in range(60)],
        "job": (["Works in an office", "Works from home now", "Does not work at present", "Studies full time"] * 15),
        "comment_id": [f"case {w} of the day" for w in range(60)],
    })
    f = upload(client, df)
    found = {x["id"]: x for x in client.get(f"/files/{f['id']}/check", headers=ME).json()["check"]["findings"]}
    assert [v["name"] for v in found["own_words"]["vars"]] == ["better"]
    assert found["own_words"]["level"] == "note", "nothing is wrong with them"
    assert found["own_words"]["fix"]["args"] == {"var": "better"}
    look = client.post(f"/files/{f['id']}/answers", headers=ME, json={"var": "better"}).json()
    a = look["answers"][0]
    r = client.post(f"/files/{f['id']}/transform", headers=ME, json={"op": "sort_answers", "var": "better", "into": "themes", "many": False, "categories": [{"code": 1, "label": "Anything"}], "sorted": {a["key"]: [1]}})
    assert r.status_code == 200, r.text
    assert "own_words" not in {x["id"] for x in client.get(f"/files/{f['id']}/check", headers=ME).json()["check"]["findings"]}, "sorted already"


def test_one_answer_typed_several_ways():
    from tally_engine.datasets import best_spelling

    assert best_spelling({"J. Smith": 5, "J Smith": 3, "St Mary's": 4, "St. Mary's": 1, "A. Khan": 2, "1. North": 1, "1 North": 2}) == {
        "J. Smith": "J. Smith", "J Smith": "J. Smith", "St Mary's": "St Mary's", "St. Mary's": "St Mary's", "A. Khan": "A. Khan", "1. North": "1. North", "1 North": "1 North"}

    assert best_spelling({"M": 9, "F": 8, "Female": 2, "male": 1, "Other": 1}) == {"M": "male", "F": "Female", "Female": "Female", "male": "male", "Other": "Other"}
    assert best_spelling({"Part-time": 3, "part time": 2, "Yes.": 1, "yes": 4, "Health & Safety": 1, "Health and safety": 2, "Don’t know": 1, "Don't know": 2}) == {
        "Part-time": "Part-time", "part time": "Part-time", "Yes.": "yes", "yes": "yes", "Health & Safety": "Health and safety", "Health and safety": "Health and safety", "Don’t know": "Don't know", "Don't know": "Don't know"}
    # Grades, bands and letters that stand for something else are each their own.
    for apart in (["B", "B-", "B+"], ["18-24", "18 24"], ["M", "S", "D", "Male"], ["Y", "Yo"], ["M", "F"], ["C", "C#", "C++"], ["St. Ives", "St Ives Bay"]):
        assert best_spelling(dict.fromkeys(apart, 2)) == {a: a for a in apart}


def test_one_name_in_short_and_in_full():
    from tally_engine.datasets import best_spelling

    assert best_spelling({"Acme Ltd": 2, "ACME Limited": 1, "Acme": 5, "HR": 9, "H.R.": 1, "Human Resources": 2, "The Red Lion": 1, "Red Lion": 3}) == {
        "Acme Ltd": "Acme Ltd", "ACME Limited": "Acme Ltd", "Acme": "Acme Ltd", "HR": "Human Resources", "H.R.": "Human Resources", "Human Resources": "Human Resources", "The Red Lion": "Red Lion", "Red Lion": "Red Lion"}
    for apart in (["Acme", "Acme Ltd", "Acme plc"], ["NO", "Not Obese", "Obese"], ["CC", "Conservative Club", "Cricket Club"], ["Lion", "Red Lion"]):
        assert best_spelling(dict.fromkeys(apart, 2)) == {a: a for a in apart}


def test_a_letter_beside_its_word_is_put_right(study):
    s = study(pd.DataFrame({"sex": ["M", "F", "Female", "M", "f", "Male"] * 4, "n": range(24)}))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    assert "2 answers" in found["untidy_text"]["vars"][0]["note"]
    meta = transforms.apply(s.files, s.meta["id"], "tidy_text", {"vars": ["sex"]})["meta"]
    assert s.files.read_frame(meta)["sex"].value_counts().to_dict() == {"Male": 12, "Female": 12}


def test_a_question_about_the_nhs_is_no_identifier(study):
    s = study(pd.DataFrame({"nhs_satisfaction": [1, 2, 3, 4, 5] * 3 + [1], "nhs_region": ["N", "S", "E", "W", "M"] * 3 + ["N"]}))
    assert not any(quality._is_id(v) for v in s.meta["variables"]) and quality._is_id({"name": "NHS_no"}) and quality._is_id({"name": "nhs_number"})


def test_a_column_ticked_or_left_blank_can_be_counted(study):
    """A list where Y means yes and nothing means no had no share of anything: every answer was the same."""
    s = study(pd.DataFrame({"Reorder": ["Y", None, None] * 8, "Paid": [None, "✓"] * 12, "member": [1, None, None, 1] * 6, "Reference": ["Q"] * 24, "only two": ["Y"] * 2 + [None] * 22, "score": range(24)}))
    found = [f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "ticked_or_blank"]
    assert [[v["name"] for v in f["vars"]] for f in found] == [["Reorder", "Paid"], ["member"]]
    meta = s.meta
    for f in found:
        meta = transforms.apply(s.files, meta["id"], f["fix"]["op"], f["fix"]["args"])["meta"]
    after = s.files.read_frame(meta)
    assert after["Reorder"].value_counts().to_dict() == {"No": 16, "Yes": 8} and after["Paid"].tolist()[:2] == ["No", "Yes"] and after["member"].tolist()[:4] == [1, 0, 0, 1]
    left = {f["id"]: f for f in quality.check(meta, after)["findings"]}
    assert "ticked_or_blank" not in left and [v["name"] for v in left["constant"]["vars"]] == ["Reference", "only_two"]


def test_none_is_an_answer_where_people_say_what_they_need(study):
    s = study(pd.DataFrame({"Dietary requirements": ["None", "Vegan", "None", "Halal"] * 6, "town": ["None", "Hull", "York", "Leeds"] * 6}))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    assert [v["name"] for v in found["no_answer_text"]["vars"]] == ["town"]


def test_nil_beside_numbers_is_nought(study):
    s = study(pd.DataFrame({"sick_days": ["nil", "1", "2", "5", "10", "nil"] * 4, "town": ["nil", "Hull", "York"] * 8}))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    assert [v["name"] for v in found["no_answer_text"]["vars"]] == ["town"] and [v["note"] for v in found["numbers_as_text"]["vars"]] == ["with “nil” read as 0"]
    meta = transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": ["sick_days"]})["meta"]
    assert s.files.read_frame(meta)["sick_days"].tolist()[:6] == [0, 1, 2, 5, 10, 0]


def test_nil_somebody_marked_as_no_answer_stays_one(study):
    s = study(pd.DataFrame({"sick_days": ["nil", "1", "0", "5", "10", "2"] * 4}), known={"sick_days": {"missing": ["nil"]}})
    meta = transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": ["sick_days"]})["meta"]
    after = s.files.read_frame(meta)["sick_days"]
    assert after.isna().sum() == 4 and (after == 0).sum() == 4 and meta["variables"][0]["missing"] == [], "a real 0 is no missing code"


def test_nil_among_words_is_not_made_nought(study):
    s = study(pd.DataFrame({"reading": ["nil", "1.5", "2.5", "high", "low", "3.5"] * 4}))
    meta = transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": ["reading"]})["meta"]
    assert s.files.read_frame(meta)["reading"].isna().sum() == 12


@pytest.mark.parametrize("answers, missing", [([1, None, 9, 1, None, 1], [9]), (["Yes", None, "Refused", "Yes", None, "Yes"], ["Refused"])])
def test_gaps_are_not_counted_as_no_where_some_refused(study, answers, missing):
    frame = pd.DataFrame({"q": answers * 5, "id": range(30)})
    s = study(frame, known={"q": {"missing": missing}})
    assert "ticked_or_blank" not in {f["id"] for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}, "the recode would make No of the refusals too"


def test_none_is_the_lowest_step_of_a_scale(study):
    s = study(pd.DataFrame({"reaction": ["None", "Mild", "Moderate", "Severe"] * 6, "Days lost": ["0", "1", "3", "TBC"] * 6, "town": ["None", "Hull", "York", "Leeds"] * 6}))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    assert [v["name"] for v in found["no_answer_text"]["vars"]] == ["town"]
    assert [v["name"] for v in found["ratings_as_words"]["vars"]] == ["reaction"]
    assert [(v["name"], v["note"]) for v in found["numbers_as_text"]["vars"]] == [("Days_lost", "every value but “TBC” (6 cases)")]


def test_a_code_that_begins_with_figures_is_no_number_and_what_reads_as_one_still_does():
    for text in ("7382-38", "12A", "3/4", "10:30", "5 -", "12 days"):
        assert quality._as_number(text) is None, text
    for text, value in (("1e5", 1e5), ("-3", -3), ("(12)", -12), ("£1,250", 1250), ("12,5", 12.5), (" 35 %", 35), ("- 4", -4), ("1 250", 1250)):
        assert quality._as_number(text) == value, text


def test_names_of_people_and_places_are_not_answers_in_their_own_words():
    def written(answers, about=""):
        return quality.own_words(answers, [1] * len(answers), about)

    schools = [f"{a} {b} Elementary School" for a in ("Somis", "Plumas", "Upper Lake") for b in ("Union", "Valley", "Hill")]
    assert not written(schools) and not written([f"{x} of the Republic" for x in schools])
    assert not written([f"{x} and others et al." for x in ("Kraus", "Mold", "Levy", "Wagner", "Baker", "Hill", "Stone", "Webb")], "authors")
    said = [f"The {x} was never on time" for x in ("bus", "train", "tram", "nurse", "doctor", "post", "meal", "bill")]
    assert written(said) and written(said, "What would you change") and written([x.upper() for x in said]) and not written(said, "Title")
    assert written([f"Leiter der {x} im Werk" for x in "ABCDEFGH"], "Job title"), "people word their own"
    assert written([f"我 想 {x} 更多" for x in "一二三四五六七八"]), "a script with no capitals"


def test_a_long_tail_is_not_a_slip_and_a_slip_in_one_is_found():
    waits = np.round(np.random.default_rng(5).lognormal(3, 1, 400), 1)
    assert not len(quality.standing_apart(waits)) and not len(quality.standing_apart(-waits))
    ages = np.append(np.random.default_rng(6).integers(18, 90, 300), [250, 260]).astype(float)
    assert list(quality.standing_apart(ages)) == [250, 260]
    heights = np.append(np.random.default_rng(7).normal(170, 9, 300), 17.2)
    assert list(-quality.standing_apart(-heights)) == [17.2] and not len(quality.standing_apart(heights))
    assert not len(quality.standing_apart(np.array([4.0] * 30 + [90])))




def test_what_somebody_weighs_is_not_the_weight_of_a_survey():
    rng = np.random.default_rng(8)
    def flagged(name, w, **more):
        return "weight_not_set" in run(pd.DataFrame({"q": rng.integers(1, 4, 200).astype(float), name: w, **more}))

    people, cars, babies = rng.normal(72, 12, 200).round(1), rng.normal(2900, 400, 200).round(), rng.normal(3.2, .5, 200).round(2)
    for name, w in (("weight", people), ("Wt", people), ("wgt", babies), ("curbWeight", cars), ("Weight", cars), ("litter_weight", people), ("weight_europe", people)):
        assert not flagged(name, w), name
    assert flagged("weight", rng.lognormal(0, .4, 200)) and flagged("weight", rng.lognormal(8, 1, 200)) and flagged("weight", rng.lognormal(8, 1, 200).round())
    assert flagged("dweight", people) and flagged("wt_final", people) and flagged("weight_uk", people)
    assert flagged("weight", people, stratum=np.repeat(np.arange(1.0, 6), 40), psu=np.repeat(np.arange(1.0, 21), 10)), "a file with a sample's strata and clusters in it"
    slip = np.r_[people[:-1], [720.0]]
    assert names(run(pd.DataFrame({"weight": slip}))["far_out"]) == ["weight"], "and a slip in it is found"


def test_none_is_an_answer_where_a_person_can_have_none():
    blank = lambda **c: names(run(pd.DataFrame({k: v * 10 for k, v in c.items()})).get("no_answer_text", {"vars": []}))
    assert blank(airbags=["None", "Driver", "Both"], smoking=["none", "10 a day", "20 a day"], result=["+", "-", "+"]) == []
    assert blank(town=["None", "Hull", "York"], gender=["Woman", "None", "Man"], score=["None", "4", "5"], rating=["-", "Good", "Poor"]) == ["town", "gender", "rating"], "the score is offered as numbers, and its None goes with that"
    assert blank(comments=["none", *(f"I would like more of the {x}, please" for x in "abcdefghijklmn")]) == ["comments"]


def test_the_low_end_of_a_scale_is_not_marked_as_no_answer():
    said = lambda *v: run(pd.DataFrame({"q": np.array(v * 12, float)})).get("no_answer_codes")
    assert not said(-2, -1, 0, 1, 2) and not said(-3, -2, -1, 0, 1, 2, 3)
    assert said(-2, -1, 0, 1, 2, 3)["fix"] and said(-1, 1, 2, 3)["fix"]
    assert not run(pd.DataFrame({"skin": np.r_[np.arange(7.0, 61), np.arange(7.0, 61), [90, 99]]})).get("no_answer_codes"), "one 99 at the end of a measure"
    worse = said(-1, 0, 1)
    assert "one end of a scale" in worse["vars"][0]["note"] and not worse.get("fix"), "said, and not done for them in one press"
    assert run(pd.DataFrame({"q": np.array([0, 1] * 60 + [-1], float)}))["no_answer_codes"]["fix"]


def test_heights_in_metres_and_centimetres(files):
    s = Study(files, pd.DataFrame({"Height": [172.0, 1.68, 181, 165, 1.9, 177] * 5, "Length": [172.0, 1.68, 181, 165, 1.9, 177] * 5}))
    (said,) = [f for f in quality.check(s.meta, files.read_frame(s.meta))["findings"] if f["id"] == "two_units"]
    assert said["fix"]["label"] == "Put them all in centimetres" and [v["name"] for v in said["vars"]] == ["Height"]
    meta = transforms.apply(files, s.meta["id"], said["fix"]["op"], said["fix"]["args"])["meta"]
    assert files.read_frame(meta)["Height"].tolist()[:5] == [172, 168, 181, 165, 190]


def test_a_change_of_minus_one_and_a_score_of_88_are_answers():
    from tally_engine.quality import _no_answer_codes

    codes = lambda name, values: _no_answer_codes({"name": name, "type": "number"}, pd.Series(values, dtype="float64"))
    assert codes("Change", [3, 5, -1, 4, 0]) == codes("Score_100", [78, 71, 88]) == []
    assert codes("Children", [3, 5, -1, 4, 0]) == [-1] and codes("Rating", [1, 4, 5, 2, 99]) == [99] and codes("Age", [21, 35, 60, 44, 99]) == [99]
    assert codes("Amount", [9, 19, 49, 99, 99, 0]) == [], "prices"


def test_words_that_say_why_there_is_no_figure_do_not_make_numbers_words():
    from tally_engine.quality import numbers_as_text

    def found(values, name="Ct"):
        s = pd.Series(values)
        return numbers_as_text({"variables": []}, {"name": name, "type": "text", "measure": "nominal", "values": {}}, s)

    assert found(["18.2", "28.1", "Undetermined", "24.9"])["vars"][0]["note"] == "every value but “Undetermined” (1 case)"
    assert found(["1.2", "#DIV/0!", "0.9", "#DIV/0!", "1.1"])["id"] == "numbers_as_text"
    assert found(["45", "absent", "61", "58", "absent"])["id"] == "numbers_as_text"
    assert found(["1", "2", "3", "Other", "Tuesday"]) is None
    assert found(["0.4", "ND", "0.6", "ND", "0.9"]) is None, "not detected is little, and not missing"


def test_a_number_that_names_a_patient_is_told_by_its_heading():
    said = [n for n in ("ptnum", "patid", "SUBJNO", "emp_id", "invoice_no", "resp_num", "row_id") if not quality.ID_NAME.search(n)]
    assert said == [] and not any(quality.ID_NAME.search(n) for n in ("pid", "ptsd", "staff_number", "respond", "recency", "number_of_rows"))


def test_the_totals_of_a_few_teams_are_numbers():
    from tally_engine.datasets import guess_measure

    totals = pd.Series([31, 36, 43, 27, 31, 36, 29, 40, 31, 27, 43, 36, 29, 31.0])
    assert guess_measure(totals, "number", 0, said="Total") == "scale" and guess_measure(totals, "number", 0, said="Group code") == "ordinal"


def test_when_a_lease_ends_may_be_years_ahead():
    day = lambda y: pd.Timestamp(y, 3, 1)
    df = pd.DataFrame({"Lease_end": [day(2031), day(2140), day(2026), day(2024)], "Visited": [day(2131), day(2025), day(2026), day(2024)]})
    assert [(i["name"], i["note"]) for i in run(df)["odd_dates"]["vars"]] == [("Visited", "1 date more than a year ahead")]


def test_a_hygiene_rating_with_some_not_rated_yet():
    df = pd.DataFrame({"Rating": ["5", "5", "4", "3", "1", "Exempt", "AwaitingInspection", "5"] * 6})
    assert run(df)["numbers_as_text"]["vars"][0]["name"] == "Rating"


def test_words_that_will_be_missing_are_named_before_the_button_is_pressed(study):
    s = study(pd.DataFrame({"Au ppm": [["<0.01", "NSS"][i % 2] if i % 4 > 1 else f"{0.4 + i / 10:.1f}" for i in range(40)], "HbA1c": ["51 mmol/mol", "58 mmol/mol", "missed", *[f"{n} mmol/mol" for n in range(60, 65)]] * 5,
                            "Alcohol units a week": (["14+", "<1", "none", "0", *map(str, range(1, 14))] * 3)[:40]}))
    said = {v["name"]: v["note"] for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if (f.get("fix") or {}).get("op") == "as_numbers" for v in f["vars"]}
    assert said["Au_ppm"].endswith("with “NSS” missing") and said["HbA1c"].endswith("with “missed” missing") and "missing" not in said["Alcohol_units_a_week"]
    meta = transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": list(said)})["meta"]
    assert s.files.read_frame(meta)["Alcohol_units_a_week"].tolist()[:4] == [14, 0.5, 0, 0], "none beside 0 is none"


def test_none_beside_some_is_an_answer_and_is_read_as_nought(study):
    s = study(pd.DataFrame({"Experience asked for": ["none"] * 20 + ["some"] * 8 + [str(i) for i in range(1, 13)] * 2, "state_fips": [1, 4, 6, 8] * 13}))
    found = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    assert "no_answer_text" not in found
    assert found["numbers_as_text"]["vars"][0]["note"] == "every value but “some” (8 cases), with “none” read as 0"
    meta = transforms.apply(s.files, s.meta["id"], "as_numbers", {"vars": ["Experience_asked_for"]})["meta"]
    assert s.files.read_frame(meta)["Experience_asked_for"].eq(0).sum() == 20, "what is said is what is done"
    assert next(v for v in s.meta["variables"] if v["name"] == "state_fips")["measure"] == "nominal"


def test_one_value_that_keeps_coming_back_far_from_the_rest(files):
    rng = np.random.default_rng(127)
    temp = rng.normal(21, 1.5, 200).round(1)
    temp[::25] = -127.0
    pressure = rng.normal(72, 8, 200).round()
    pressure[3::20] = 0
    slip = rng.normal(50, 4, 200).round(1)
    slip[7] = 5000.0
    capped = np.minimum(rng.lognormal(10, 0.6, 200).round(), 60_000)
    s = Study(files, pd.DataFrame({"temp": temp, "pressure": pressure, "slip": slip, "capped": capped}))
    got = {f["id"]: f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"]}
    said = got["one_far_value"]
    assert said["level"] == "look" and {v["name"] for v in said["vars"]} == {"temp", "pressure"} and "-127 (8 cases)" in {v["name"]: v["note"] for v in said["vars"]}["temp"]
    assert {i["name"]: i["codes"] for i in said["fix"]["args"]["items"]} == {"temp": [-127.0], "pressure": [0.0]}
    assert [v["name"] for v in got["far_out"]["vars"]] == ["slip"], "one that comes once is a slip, and is told as before"
    transforms.apply(files, s.meta["id"], said["fix"]["op"], said["fix"]["args"])
    left = {f["id"] for f in quality.check(files.read_meta(s.meta["id"]), files.read_frame(files.read_meta(s.meta["id"])))["findings"]}
    assert "one_far_value" not in left


def test_an_amount_in_a_table_of_amounts_is_no_code(files):
    s = Study(files, pd.DataFrame({"Category": ["Rent", "Staff", "Travel", "Printing", "Software"], "May": [375.0, 490.0, 571.0, 777.0, 447.0], "Age": [31.0, 45.0, 28.0, 52.0, 999.0]}))
    said = next(f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "no_answer_codes")
    assert [v["name"] for v in said["vars"]] == ["Age"]


def test_two_dates_say_how_long_it_took(files):
    opened = pd.date_range("2025-03-01", periods=12, freq="3D")
    df = pd.DataFrame({"Age": range(30, 42), "Opened": opened, "Closed": [d + pd.Timedelta(days=int(n)) if n else pd.NaT for d, n in zip(opened, [4, 9, 0, 12, 7, 3, 20, 5, 0, 8, 6, 11])], "Due": opened + pd.Timedelta(days=10)})
    meta = files.adopt("t", df.copy(), {})
    found = lambda: [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "how_long_it_took"]
    finding, = found()
    assert "2 cases with no Closed yet are left out" in finding["detail"] and finding["fix"]["args"]["unit"] == "days"
    transforms.apply(files, meta["id"], finding["fix"]["op"], finding["fix"]["args"])
    meta = files.read_meta(meta["id"])
    assert files.read_frame(meta)["days_to_Closed"].dropna().tolist() == [4, 9, 12, 7, 3, 20, 5, 8, 6, 11] and not found()
    for other in (df.rename(columns={"Closed": "Reviewed"}), df.assign(Closed=df.Opened - pd.Timedelta(days=3)), df.assign(Duration=5.0)):          # nothing says it ended, it ended first, and it is there already
        meta = files.adopt("t", other, {})
        assert not found()


def test_difficulty_runs_from_easy_to_hard(files):
    said = ["Easy", "Medium", "Hard", "Easy", "Hard", "Medium"]
    meta = files.adopt("t", pd.DataFrame({"Difficulty": said, "How_was_it": said}), {})
    finding, = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "ratings_as_words"]
    assert [v["note"] for v in finding["vars"]] == ["Easy to Hard", "Hard to Easy"]
    transforms.apply(files, meta["id"], finding["fix"]["op"], finding["fix"]["args"])
    df = files.read_frame(files.read_meta(meta["id"]))
    assert df["Difficulty"].tolist() == [1, 2, 3, 1, 3, 2] and df["How_was_it"].tolist() == [3, 2, 1, 3, 1, 2]
