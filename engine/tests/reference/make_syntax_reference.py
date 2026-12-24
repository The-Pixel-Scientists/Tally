"""Writes syntax_reference.json: what PSPP, GNU's free reader of SPSS syntax,
makes of the scripts below, for test_syntax.py to hold Tally to.

    uv run python tests/reference/make_syntax_reference.py      (from engine/)

Needs `pspp` 2.0 (Ubuntu and Debian: apt-get install pspp). PSPP is run as a
program of its own to give the figures; nothing of it is in Tally.

Left out on purpose: 0 times a missing value, which SPSS and PSPP count as 0
and Tally as missing (docs/guide/from-spss.md); RECODE INTO a variable that
is there already, where PSPP blanks what IBM's reference leaves alone; and
TRUNC(4.1 * 100), held a few bits short of 410, where PSPP gives 409: it makes
the allowance IBM's reference describes for small numbers only.
"""

import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

HERE = Path(__file__).resolve().parent
CASES = 60
SCRIPTS = {
    "recode": "RECODE q1 TO q4 (1=5)(2=4)(4=2)(5=1)(ELSE=COPY).",
    "recode into": "RECODE q1 q2 (1,2=1)(3=2)(4,5=3)(MISSING=SYSMIS) INTO a1 a2.\nRECODE age (LO THRU 29=1)(30 THRU 44=2)(45 THRU 64=3)(65 THRU HI=4) INTO band.",
    "recode edges": "RECODE inc (LOWEST THRU 0=0)(0 THRU 250=1)(250 THRU HIGHEST=2)(SYSMIS=9) INTO incg.\nRECODE temp (LO THRU -0.1=1)(0 THRU 5.5=2)(5.6 THRU HI=3) INTO t3.\nRECODE q1 (MISSING=0)(ELSE=1) INTO has.",
    "recode texts": "RECODE sex ('m'='M')('f'='F').\nRECODE reg ('North'=1)('South'=2)('East'=3)('West'=4) INTO regn.",
    "arithmetic": "COMPUTE a=q1+q2*2-q3/4.\nCOMPUTE b=inc**2.\nCOMPUTE c=-2**2.\nCOMPUTE d=1/z.\nCOMPUTE e=-temp.",
    "powers go from left to right": "COMPUTE a=2**3**2.\nCOMPUTE b=(q1+1)**2**0.5+1.\nCOMPUTE c=ABS(temp)**2**2**0.5*3.\nCOMPUTE d=q1**2+q2**2.",
    "rounding": "COMPUTE a=RND(q1/2).\nCOMPUTE b=RND(-q1/2).\nCOMPUTE c=RND(inc,10).\nCOMPUTE d=TRUNC(inc,5).\nCOMPUTE e=RND(temp,0.5).\nCOMPUTE f=TRUNC(temp,2)+1.\nCOMPUTE g=TRUNC(temp).\nCOMPUTE h=MOD(temp,3).",
    "across variables": "COMPUTE a=MEAN(q1,q2,q3,q4).\nCOMPUTE b=MEAN.3(q1 TO q4).\nCOMPUTE c=SUM.4(q1 TO q4).\nCOMPUTE d=SD(q1 TO q4).\nCOMPUTE e=MAX.2(q1 TO q4).\nCOMPUTE f=NVALID(q1 TO q4).\nCOMPUTE g=NMISS(q1 TO q4).\nCOMPUTE h=MEDIAN(q1 TO q4).\nCOMPUTE i=VARIANCE.3(q1 TO q4)*2.",
    "logic with missing answers": "COMPUTE a=(q1<=2 AND q2<=2).\nCOMPUTE b=(q1<=2 OR q2<=2).\nCOMPUTE c=NOT(q1=1).\nCOMPUTE d=q1 GT 3 OR q2 EQ 1 AND q3 NE 2.\nCOMPUTE e=ANY(q1,1,5).\nCOMPUTE f=RANGE(age,18,34,60,70).\nCOMPUTE g=MISSING(q1).\nCOMPUTE h=ANY(q1,q2,q3).\nCOMPUTE i=ANY(1,q1,q2,q3).",
    "if, with and without brackets": "COMPUTE x=0.\nIF (q1<=2) x=1.\nIF q1>=4 AND age<50 x=2.\nIF MISSING(q1) x=9.\nIF (q1=1) OR (q2=1) x=3.\nIF (q1=1 AND (q2=2 OR q3=2)) x=q1+4.\nIF NOT(q1=1) AND q4=5 w=1.\nIF sex='m' v=2.",
    "count": "COUNT a=q1 TO q4 (1,2).\nCOUNT b=q1 q2 q3 (4 THRU HI).\nCOUNT c=q1 TO q4 (MISSING).\nCOUNT d=q1 TO q4 (SYSMIS).\nCOUNT e=q1 TO q4 (8) age (LO THRU 30).",
    "missing codes first": "MISSING VALUES q1 q2 ().\nCOMPUTE a=q1+q2.\nMISSING VALUES q3 (3, 8, 9).\nCOMPUTE b=MEAN(q3,q4).",
    "names that change places": "RENAME VARIABLES (q1 q2=first second).\nCOMPUTE t=first+second.\nRENAME VARIABLES (q3=q4)(q4=q3).",
    "do if": "DO IF (q1<=2).\nCOMPUTE g=1.\nELSE IF (q1=3).\nCOMPUTE g=2.\nELSE.\nCOMPUTE g=3.\nEND IF.",
    "do if with recode": "DO IF age<30.\nRECODE q1 (1 THRU 2=1)(ELSE=0) INTO y.\nELSE IF age<60 AND q2<=3.\nRECODE q2 (1 THRU 2=1)(3=5) INTO y.\nCOMPUTE q3=q3*10.\nELSE.\nRECODE q4 (1=100).\nIF (q1=1) y=77.\nEND IF.",
    "do if inside do if": "DO IF (sex='m' OR sex='M').\n  DO IF (age>40).\n  COMPUTE a=1.\n  ELSE.\n  COMPUTE a=2.\n  END IF.\n  COMPUTE b=q1.\nELSE.\n  COMPUTE a=3.\nEND IF.",
    "do if with texts": "STRING s (A8).\nDO IF (reg='North').\nCOMPUTE s='up'.\nELSE IF (reg='South').\nCOMPUTE s='down'.\nELSE.\nCOMPUTE s=reg.\nEND IF.",
    "do repeat": "DO REPEAT v=q1 TO q4 /n=n1 TO n4 /k=1 TO 4.\nRECODE v (1,2=1)(ELSE=0) INTO n.\nCOMPUTE n=n*k.\nEND REPEAT.",
    "do repeat over numbers and texts": "COMPUTE tot=0.\nDO REPEAT v=q1 q3 /w=0.5 2 /t='m' 'F'.\nIF (sex=t) tot=w+v.\nEND REPEAT PRINT.",
    "do if inside do repeat": "COMPUTE ones=0.\nDO REPEAT v=q1 TO q4.\nDO IF (v=1).\nCOMPUTE ones=ones+1.\nEND IF.\nEND REPEAT.",
}


