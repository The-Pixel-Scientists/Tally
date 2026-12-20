# SPDX-License-Identifier: AGPL-3.0-or-later
"""Brings fixtures/recorded-engine.json into line with Tally's own engine.

The recording was made from Stats Studio's engine before it became Tally's.
This takes the catalogue (the analyses and their dialogs) and each result's
script from Tally's engine, so the interface shows what Tally's engine says,
and keeps the recorded figures, which the two engines share.

    cd engine && uv run python ../app/scripts/refresh-recording.py

Once engine/ records its own answers for the interface, that replaces this.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from tally_engine import replay
from tally_engine.app import create_app

PATH = Path(__file__).resolve().parents[1] / "fixtures" / "recorded-engine.json"


def main() -> None:
    recording = json.loads(PATH.read_text(encoding="utf-8"))
    client = TestClient(create_app())
    catalogue = client.get("/catalogue").json()
    recording["_about"] = (
        "Answers recorded from Tally's engine on made-up data, for running the interface without Python. "
        "Refreshed by app/scripts/refresh-recording.py; do not edit by hand."
    )
    recording["catalogue"] = catalogue
    name = recording["file"]["name"]
    for result in [*recording["results"], recording["power"]]:
        result["code"] = result["code"].replace("Stats Studio", "Tally")
        result["script"] = replay.script([result], None if result["procedure"] == "power" else name)
    recording["file"]["owner"] = ""
    PATH.write_text(json.dumps(recording, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Refreshed {PATH.name}: {len(catalogue['procedures'])} analyses.")


if __name__ == "__main__":
    main()
