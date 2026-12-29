# SPDX-License-Identifier: Apache-2.0
"""Numbers that stand for something, with nothing in the file to say what."""

import pandas as pd

from tally_engine import quality


def asked(files, **columns):
    df = pd.DataFrame({k: (v * 12)[:36] for k, v in columns.items()})
    meta = files.adopt("a file", df, None, {"kind": "upload"}, dates=True)
    found = quality.check(meta, files.read_frame(meta))["findings"]
    return meta, next((f for f in found if f["id"] == "codes_unnamed"), None)


def test_codes_with_no_labels_are_asked_about(files):
    _, found = asked(files, Gender=[1, 2, 2], Region=[1, 2, 3, 4, 5, 3], Smoking=[0, 1, 1, 0], Age=[31, 45, 28, 62, 39, 51, 70])
    assert [(v["name"], v["note"]) for v in found["vars"]] == [("Gender", "1 and 2"), ("Region", "1 to 5"), ("Smoking", "0 and 1")]
    assert found["level"] == "look" and "fix" not in found
    assert found["detail"].startswith("Gender, Region and Smoking look like codes")
    meta, found = asked(files, Gender=[1, 2, 2], Smoker=[0, 1, 1, 0], Age=[31, 45, 28, 62, 39, 51, 70])          # one who smokes or does not is a yes or a no
    ids = {f["id"]: [v["name"] for v in f["vars"]] for f in quality.check(meta, files.read_frame(meta))["findings"]}
    assert [v["name"] for v in found["vars"]] == ["Gender"] and ids["yes_or_no_codes"] == ["Smoker"]


def test_what_is_a_number_or_a_name_of_its_own_is_left(files):
    # so many children, a rating, a school that is called 3, and words
    _, found = asked(files, Children=[0, 1, 2, 3], Q1=[1, 2, 3, 4, 5], School=[1, 2, 3], Gender=["Woman", "Man", "Woman"], Status=[1.5, 2, 2.5])
    assert found is None


def test_a_code_for_no_answer_is_no_code_to_name(files):
    _, found = asked(files, Gender=[1, 2, 2, 1, 2, 99])
    assert found["vars"][0]["note"] == "1 and 2"


def test_it_goes_once_the_numbers_are_named(files):
    from tally_engine import transforms

    meta, found = asked(files, Gender=[1, 2, 2])
    assert found
    meta = transforms.apply(files, meta["id"], "variable", {"name": "Gender", "values": {"1": "Man", "2": "Woman"}})["meta"]
    assert not [f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "codes_unnamed"]
