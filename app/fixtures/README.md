# Recorded engine answers

`recorded-engine.json` holds answers recorded from the engine on made-up
data, so the interface runs and is tested without Python. The figures were
recorded from Stats Studio's engine, the one `engine/` came from; the
catalogue of analyses and each result's script come from Tally's own engine,
written in by `../scripts/refresh-recording.py`:

```sh
cd engine && uv run python ../app/scripts/refresh-recording.py
```

Do not edit the file by hand.

`src/engine/recorded.ts` answers from it: one sample file of 600 cases, its
data check, suggestions for three goals, weight, split and filter, and six
analyses that replay their recorded result (Frequencies, Independent-samples
t-test, Crosstabs, Explore, Correlations and Kaplan-Meier survival), plus
Power and sample size. It also reads a CSV the person opens, so the Data
workspace can show any file.

Once `engine/` records its own answers for the interface, a test there should
fail when this file falls behind the engine.