def survey() -> pd.DataFrame:
    r = np.random.default_rng(1948)

    def some(x, blank=0.08):
        x = np.asarray(x, dtype="float64")
        x[r.random(CASES) < blank] = np.nan
        return x
    asked = {q: some(r.choice([1, 2, 3, 4, 5, 8, 9], CASES)) for q in ("q1", "q2", "q3", "q4")}
    return pd.DataFrame({"id": np.arange(1.0, CASES + 1), **asked, "age": some(r.choice([*range(16, 95), 98, 99], CASES), 0.03),
                         "inc": some(np.round(r.normal(300, 220, CASES), 2)), "temp": some(np.round(r.normal(0, 8, CASES), 1)), "reg": r.choice(["North", "South", "East", "West", ""], CASES),
                         "sex": r.choice(["m", "f", "M", "F"], CASES), "z": r.choice([0.0, 1.0], CASES)})


def plain(df: pd.DataFrame) -> dict[str, list]:
    return {str(c): [None if pd.isna(x) or x == "" else x if isinstance(x, str) else round(float(x), 9) for x in df[c]] for c in df}


if __name__ == "__main__":
    df = survey()
    out = {"data": plain(df), "missing": {**{q: [8, 9] for q in ("q1", "q2", "q3", "q4")}, "age": [98, 99]}, "scripts": []}
    with tempfile.TemporaryDirectory() as folder:
        before, after, script = (f"{folder}/{n}" for n in ("before.sav", "after.sav", "run.sps"))
        pyreadstat.write_sav(df, before, missing_ranges=out["missing"])
        for name, text in SCRIPTS.items():
            Path(script).write_text(f"GET FILE='{before}'.\n{text}\nEXECUTE.\nSAVE OUTFILE='{after}'.\n", encoding="utf-8")
            done = subprocess.run(["pspp", "-o", f"{folder}/said.txt", script], capture_output=True, text=True)
            if done.returncode or "error:" in done.stdout + done.stderr:
                raise SystemExit(f"{name}: {done.stdout}{done.stderr}")
            made, _ = pyreadstat.read_sav(after, user_missing=True)
            now = plain(made)
            out["scripts"].append({"name": name, "text": text, "names": list(now), "changed": {k: v for k, v in now.items() if v != out["data"].get(k)}})
    (HERE / "syntax_reference.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
