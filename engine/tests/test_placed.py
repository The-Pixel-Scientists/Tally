# SPDX-License-Identifier: Apache-2.0
"""Things that people put in order, with the whole order in one cell."""

import random

import pandas as pd

from tally_engine import chooser, placed, quality, transforms
from tally_engine.procedures import run

THINGS = ["Longer hours", "More classes", "Better parking", "Lower prices"]


def forms(n=60, seed=3):
    """As Microsoft Forms has it: Better parking first more often than not."""
    rng = random.Random(seed)
    pull = dict(zip(THINGS, (1.0, 0.0, 2.0, 0.6)))
    return [";".join(sorted(THINGS, key=lambda t: -pull[t] - rng.gauss(0, 1))) + ";" for _ in range(n)]


def opened(files, **columns):
    meta = files.adopt("a form", pd.DataFrame(columns), None, {"kind": "upload"}, dates=True)
    return meta


def test_each_thing_is_given_its_place(files):
    cells = [*forms(), None]
    meta = opened(files, Q=cells, Age=[30, 40, 50] * 20 + [60])
    found = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["level"] == "fix"]
    assert [f["id"] for f in found] == ["order_in_a_cell"]
    done = transforms.apply(files, meta["id"], found[0]["fix"]["op"], found[0]["fix"]["args"])
    df = files.read_frame(done["meta"])
    places = {v["label"].split(": ")[1]: df[v["name"]] for v in done["meta"]["variables"] if ": " in (v.get("label") or "")}
    assert set(places) == set(THINGS)
    for thing, got in places.items():
        assert got[:60].tolist() == [c.split(";").index(thing) + 1 for c in cells[:60]] and pd.isna(got[60])
    assert next(iter(places)) == "Better parking"            # the nearest to the top goes first
    assert "1 case with no order" in done["say"]
    # Told once: not again of the question it was made from.
    assert not [f for f in quality.check(done["meta"], df)["findings"] if f["level"] == "fix"]


def test_the_guide_goes_on_with_the_places(files):
    meta = opened(files, Q=forms())
    [said] = [c for c in chooser.cautions(files, meta, "describe", {"vars": ["Q"]}) if c["kind"] == "order_in_a_cell"]
    done = transforms.apply(files, meta["id"], said["fix"]["op"], {"vars": said["fix"]["vars"]})["meta"]
    best = chooser.suggest_tried(files, done, "describe", said["fills"])[0]
    assert best["procedure"] == "question_grid" and best["options"] == {"places": True}


def test_what_is_no_order_is_left(files):
    ticked = ["Bus;Train", "Bus", "Train;Car", "Bus;Train;Car", "Car"]                 # as many as they liked
    assert placed.in_an_order(ticked, [5, 9, 4, 3, 8]) is None
    assert placed.in_an_order(["Bus;Train;Car", "Car;Bus;Train"], [40, 1]) is None      # everybody ticked all of them
    assert placed.in_an_order(["1,2,3", "3,1,2", "2,1,3", "3,2,1"], [2, 2, 2, 2]) is None  # places, or the numbers of things
    assert placed.in_an_order(["Leeds, West Yorkshire, UK", "York, North Yorkshire, UK", "Hull, East Yorkshire, UK"], [4, 4, 4]) is None


def test_everything_picked_is_described_before_anybody_is_called_careless(files):
    agree = {str(i): w for i, w in enumerate(("Never", "Rarely", "Often", "Always"), 1)}
    rng = random.Random(1)
    df = pd.DataFrame({f"q{i}": [rng.randint(1, 4) for _ in range(80)] for i in range(7)} | {"Region": ["North", "South"] * 40, "Rank these: Tea": [1, 2] * 40})
    meta = files.adopt("a survey", df, {f"q{i}": {"values": agree, "measure": "ordinal"} for i in range(7)}, {"kind": "upload"}, dates=True)
    found = chooser.suggest_tried(files, meta, "describe", {"vars": [v["name"] for v in meta["variables"]]})
    assert found[0]["procedure"] in ("frequencies", "summary_table")
    [last] = [s for s in found if s["procedure"] == "careless"]
    assert last["slots"]["vars"] == [f"q{i}" for i in range(7)]


