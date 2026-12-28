"""A dash in a column of counts that has no 0, and a Studio beside 1 bed: none, said another way."""
import pandas as pd
import pytest

from tally_engine import quality, transforms


def note(tmp_path, heading, cells):
    path = tmp_path / "f.csv"
    path.write_text("Site," + heading + "\n" + "\n".join(f"S{i % 4},{c}" for i, c in enumerate(cells)), encoding="utf-8")
    from tally_engine.datasets import read_upload

    df, known, about = read_upload(str(path), "f.csv")
    return df, str(about)


def test_dashes_among_counts_with_no_nought_are_spoken_of(tmp_path):
    df, said = note(tmp_path, "Count", ["3", "-", "1", "7", "-", "2", "1", "-"] * 5)
    assert df["Count"].isna().sum() == 15 and "The dashes in “Count” (15 in all) were left as gaps, and no figure there is 0." in said


@pytest.mark.parametrize("heading, cells", [("Count", ["3", "-", "1", "0", "-", "2"]), ("Height", ["3", "-", "1", "7", "-", "2"]), ("Count", ["3", "", "1", "7", "", "2"]), ("Count", ["30", "-", "41", "57", "-", "82"])])
def test_and_otherwise_not(tmp_path, heading, cells):
    assert "dashes" not in note(tmp_path, heading, cells * 5)[1]


def test_a_studio_has_no_bedroom(files):
    assert quality.words_for_nought(["Studio", "1 bed", "2 bed"], "Size") == {"Studio"} and quality.words_for_nought(["Studio", "Loft"], "Size") == set()
    meta = files.adopt("flats", pd.DataFrame({"Size": ["Studio", "1 bed", "2 bed", "3 bed"] * 10}), {}, {"kind": "upload"})
    found = next(f for f in quality.check(meta, files.read_frame(meta))["findings"] if f["id"] == "amounts_as_text")
    assert "“Studio” read as 0" in found["vars"][0]["note"] and "missing" not in found["vars"][0]["note"]
    transforms.apply(files, meta["id"], "as_numbers", found["fix"]["args"])
    assert sorted(files.read_frame(files.read_meta(meta["id"])).iloc[:, 0].unique()) == [0, 1, 2, 3]
