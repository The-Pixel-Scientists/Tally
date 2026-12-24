# Writing a plugin

A plugin adds analyses to Tally. It is Python in one small file, and anyone can
write one and pass it on. To install one that somebody else wrote, see
[Use a plugin](guide/plugins.md).

## What a plugin can and cannot do

Tally does not check plugins, so it runs each one in a sealed room: a Python of
its own inside Tally's window, shut off by the browser that draws the window.

- It is given the variables the person puts in its boxes, for the cases in use,
  and the weight if it says it uses one. It is not given the file's name or its
  other variables.
- It has no internet and cannot see the computer's files.
- It starts fresh for every run and is gone when the run ends, so it cannot keep
  anything.
- It answers with sentences, tables and charts, which Tally draws. Links are
  taken out, and so is an equals sign at the start of a cell, which a spreadsheet
  would read as a formula.

Every result says which plugin it came from, who wrote it, and that Tally has
not checked its figures.

## The file

A plugin is a zip whose name ends in `.tallyplugin`. The worked example is in
[examples/plugins/gini](../examples/plugins/gini):

```
plugin.json     what the plugin is, and the boxes and options of its analyses
plugin.py       a function for each analysis
```

It can hold more modules, as [examples/plugins/market-research](../examples/plugins/market-research) does, and small tables as `.csv`, `.json` or `.txt`, up to
5 MB zipped. A LICENSE file is welcome. Zip the folder and rename it, or:

```
cd examples/plugins/gini && zip -r ../gini.tallyplugin .
```

## plugin.json

| Field | |
|---|---|
| `tally_plugin` | `1`, the version of this format |
| `id` | small letters, digits and hyphens. A plugin with the same id replaces the one installed |
| `name`, `author`, `licence` | shown before anyone installs it, and `name` and `author` on every result |
| `version` | such as `1.0.0` |
| `about` | a sentence or two; may be left out |
| `libraries` | any of `numpy`, `pandas`, `scipy`, `scikit-learn`, `statsmodels`. Leave it out if Python alone will do: the plugin then starts faster |
| `analyses` | from 1 to 30, each as below |

Each analysis:

| Field | |
|---|---|
| `id` | small letters, digits and hyphens |
| `function` | the function in `plugin.py`; left out, the id with underscores for hyphens |
| `title`, `question` | its name, and the question it answers in plain words |
| `about` | when to use it; may be left out |
| `weights` | `used` if it takes a survey weight, otherwise `ignored`, which the result then says |
| `missing` | `leave out` (the usual) drops a case missing any chosen variable; `keep` leaves it in, with `None` for the missing value |
| `slots` | the boxes for variables |
| `options` | the choices under them; may be left out |

A box has an `id`, a `label`, and any of `measures` (`nominal`, `ordinal`,
`scale`), `types` (`number`, `text`, `date`; numbers if left out), `min`, `max`
(`null` for any number) and a `hint`. It takes one variable unless `min` and
`max` say otherwise.

An option has an `id`, a `label`, a `type` (`check`, `select`, `checks`,
`number`, `text`) and a `default`. A `select` or `checks` has `choices`, each a
`value` and a `label`. A `number` can have a `min` and a `max`.

Tally refuses a field it does not know, so a slip in spelling shows up at once.

## plugin.py

```python
from tally_plugin import Result, Stop


def gini(data, options):
    amount = data["amount"]
    if min(amount.values) < 0:
        raise Stop(f"{amount.label} has values below nought.")
    ...
    result = Result()
    result.sentence(f"{amount.label} has a Gini coefficient of {g:.2f}.")
    result.table("How evenly it is shared out", [("n", "N", "int"), ("gini", "Gini coefficient", "num")], [{"n": data.cases, "gini": g}])
    return result
```

`data["amount"]` is the variable in the box called `amount`, or a list of them
if the box takes several. Each has `values`, `name`, `label`, `type`, `measure`,
`labels` (what its codes mean) and `label_of(value)`. Dates come as text, such
as `"2026-12-22"`. `data.cases` is how many cases there are, `data.weight` their
weights or `None`, and `data.group` which group this is when the file is split
(the function runs once for each). With a frequency weight, each case comes as
many times as it counts, and `data.copy` numbers them from 0; otherwise it is
`None`. A plugin that puts several rows together, such as those of one person,
needs it to keep the copies apart. `data.frame()` gives a pandas DataFrame, if
`pandas` is among the plugin's libraries.

`options["top"]` is the person's choice, already checked. Numbers come as
floats.

`raise Stop("...")` ends the run with a message in your own words. Use it for
anything the person can put right.

### What a result can hold

Call these in the order they should be read.

| | |
|---|---|
| `sentence(text)` | the finding in words. A result with one sentence opens with it |
| `text(text)`, `heading(text)` | |
| `notice(text, warn=False)` | something to know before relying on the figures |
| `table(title, columns, rows, notes=())` | `columns` are `(key, heading, format)`; `rows` are dicts by key. Up to 2,000 rows |
| `bar(title, categories, {name: values})` | also `stacked`, `horizontal`, `suffix`, `intervals={name: [(low, high), ...]}` |
| `line(title, x, {name: values})` | also `suffix`, `bands={name: (lows, highs)}` |
| `scatter(title, x, y)` | also `groups`, `lines={name: [(x, y), ...]}`. Up to 5,000 points |
| `histogram(title, values)` | also `bins` |
| `forest(title, [(label, estimate, low, high), ...])` | also `ref`, `log` |

Every chart takes `x_label`, `said` (what the chart shows, for someone who
cannot see it: please give it) and `headline`. All but the histogram and the
forest plot take `y_label` too.

Column formats: `text`, `int`, `n` (a count, weighted or not), `num`, `num1`,
`num2`, `num3`, `num4`, `pct` (give 12.5 for 12.5%), `p` and `auto`. Give figures
unrounded and let the format round them.

## Try it

Open the `.tallyplugin` file in Tally, as you would a data file, and install it.
Its analyses are in Expert, under "From plugins". After a change, zip it and
open it again: Tally offers to replace the copy it has.

If the code stops with an error, Tally says which line. `print` goes nowhere, so
use `result.text(...)` to look at a value.

## Before you pass it on

- Compare the figures with a source you trust, such as an R package, and say in
  `about` which one.
- Try a file with missing values, a weight and a split.
- Say who wrote it and under which licence.

This guide is licensed under [CC BY 4.0](../LICENSE-docs), as is the rest of `docs/`.