def test_event_feedback_from_microsoft_forms(files):
    """None and just me under How many came with you? are 0, one bare 30 among miles is told of, and a grid's question is said once."""
    who = ["0", "1", "2", "None", "just me", "1", "3", "0"] * 5
    far = ["5 miles", "12 miles", "9", "2 miles", "8 miles", "15 miles", "20 miles", "3 miles"] * 5
    meta = opened(files, **{"How many colleagues came with you?": who, "How far did you travel?": far})
    many, miles = (v["name"] for v in meta["variables"])
    found = {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}
    done = transforms.apply(files, meta["id"], "as_numbers", found["numbers_as_text"]["fix"]["args"])["meta"]
    assert files.read_frame(done)[many].tolist()[:5] == [0, 1, 2, 0, 0]
    done = transforms.apply(files, meta["id"], "as_numbers", found["amounts_as_text"]["fix"]["args"])["meta"]
    assert files.read_frame(done)[miles].tolist()[:4] == [5, 12, 9, 2]                  # of their size, so miles too

    from tally_engine.ratings import one_question

    assert one_question(["How useful was each session?.Keynote", "How useful was each session?.Workshop"]) == ("How useful was each session?", ["Keynote", "Workshop"])


def test_things_described_by_group_are_each_set_against_the_groups_alone(files):
    """Who went to both workshops has nothing to do with a table of each thing by group."""
    n = 90
    meta = opened(files, Again=["Yes", "No", "Maybe"] * 30, Went=[1, 0] * 45, Useful=[4.0 if i % 2 == 0 and i % 5 else None for i in range(n)],
                  Fun=[float(i % 4) if i % 7 == 1 else None for i in range(n)], Miles=[float(i % 11) for i in range(n)])
    every = [v["name"] for v in meta["variables"]]
    said = {c["kind"]: c["text"] for c in chooser.cautions(files, meta, "describe", {"vars": every[1:], "by": every[:1]})}
    assert "Went is always" not in said.get("constant", "") and "Useful is always" in said["constant"]
    assert "all of these" not in " ".join(said.values()) and "both Fun and Again" in said["few_cases"]


def test_a_minute_dead_is_a_time_too(files):
    meta = opened(files, PB=["59.74", "1:05.52", "58.36", "60.00", "1:10.36", "1:01.10", "NT", "57.36"] * 3)
    [found] = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "amounts_as_text"]
    assert "60.00" not in found["vars"][0]["note"] and "“NT” missing" in found["vars"][0]["note"]


def test_a_bare_number_that_may_be_in_something_else_is_named(files):
    meta = opened(files, Weight=["70 kg", "65 kg", "80 kg", "55 kg", "90 kg", "154", "72 kg", "61 kg", "66 kg", "75 kg"])
    [found] = [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "amounts_as_text"]
    assert "“154” missing" in found["vars"][0]["note"]


def test_a_question_in_the_middle_of_a_sentence_is_in_quotation_marks():
    meta = {"variables": [{"name": "a", "label": "How often?"}, {"name": "b", "label": "How often? - Gym"}, {"name": "c", "label": "Age"}]}
    say = lambda text: chooser.questions_quoted([{"text": text}], meta)[0]["text"]
    assert say("How often? - Gym and How often? are Age.") == "“How often? - Gym” and “How often?” are Age."
    assert say("“How often? - Gym” is as it was.") == "“How often? - Gym” is as it was."


