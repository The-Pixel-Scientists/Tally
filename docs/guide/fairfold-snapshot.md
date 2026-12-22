# Open a Fairfold warehouse snapshot

[Fairfold](https://github.com/The-Pixel-Scientists/Fairfold) can give a funder
one file with its grant making in it: programmes, rounds, applications, awards,
payments, outcomes and more. Tally opens that file directly, with no database to
set up.

## Get the snapshot

In Fairfold, an administrator chooses **Data**, then **Download warehouse
snapshot**. The browser saves a file such as
`northfield-warehouse-snapshot.sql`.

## Open it

1. In Tally, choose **Open a file…** (Ctrl+O) and pick the file, or drop it on
   the window.
2. Choose a table. **Awards** has one row for each released award;
   **Applications**, one for each submitted application. Each table says what its
   rows are and how many it has.
3. Choose **Open**. The table opens as a file of its own, such as "Awards
   (northfield)".

To open another table, open the snapshot again. To put two together, use
**Merge** in the Change menu: the ids they share are the last variables in each.

## What Tally does to the table

- **Names beside ids.** An award's programme, round and organisation come in by
  name, and its financial year and quarter with them. Other tables get the names
  of what they point to in the same way.
- **Amounts in pounds.** Fairfold keeps amounts in pence. Tally shows 12500.00,
  not 1250000, and the variable's label gives the currency. An outcome measured
  in money is in pounds too.
- **Yes or no, dates and codes.** Yes-or-no columns are 1 and 0 with labels.
  Times are in UTC. Codes such as `registered_charity` are labelled in words.
- **One row for each thing, as it stands now.** Fairfold keeps a version of a
  row each time it changes. Tick **Open every version** to get them all, with
  the dates each one held. An award then has its organisation's and programme's
  names as they were when it was made.

## What is not in it

A snapshot has no names or contact details of people, no answers to questions
about personal matters, and no decision that has not been released. An
organisation's name is there, so a small group named after someone puts that name
in your file, and in any Tally project you save from it.

Tally copies the table when you open it and does not follow the snapshot
afterwards. Download a new snapshot for newer figures.

## If it will not open

Tally reads the snapshot as text and never runs anything in it. It takes only the
layout Fairfold writes, so a snapshot that was cut short, or edited, is refused
with the line where it went wrong. Download it again. No other `.sql` file opens
in Tally.
