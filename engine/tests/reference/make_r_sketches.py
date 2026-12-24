"""Runs the R shown under results (../../tally_engine/procedures/rsketch.py)
in R itself, and keeps what each run printed in r_sketches.json, for
../test_rsketch.py to hold to Tally's figures where there is no R.

    cd engine && .venv/bin/python tests/reference/make_r_sketches.py [analysis ...]

Needs R with the packages the lines name. Naming analyses runs those alone."""

import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]

import rsketch_cases as cases  # noqa: E402

KEPT = cases.HERE / "r_sketches.json"


def in_r(code: str, frame) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        frame.to_csv(Path(tmp) / "your-file.csv", index=False)
        (Path(tmp) / "lines.R").write_text("options(width = 200, digits = 10)\n" + code, encoding="utf-8")
        done = subprocess.run(["Rscript", "lines.R"], cwd=tmp, capture_output=True, text=True, timeout=300)
    if done.returncode:
        raise SystemExit(f"{code}\n{done.stderr[-2000:]}")
    return done.stdout


def main() -> None:
    kept = json.loads(KEPT.read_text(encoding="utf-8")) if KEPT.is_file() else {}
    todo = {k: v for k, v in cases.CASES.items() if not sys.argv[1:] or v[0] in sys.argv[1:]}
    results = {k: r for k in todo if "r" in (r := cases.result(k))}
    print("No R yet:", ", ".join(k for k in todo if k not in results))
    todo = results
    with ThreadPoolExecutor(4) as pool:
        said = dict(zip(todo, pool.map(lambda k: in_r(results[k]["r"], cases.frame()), todo)))
    for k in todo:
        kept[k] = {"r": results[k]["r"], "said": said[k]}
        there, gone = cases.held(results[k], said[k])
        kept[k]["held"] = sorted({f.rsplit("=", 1)[0] for f in there})
        print(f"{k}: {len(there)} figures in what R printed" + (f", {len(gone)} not: {gone}" if gone else ""))
    KEPT.write_text(json.dumps({k: kept[k] for k in cases.CASES if k in kept}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