def test_likely_to_recommend_is_told_as_a_net_promoter_score_though_nobody_said_0(files):
    meta = opened(files, **{"How likely are you to recommend us to a friend?": [9, 10, 7, 5, 8, 6, 10, 9, 4, 7] * 5, "Plan": ["Gold", "Silver"] * 25})
    ask, plan = (v["name"] for v in meta["variables"])
    for slots in ({"vars": [ask]}, {"vars": [ask], "by": [plan]}):
        assert chooser.suggest_tried(files, meta, "describe", slots)[0]["procedure"] == "net_score"


def test_what_typeform_and_kobo_write(files):
    """0 and 1 to a question answered yes or no are given their names, and where an interview was held is somebody's door."""
    n = 40
    meta = opened(files, **{"Do you want to hear more?": [0, 1] * 20, "Do you prefer tea or coffee?": [1, 0] * 20, "How many cats?": [0, 1] * 20, "is_member": [1, 1, 0, 0] * 10,
                            "_gps_latitude": [-1.2 + i / 1000 for i in range(n)], "_gps_altitude": [1700.0 + i for i in range(n)]})
    names = [v["name"] for v in meta["variables"]]
    found = {f["id"]: f for f in quality.check(meta, files.read_frame(meta))["findings"]}
    assert [x["name"] for x in found["yes_or_no_codes"]["vars"]] == [names[0], names[3]]
    assert [x["name"] for x in found["who_people_are"]["vars"]] == [names[4]]
    done = transforms.apply(files, meta["id"], found["yes_or_no_codes"]["fix"]["op"], found["yes_or_no_codes"]["fix"]["args"])["meta"]
    assert [v["values"] for v in done["variables"][:2]] == [{"0": "No", "1": "Yes"}, {}]
    assert "yes_or_no_codes" not in [f["id"] for f in quality.check(done, files.read_frame(done))["findings"]]


def test_kobo_headings_are_made_fit_to_read():
    from tally_engine.datasets import names_and_labels

    heads = ["start", "household/size", "household/water_source", "household/water_source/well", "group_ab1cd23/age", "_uuid", "_submission_time"]
    got = dict(names_and_labels(heads, set()))
    assert got["household_size"] == "Household size" and got["household_water_source"] == "Household water source"
    assert got["household_water_source_well"] == "Household water source [well]" and "Age" in got.values() and got["start"] == ""
    assert ("household_size", "household/size") in names_and_labels(heads[:5], set())           # only where the file is Kobo's


def test_other_and_no_answer_come_after_the_rest():
    from tally_engine.ratings import sort_words

    assert sort_words(["Yes", "No", "Don't know"]) == ["No", "Yes", "Don't know"]
    assert sort_words(["Prefer not to say", "Other", "Library", "None of these", "Estates", "Zoo"]) == ["Estates", "Library", "Zoo", "Other", "None of these", "Prefer not to say"]
    assert sort_words(["NA", "GB", "FR"]) == ["FR", "GB", "NA"] and sort_words(["Mother", "Father", "Otherwise"]) == ["Father", "Mother", "Otherwise"]


def test_something_that_happened_or_did_not_is_a_yes_or_a_no(files):
    meta = opened(files, variant=["A", "B"] * 30, converted=[0, 1, 0, 0, 0, 1] * 10, bedrooms=[0, 1] * 30, seconds=[float(i % 37) for i in range(60)])
    asked = lambda m, n: [c for c in chooser.cautions(files, m, "groups", {"outcome": [n], "groups": ["variant"]}) if c["kind"] == "one_and_nought"]
    (said,) = asked(meta, "converted")
    assert not asked(meta, "bedrooms") and not asked(meta, "seconds")
    done = transforms.apply(files, meta["id"], said["fix"]["op"], {k: v for k, v in said["fix"].items() if k != "op"})["meta"]
    assert not asked(done, "converted")
    r = run("crosstabs", {"slots": {"rows": ["converted"], "cols": ["variant"]}, "options": {}}, files, done)
    assert "“Yes”" in next(b["text"] for b in r["blocks"] if b["type"] == "sentence")
