# Translating results

A proposal for [#37](https://github.com/The-Pixel-Scientists/Tally/issues/37).
Nothing here is built. The interface is translated as
[TRANSLATING.md](TRANSLATING.md) describes; this is about the text the engine
writes.

## Why it is a separate problem

The interface looks up whole phrases. The engine builds sentences around the
person's own data:

```python
f"Survival {'differed' if significant(p) else 'did not differ significantly'} between the groups of {name}, …"
```

By the time the interface has the sentence, the pieces are gone, so there is
nothing to look up. Two more things follow from that:

- Another language needs whole sentences. In Welsh the verb comes first, and a
  word's first letter can change after the word before it. Swapping "differed"
  for a Welsh word inside an English sentence gives nonsense.
- A lookup on the finished text could change the person's data. If a region in
  their file is called "Total", it must not be translated along with the
  table's own "Total".

On 22 December 2026 the engine had about 70 calls that write a sentence, 30
that write a notice, 150 table titles and 400 error messages, plus column
headings and chart descriptions.

## Proposal

1. **The engine says its text through one function.**

   ```python
   res.sentence(say("Survival differed between the groups of {name}, {test}. Median survival times: {medians}.", name=…, test=…, medians=…))
   ```

   `say` returns a string, so tests, the checks against R, the assistant and
   the exports carry on as they are. It also remembers its template and
   values. Each outcome of an `if` becomes its own whole sentence.

2. **Results are kept as template and values, with the English beside them.**
   A project saved in Welsh opens in English for a colleague who works in
   English. Results saved before this change have only the English, and show
   it.

3. **The engine puts the words in, for the screen and for every export.** The
   interface sends the language with each request. Word, PDF, slides and the
   web page are written by the engine, so doing it there means one set of
   rules, and a report that matches the screen. The translations sit in
   `engine/tally_engine/words/cy.json`, keyed by the English like the
   interface's, with a script that lists new text.

4. **Data is never looked up.** Only text that went through `say` is
   translated. Variable names, labels and values pass through as they are.

5. **Anything missing stays in English**, a whole sentence at a time, and is
   marked as English for screen readers.

## A draft is not good enough here

A clumsy button is a nuisance. A clumsy result can state the wrong finding:
"did not differ significantly" is easy to turn into "were the same". Welsh
results should stay off until someone fluent in Welsh and statistics has read
them, one family of analyses at a time. Until then results stay in English,
even with the interface in Welsh.

## Order of work

1. `say`, the language on requests, and the fixed words of tables: titles,
   headings, "Total", "Mean".
2. Sentences and notices for the everyday analyses: frequencies, crosstabs, t
   tests, one-way ANOVA and correlations.
3. The other families, one pull request each.
4. Chart descriptions and headlines.
5. Error messages.

The first step changes no result. A test can hold that: the English from `say`
must equal the text written today.
