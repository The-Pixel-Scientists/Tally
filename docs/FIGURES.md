# Figures for a document

A report quotes numbers, and the numbers change: a late batch of answers
comes in, or a weight is put right. This page describes the file Tally writes
so that a document can take figures from a Report, find each of them again
after the analysis has been run once more, and say where it came from.
[Quoin](https://github.com/The-Pixel-Scientists/Quoin), the writing app from
the same project, reads it. Any other program may too.

## Where it is

- **In every project.** A `.tally` file is a zip, and `figures.json` is one of
  its parts. It is written each time the project is saved.
- **On its own.** In the Report, choose **Download** and then **Figures for
  Quoin**. It is the same file, for a writer who should not have the data.
  Download it again over the old one when the results change.

Nothing is written or run again by itself. A document sees new figures only
once you have run the analysis and saved.

## What is in it

The file is JSON in UTF-8.

| Key | What it holds |
| --- | --- |
| `format` | Always `"tally-figures"`. |
| `version` | `1`. It goes up only when an older reader would go wrong. New keys may appear without that, so leave alone any you do not know. |
| `engine` | The version of Tally's engine that wrote it. |
| `name` | The name of the data file in Tally. |
| `saved_at` | When it was written, in UTC. |
| `problem` | Only there when the figures could not be written, and says why. `results` is then empty, which does not mean that the results are gone. |
| `results` | The results of the Report, by id, in the Report's order. Those left out of the report are not here. |

A result keeps its id when it is run again in its place (**Run again**), so the
id is what ties a document to it.

Each result holds:

| Key | What it holds |
| --- | --- |
| `title` | Its title, such as `"Crosstabs"`. |
| `sentences` | What was found, in words, by name: `"Finding"`, or `"Income: Finding"` when the analysis takes several variables in turn. |
| `tables` | Its tables, by title. One whose title does not say which variable it is of has that first: `"Income: Effect size"`. |
| `charts` | Its charts, by title. |
| `mark` | A SHA-256 of the title, sentences and tables. Two results with the same mark say the same. |
| `out_of_date` | What has changed in the file since the analysis was run, in a sentence, or `null`. |
| `made` | How it was made. See [Where a figure came from](#where-a-figure-came-from). |

### A table

| Key | What it holds |
| --- | --- |
| `cells` | Each figure, by the name of its row and then of its column: `cells["North, Count"]["Women"]`. Empty cells are not there. |
| `print` | The table to print: a list of rows of text, the headings first. No two headings are the same; one with no words is made of spaces. |
| `rows`, `columns` | The name in `cells` of each printed row (without the headings) and each printed column. `null` where there is none, such as the column that names the rows. |
| `title`, `notes` | Its title, and the notes under it. |

### A chart

`title`, `headline`, `description` (its text alternative), `source`, and `svg`:
the picture, as the Report shows it, in light colours. `svg` is `null` when
there is no picture, which happens when the engine saved without the app or
when the picture is larger than 2 MB.

## Two promises

**A figure reads as the Report has it.** Figures are text, already rounded:
`"62.4%"`, `"<.001"`. A count that Tally hides because it is small is a star
here as well, and nothing in the file gives it away. There are no rows of data
in the file.

**A figure is found by name, never by place.** Names are made of words the
reader can see. When a region drops out of the data its name goes too, and a
document can say that the figure is no longer there. Counting places instead
would put the next region's number in the sentence.

Where two have the same name, each says how many there are: `"North (1 of 2)"`
and `"North (2 of 2)"`. If one goes, both names go, so neither is taken for the
other. The rows of a table that has no names for them, such as a test on one
line, are `"Row"`, or `"Row (1 of 2)"` and so on.

Some names are Tally's own numbers, such as `"Cluster 1"`. Run again on other
data, the first cluster can be a different group of people. Read those figures
again when they change.

## Where a figure came from

`made` says enough to work the result out again:

| Key | What it holds |
| --- | --- |
| `analysis`, `choices` | The analysis, and the variables and options chosen for it. |
| `reading` | How the file was read: its weight, filter, split and base, and the kind, labels and missing codes of each variable used. |
| `in_words` | The weight, filter, split and base in a sentence. |
| `at` | When it was run, in UTC. |
| `data` | A SHA-256 of `data.parquet` in the project it was saved in. `null` in a file downloaded on its own. |
| `plugin` | The name and version of the plugin, for a result that came from one. |

To check a figure, find the project whose `data.parquet` has that SHA-256 and
run the result again with Tally's engine, which is under the Apache License 2.0
and needs neither the app nor an account:

```python
import json, zipfile
from tally_engine import figures, replay

with zipfile.ZipFile("Clinic survey.tally") as z:
    z.extract("data.parquet")
    saved = json.loads(z.read("figures.json"))["results"]

for id, result in saved.items():
    made = result["made"]
    again = replay.replay("data.parquet", made["reading"], made["analysis"], made["choices"]).result
    same = figures.build({}, [{**again, "id": id}])["results"][id]["mark"] == result["mark"]
    print(result["title"], "is the same" if same else "is different")
```

A result that was out of date when it was saved was made from the data as it
was before, so it may differ. One with a chart title or a note of your own is
the same: the mark covers sentences and tables.

## What it gives away

The file holds what the Report shows, and the names, labels, filters and
missing codes behind it. Read the filters before you send it to somebody: a
filter such as `clinic == "Harbour Street"` is in it as you typed it.
