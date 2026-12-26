# SPDX-License-Identifier: Apache-2.0
"""What says who people are, and a code in place of each (personal.py)."""

import json
import zipfile

import pandas as pd
import pytest

from conftest import Study
from tally_engine import later, personal, project, quality, transforms

FIRST, LAST = ["Amy", "Ben", "Cal", "Dee"], ["Ash", "Bell", "Cole", "Dunn", "Ellis"]
MAILS = [f"{a}.{b}@example.org".lower() for a in FIRST for b in LAST]


def people(**more) -> pd.DataFrame:
    return pd.DataFrame({"RecipientLastName": LAST * 4, "RecipientEmail": MAILS, "Born": range(1980, 2000), "Q1": [1, 2, 3, 4, 5] * 4, **more})


def finding(s: Study) -> dict | None:
    return next((f for f in quality.check(s.meta, s.files.read_frame(s.meta))["findings"] if f["id"] == "who_people_are"), None)


@pytest.mark.parametrize(("name", "answers", "told"), [
    ("Contact", MAILS, "email addresses"),
    ("RecipientFirstName", FIRST, "names"),
    ("Patient name", ["Amy Ash", "Ben Bell", "Cal Cole"], "names"),
    ("Mobile", ["07700 900123", "07700900456", "+44 7700 900789"], "phone numbers"),
    ("Reached on", ["01632 960123", "07700900456", "+44 7700 900789"], "phone numbers"),
    ("NHS no", ["943 476 5919", "9434765870", "943 476 5838"], "NHS numbers"),
    ("NI", ["QQ123456C", "AB 12 34 56 C", "AA123456B", "AB123456D", "CE123456A", "CE123457A"], "National Insurance numbers"),
    ("IPAddress", ["192.0.2.1", "198.51.100.7", "203.0.113.9"], "addresses of their computers"),
    ("Home address", ["1 High Street", "22 Mill Lane", "Flat 3, 9 The Row"], "addresses"),
    ("Postcode", ["S1 2AB", "LS11 9ZZ", "M1 1AE"], "postcodes"),
])
def test_what_says_who_somebody_is(name, answers, told):
    assert personal.kind(personal.said({"name": name}), answers)[0] == told


@pytest.mark.parametrize(("name", "answers"), [
    ("School name", ["Hill Top", "Mill Lane", "St Ann"]), ("Company phone", ["01632 960123", "01632 960124", "01632 960125"]),
    ("Has a mobile phone", ["Yes", "No", "Not sure"]), ("Phone make", ["Nokia", "Sony", "Apple"]), ("Variable name", ["age", "sex", "pay"]),
    ("Email", ["Weekly", "Monthly", "Never"]), ("Email address given", ["Yes", "No", "Later"]), ("IP rating", ["IP67", "IP68", "IP54"]),
    ("Barcode", ["5012345678900", "5012345678917", "5012345678924"]), ("Address", ["Rural", "Town", "City"]),
])
def test_what_does_not(name, answers):
    assert personal.kind(personal.said({"name": name}), answers) is None


def test_an_nhs_number_checks_itself():
    assert personal.nhs_number("943 476 5919") and not personal.nhs_number("943 476 5918") and not personal.nhs_number("0000000000")


def test_the_same_answer_has_the_same_code_and_a_big_file_no_two_alike():
    first, again = personal.codes(MAILS, "a"), personal.codes(MAILS[:3], "a")
    assert all(first[m] == again[m] for m in MAILS[:3]) and personal.codes(MAILS, "b")[MAILS[0]] != first[MAILS[0]]
    assert len(set(first.values())) == 20 and not any(w in " ".join(first.values()).lower() for w in ("amy", "ash"))
    made = personal.codes([f"p{i}@example.org" for i in range(60_000)], "a")
    assert len(set(made.values())) == 60_000
    assert personal.codes(["Amy  Ash", "amy ash"], "a")["Amy  Ash"] == personal.codes(["amy ash"], "a")["amy ash"]


def test_the_data_check_says_so_and_codes_put_it_right(files):
    s = Study(files, people(DOB=pd.to_datetime(["1980-01-02"] * 20), Phone=[None, *range(447700900100, 447700900119)]))
    told = finding(s)
    assert told["level"] == "note" and told["fix"]["args"]["vars"] == ["RecipientLastName", "RecipientEmail", "Phone"]
    assert "Dates of birth can tell who somebody is too" in told["detail"]
    done = transforms.apply(s.files, s.meta["id"], told["fix"]["op"], told["fix"]["args"])
    df = s.files.read_frame(done["meta"])
    assert done["say"].startswith("44 codes put in place of what RecipientLastName, RecipientEmail and Phone held.")
    assert df["RecipientLastName"].nunique() == 5 and df["RecipientLastName"][0] == df["RecipientLastName"][5] and df["Phone"].isna().sum() == 1
    assert "ash" not in df.to_csv().lower() and "4477" not in df.to_csv()
    assert not any(f["id"] == "who_people_are" for f in quality.check(done["meta"], df)["findings"])


def test_a_project_does_not_hold_what_the_codes_were_made_with(files, tmp_path):
    s = Study(files, people())
    meta = transforms.apply(s.files, s.meta["id"], "codes_for_people", {"vars": ["RecipientEmail"]})["meta"]
    key = meta["steps"][-1]["o"]["key"]
    project.save(s.files, meta["id"], str(tmp_path / "one.tally"))
    with zipfile.ZipFile(tmp_path / "one.tally") as z:
        held = {n: z.read(n) for n in z.namelist()}
    assert key and not any(key.encode() in b or b"amy.ash" in b for b in held.values())
    assert json.loads(held["meta.json"])["steps"][-1]["o"] == {"vars": ["RecipientEmail"]}


def test_a_later_download_gets_the_same_codes(files):
    s = Study(files, people())
    meta = transforms.apply(s.files, s.meta["id"], "codes_for_people", {"vars": ["RecipientLastName", "RecipientEmail"]})["meta"]
    more = pd.concat([people(), pd.DataFrame({"RecipientLastName": ["Gray"], "RecipientEmail": ["fay.gray@example.org"], "Born": [2001], "Q1": [2]})], ignore_index=True)
    got = later.again(s.files, meta, s.files.create("later", more, {}))
    here = s.files.read_frame(meta)
    assert got.sure and got.df["RecipientEmail"][:20].tolist() == here["RecipientEmail"].tolist()
    kept = {**meta, "steps": [{**x, "o": {k: v for k, v in x["o"].items() if k != "key"}} for x in meta["steps"]]}          # opened from a project
    assert not later.again(s.files, kept, s.files.create("later", more, {})).sure
