# Recorded engine answers

`recorded-engine.json` holds answers recorded from Stats Studio's engine, so
the interface runs and is tested without Python. It is a byte-for-byte copy
of `tools/test/fake-stats.json` in the Global Safety Evidence Centre
repository, at commit `7134036`, made there by
`tools/stats_studio/tests/page_sample.py` from made-up data. Do not edit it by
hand.

`src/engine/recorded.ts` answers from it the way Stats Studio's own stand-in
(`tools/test/fake-stats.mjs`) does: one sample file of 600 cases, its data
check, suggestions for three goals, weight, split and filter, and six analyses
that replay their recorded result (Frequencies, Independent-samples t-test,
Crosstabs, Explore, Correlations and Kaplan-Meier survival), plus Power and
sample size. It also reads a CSV the person opens, so the Data workspace can
show any file.

Once the engine lives in this repository (`engine/`), the recorder moves with
it and writes this file here, and a test there fails when the file falls
behind the engine.
