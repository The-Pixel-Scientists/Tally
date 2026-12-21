# SPDX-License-Identifier: AGPL-3.0-or-later
"""Writes the sample survey the app offers on first open.

The cases are the engine's made-up test respondents (engine/tests/data/study.csv,
random numbers from a fixed seed: no real person or survey), with the labels
and measures below. Saved as SPSS so the labels travel with the file.

    cd engine && uv run python ../app/scripts/make-sample.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "engine" / "tests" / "data" / "study.csv"

AGREE = {1: "Strongly disagree", 2: "Disagree", 3: "Neither", 4: "Agree", 5: "Strongly agree"}

# name: (label, measure, value labels). The two sets of three statements each
# share an underlying view, as engine/tests/reference/make_reference.R draws them.
VARIABLES: dict[str, tuple[str, str, dict]] = {
    "id": ("Respondent number", "nominal", {}),
    "region": ("Region", "nominal", {1: "North", 2: "South", 3: "East", 4: "West"}),
    "gender": ("Gender", "nominal", {1: "Women", 2: "Men"}),
    "age": ("Age in years", "scale", {}),
    "clinic": ("Clinic attended", "nominal", {}),
    "income": ("Household income a year", "scale", {}),
    "q1": ("I trust the advice I am given", "ordinal", AGREE),
    "q2": ("Staff explain things clearly", "ordinal", AGREE),
    "q3": ("I would recommend the clinic", "ordinal", AGREE),
    "q4": ("Getting an appointment is easy", "ordinal", AGREE),
    "q5": ("Opening hours suit me", "ordinal", AGREE),
    "q6": ("The clinic is easy to reach", "ordinal", AGREE),
    "score1": ("Wellbeing score, first visit", "scale", {}),
    "score2": ("Wellbeing score, second visit", "scale", {}),
    "score3": ("Wellbeing score, third visit", "scale", {}),
    "satisfied": ("Satisfied overall", "nominal", {0: "No", 1: "Yes"}),
    "worry": ("How much they worry about their health", "ordinal", {1: "A little", 2: "Some", 3: "A lot"}),
    "visits": ("Visits in the last year", "scale", {}),
    "wt": ("Survey weight", "scale", {}),
    "time": ("Months until they left the clinic, or were last seen", "scale", {}),
    "event": ("Left the clinic", "nominal", {0: "Still attending", 1: "Left"}),
    "transport": ("How they travel to the clinic", "nominal", {}),
}
OUT = ROOT / "app" / "src" / "samples" / "sample-survey.sav"


def main() -> None:
    df = pd.read_csv(CASES)
    missing = [c for c in df.columns if c not in VARIABLES]
    if missing:
        raise SystemExit(f"No label for: {', '.join(missing)}")
    pyreadstat.write_sav(
        df,
        str(OUT),
        file_label="Sample survey: 600 made-up respondents",
        column_labels={c: VARIABLES[c][0] for c in df.columns},
        variable_value_labels={c: {float(k): v for k, v in VARIABLES[c][2].items()} for c in df.columns if VARIABLES[c][2]},
        variable_measure={c: VARIABLES[c][1] for c in df.columns},
    )
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(df)} cases, {len(df.columns)} variables.")


if __name__ == "__main__":
    main()
