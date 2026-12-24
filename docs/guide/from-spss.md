# Moving from SPSS or jamovi

## Data files

Tally opens SPSS files (.sav, .zsav, .por) and jamovi files (.omv) with their
labels, measures and missing codes. **Download** on the Data page writes an
SPSS file again, and says what SPSS has no room for. See
[The data itself](reports.md#the-data-itself).

A portable file (.por) is an older format, and its missing codes arrive as
blanks. If the archive has the same data as a .sav file, open that one.

## SPSS syntax

Data archives often send a plain data file with a page of SPSS syntax that
labels it. To use one, open the data file, then choose **Change**, **Use SPSS
syntax**, and paste the syntax or choose the .sps file.

Tally shows what it would do, line by line, and what it leaves out and why.
Nothing changes until you choose **Use the syntax**, and one **Undo** takes it
all back.

### What Tally reads

| Command | What it does in Tally |
|---|---|
| `VARIABLE LABELS` | Labels variables |
| `VALUE LABELS`, `ADD VALUE LABELS` | Labels values. The first replaces the labels a variable had |
| `MISSING VALUES` | Sets missing codes, and one range such as `98 THRU HI` |
| `VARIABLE LEVEL` | Sets the measure |
| `FORMATS` | Sets the number of decimals |
| `RENAME VARIABLES` | Renames variables, two that swap names included |
| `RECODE` | Recodes into the same variables or new ones |
| `AUTORECODE` | Turns answers into codes in order, with the old answers as labels |
| `COUNT` | Counts how many variables hold one of the values you list |
| `COMPUTE`, `IF` | Makes or changes a variable |
| `SELECT IF` | Sets the file's filter. No case is deleted, and as in SPSS no later command brings one back |
| `FILTER BY`, `FILTER OFF`, `USE ALL` | Sets or clears the rest of the filter |
| `DO IF`, `ELSE IF`, `ELSE` | Does what is inside only for the cases it chooses. A case whose condition is missing is in none of the parts |
| `DO REPEAT` | Does the same commands for each variable or value in a list |
| `NUMERIC`, `STRING` | Makes empty variables for a later `RECODE` or `IF` |

Commands can be cut short as SPSS allows (`VAR LAB`), and `q1 TO q5` works. A
command ends with a full stop at the end of a line, or with an empty line. If
the data file lacks a variable, the others in the command are still labelled.

Formulas can use arithmetic, comparisons, `AND`, `OR` and `NOT`, and these
functions: `ABS`, `SQRT`, `EXP`, `LN`, `LG10`, `RND`, `TRUNC`, `MOD`, `MEAN`,
`SUM`, `SD`, `VARIANCE`, `MEDIAN`, `MIN` and `MAX` (with a least number of
answers, as in `MEAN.3`), `NVALID`, `NMISS`, `MISSING`, `SYSMIS`, `ANY` and
`RANGE`. `RND` and `TRUNC` take a second value, as in `RND(income, 10)`.

Inside `DO IF`, you can use the commands that make or change answers. Tally
leaves out a command that chooses cases or renames variables there, and says so.

`SELECT IF` goes by the answers as they were at that point. If a later command
changes a variable in its condition, Tally keeps which cases were chosen in a
new variable, `selected`, and filters on that. Variables that begin with `#` are
used and then dropped, as in SPSS.

### What it leaves out

- **Analyses.** Run them in the Analyse workspace.
- **Anything inside `LOOP`, `DEFINE` or a Python program,** and anything after
  `TEMPORARY`.
- **Everything after a command that moves to another file,** such as
  `MATCH FILES` or `AGGREGATE`. A `GET FILE` or `DATA LIST` at the start is
  taken to mean the file you have open.
- **`WEIGHT BY`.** Tally asks what kind of weight it is, so switch it on under
  **Change**, **Weights and filters**, **Weight cases**.
- **Dates and text functions** in a formula.

Read the list of what was left out before you go on. A later command may rely
on one that was not used.

Two differences to know about:

- SPSS counts 0 × a missing value as 0. In Tally it is missing.
- Tally does the commands in the order they are written. SPSS sets missing codes
  at once, ahead of any `COMPUTE` or `RECODE` above them that it has not yet run.

The **Recode values** dialog differs from the `RECODE` command in one way: it
moves the value labels with their codes. When you turn a scale round, 1 is
labelled as 5 was. The command leaves labels alone, as SPSS does, so follow it
with `VALUE LABELS`.

Tally's answers are checked against [PSPP](https://www.gnu.org/software/pspp/),
a free program that also reads SPSS syntax, case by case.

---

This guide is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
