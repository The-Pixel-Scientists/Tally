# Market research: TURF, MaxDiff and conjoint

These three are in a plugin, so they take no room in Tally for people who do not
need them. To get it, download `market-research.tallyplugin` from
[Tally's releases](https://github.com/The-Pixel-Scientists/Tally/releases), then
open it in Tally and press Install. The first time, Tally also asks you to get
Python for plugins ([Use a plugin](plugins.md)). The analyses are then in Expert,
under "From plugins".

All three take a weight, and run once for each group when the file is split.

## TURF: the range that reaches most people

**Which few of these reach the most people between them?** Use it to choose a
range, such as three flavours out of ten. The best three together are often not
the three most popular, because the same people may like all of those.

- **Items to choose from:** one variable for each item, saying whether the person
  wants it. Yes and no, 1 and 0, or a tick and a blank are understood. Where the
  answers are ticks and blanks, somebody who ticked nothing counts as wanting
  nothing, so leave out anybody who was never asked (**Data**, **Select cases**).
- **Always in the range:** items you have settled on already.
- **How many to choose:** 3 to start with, up to 10.
- **Answers that count as wanting it:** for a rating, type the answers that count,
  such as `4, 5`.

You get the best range of each size, how much each step adds, and the ten best of
the size you asked for. Tally goes through every combination, apart from those
that cannot win. If there are too many, it builds the range one item at a time,
improves it by swaps, and says so.

## MaxDiff: best and worst choices

**Which of these do people prefer?** Each question shows a few of the items and
asks for the best and the worst. The file has one row for each person, with the
questions side by side:

| id | q1_a | q1_b | q1_c | q1_best | q1_worst | q2_a | ... |
|---|---|---|---|---|---|---|---|
| 1 | Taste | Price | Size | Price | Size | Local | ... |

- **Items shown, question by question:** everything shown in question 1, then
  question 2, and so on. Every question shows the same number.
- **Picked as best** and **Picked as worst:** one variable for each question, in
  the same order.
- **Who answered:** only if the file has a row for each question instead.
- **Best and worst are given as:** choose "Its place in the question" if a pick of
  2 means the second item shown.

You get how often each item was picked as best and as worst, and its share of
preference: how many would choose it if all were on offer. That comes from a logit
model where the best is picked from everything shown and the worst from the rest.

## Conjoint: what drives a choice

**How much does each feature count?** Each question offers a few options made of
features, and the person chooses one. The file has one row for each option in each
question:

| id | question | chosen | brand | size | price |
|---|---|---|---|---|---|
| 1 | 1 | 0 | Acme | Small | 2.50 |
| 1 | 1 | 1 | Bolt | Large | 3.00 |
| 1 | 1 | 0 | | | |

- **Who answered**, **Which question** and **Whether it was chosen:** the first
  three columns above.
- **Features:** brand and size here. A row with every feature and the price empty
  stands for "none of these".
- **Price:** an amount, taken as a straight line. If you leave it out, put price
  under Features and each price gets a worth of its own.

You get how much each feature counts, what each level is worth and, if people were
put off by a higher price, what each level is worth in money.

## How the figures are worked out

MaxDiff and conjoint are conditional logit models. Standard errors allow for each
person answering several questions. The engine's tests check both against `clogit`
in R's survival package, and TURF against going through every combination.

The models describe people as a whole. They do not give each person a set of
preferences of their own, as hierarchical Bayes in specialist software does. If
groups may want opposite things, split the file and compare them.

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
