# Charts and reports

Every analysis you run is kept in the **Report** (Ctrl+3, or ⌘3 on a Mac)
with its sentence, tables and charts. This page covers how to edit a chart,
arrange the Report into something you can hand over, and download it.

To follow along, open Tally, choose **Try the sample survey** on the Data
page, and run a few analyses. [A sample report](#a-sample-report) at the end
walks through one from start to finish.

## Charts

Each analysis draws the charts that suit its figures. A chart only shows
figures the engine has already worked out, so a chart and its table always
agree. To start from the picture instead, choose **Chart** in Analyse: say what
to show, what goes along the bottom and what the colours stand for. Under every
chart:

- **Description and data** opens the chart in words, as a screen reader
  reads it, and the chart as a table. Every download uses the same words as
  the picture's alternative text.
- **Copy chart** puts it on the clipboard as a picture, to paste into an email, a
  document or a slide.
- **Save chart** saves it as an SVG, which stays sharp at any size and opens
  in Inkscape or Illustrator, or as a PNG.

Copied or saved, a chart takes its title, its notes and its source with it. In a
Word file, slides or a PDF those are words of the document, to be edited there.

With the chart focused, the arrow keys walk through its marks and read out
each value.

### Editing a chart

**Edit chart** opens the chart editor. What it offers depends on the chart:

| Field | What it changes |
| --- | --- |
| Headline | A sentence above the chart that says what it shows. Tally suggests one; leave it empty for none. |
| Title | The chart's name, as the export names it. |
| Axis names | The names along the bottom and up the side. |
| Order | The order of bars or groups, moved one place at a time. **Back to the analysis's order** undoes it. |
| Stand out | Ticked bars keep their colour and the rest turn grey, to draw the eye to what matters. |
| Notes on the chart | A short note pinned to a bar or group. |
| Made for | The report page, a 16:9 slide (1920 by 1080 pixels), or a square social post (1080 by 1080). |

Edits are kept with the result. When you run the Report again on new data,
each edit follows its chart. An edit that no longer fits, such as a note on a
category that has gone, is listed in a notice under the chart rather than
lost without a word. **Undo all changes** puts the chart back as Tally drew
it.

## Arranging the Report

The Report keeps results in the order you ran them. To turn it into a
report:

- **Heading** and **Note** add your own headings and notes after the item
  you are reading. A heading starts a section: everything up to the next
  heading. A heading at the very top, above your first section, is
  the title of what you download.
- **Move** an item with its arrow buttons, or Alt+Up and Alt+Down. On a
  heading, Alt+Shift+Up and Alt+Shift+Down move the whole section.
- **Notes** take bold, italics, lists and links. **Quote a figure** in the
  note editor puts in a figure from a result's table. The figure stays
  linked to its result, so when the Report is run again on new data the
  note's figure changes with it.
- **Leave out** keeps an item in the Report but out of every download. The
  Report's header counts how many items are left out. A note can still quote
  a figure from a result that is left out.
- **Layout**, **Template** adds a starting layout at the end of the Report: a survey
  topline, a methods note or a short briefing. Each adds headings with a
  note in italics under each saying what goes there. Move your results
  under the headings and write over the notes. Tally does not write the
  findings for you.
- **Run again** appears on a result when what it was worked out from has changed
  since: the filter, the weight, or the values, labels or missing codes of a
  variable it uses. The result says which. A change to a variable it does not
  use leaves it as it is. The new result takes the old one's place and keeps
  your note, and **Undo** puts the old one back. **Run all again**, at the top of the Report, does every result that
  is out of date. A download made before that says so first.
- **Layout**, **Repeat from another file** runs another open file's analyses, headings and notes on
  this file, so a report made for one wave of a survey can be made again for
  the next. An item left out of that Report's downloads is left out here too.

## Themes

**Layout**, **Theme** chooses the colours, type and logo of every download. Fairfold is
the theme Tally ships with. To use your organisation's brand, choose **Add a
theme file**. [Report themes](../THEMES.md) describes the file and the
checks Tally makes, so that every reader can read the words and tell the
charts apart, in light and dark.

## Downloads

**Download** makes a file of everything in the Report that is not left out.
In the desktop app you choose where it is saved; in a browser it downloads.
It reads as your page does: made in Basic, each result opens with the answer in
everyday words, then the chart, then the figures. Made in Expert, it has the
finding as you would write it up, then the tables and charts.

| Download | What you get |
| --- | --- |
| Word document | Headings as headings, tables as real tables and charts as pictures with their descriptions as alternative text. Ready to edit. |
| PDF (desktop app) | Laid out to print or share, and tagged so a screen reader can follow it. Made by Typst inside Tally. A PDF is refused if a chart has no description. |
| Excel workbook | One sheet for each result, its tables as cells. |
| Slides | A 16:9 deck: a slide for each heading of your own, one for what each result found, and one for each chart and table, with short tables together, and long ones and long heat maps split. A chart has its headline as the title, and its description and data in the speaker notes. It uses nothing that only PowerPoint has, so it opens the same in Keynote, Google Slides and LibreOffice. |
| Web page | One file that opens in any browser. Charts and colours follow the reader's light or dark setting, and print in light. |
| Slide pictures | A zip of every chart as a 1920 by 1080 picture, numbered in the Report's order, with a text file of each picture's description to use as its alternative text. For a slide tool that does not open a deck. |
| Figures for Quoin | Every number, table and chart by name, without the data, for a document that keeps up with your results. See [below](#figures-that-stay-up-to-date-in-a-document). |
| Python script | A script that works every result out again from the data, using Tally's engine. **Python script with the engine** packs the two together to run anywhere. |

In the desktop app, **Open** beside "Saved" opens the file in the program you
use for that kind, such as Word.

### Figures that stay up to date in a document

If you write your report in [Quoin](https://github.com/The-Pixel-Scientists/Quoin),
there is nothing to copy across. Save your project in Tally, then in Quoin
choose **Data** and **From Tally**, and pick the numbers, tables and charts you
want. When the data changes:

1. In Tally, choose **Run again** on the results that say they are out of date.
2. Save the project.
3. Go back to Quoin. It lists the figures that have changed, old beside new,
   and changes them when you say so.

Give a result **Run again** rather than running it afresh from Analyse, which
makes a new result that your document knows nothing about.

To write with someone who should not have the data, choose **Download** and
then **Figures for Quoin**, and send them that file. Results you have left out
of the report are in neither. [Figures for a document](../FIGURES.md) describes
the file, and how to check a figure against its data.

### One file for each group

**Download**, then **One file for each group**, makes the whole Report again
for each country, region or wave, and saves a file for each. Choose the
variable, tick the groups, and choose the kind of file: Word, slides, web
pages, Excel, or PDF in the desktop app. The desktop app puts them in a new
folder where you choose; a browser downloads one zip. The open file and its
Report stay as they are.

- Every analysis is run again on the group's cases alone, within the cases
  you have selected, with the file's weight and design. A group counts as a
  part of the whole sample, so its standard errors are the ones a filter
  would give.
- An analysis a group cannot run, such as a comparison of the regions in a
  report on one region, is left out of that file. You are told which at the
  end. Results that came from plugins are left out too.
- Your headings and notes go into every file as you wrote them. Check that
  they are true of each group.
- A figure quoted in a note becomes the group's own, and a figure whose
  category nobody in the group chose is marked as no longer there.
- Chart headlines and chart notes you typed are left out, because they were
  written about everyone. Tally's own headline for the group takes their
  place.
- A variable can have up to 200 groups. You are told before you start if a
  group has fewer than 30 cases: its figures are uncertain, and its answers
  can point to a person. [Hide counts of fewer than](describe.md#method-notes),
  in Frequencies, Crosstabs and Tables, keeps small counts out of a table.

### The data itself

**Download** on the Data page saves the open file with every change you have
made to it: computed variables, recodes, labels and missing codes. The file
you first opened is never written over unless you choose its name and place.

| Download | What you get |
|---|---|
| SPSS file | Codes, with labels, measures, decimals and missing codes |
| Excel workbook | Codes, and a second sheet that says what they mean |
| Excel workbook with labels, CSV with labels | Labels in place of codes |
| CSV | Codes alone, for any program, with the time of day where a date has one |
| Parquet | Codes alone, for Python or R, with numbers and dates kept as they are |

- Every case is in the file, whatever filter is on. To send only some of them,
  use **Select cases** to delete the rest first, then undo that afterwards.
- A weight goes as an ordinary variable. SPSS does not switch it on by itself:
  choose **Weight Cases** there.
- SPSS holds less than Tally in a few places. It takes three missing codes for
  a variable, or a range and one more; it keeps no labels or missing codes on
  dates; and it refuses a few names, such as `to` and `by`. Tally fits what it
  can, writes the file, and says what changed.

### A codebook

The lower half of the same menu makes a description of the data, to send with
a file or keep beside it. It opens with a table of every variable: its name,
label, type and measure, how many cases have a value, how many are set as
missing or blank, and the codes that mean missing. Then each variable has its
own section, with its values, their labels, and the count and share of each.

- Counts are of every case in the file, with no weight and no filter, because
  a codebook describes the data and not an analysis of it. The share leaves
  out missing codes and blanks.
- A label nobody chose is listed with a count of 0, and a value with no label
  is listed without one, so gaps in the labelling show.
- A measure such as age has its lowest and highest value, mean and standard
  deviation in place of a list. A short rating with some of its points
  labelled has both.
- An answer people typed is listed only when at least five cases gave the
  same one, as with the names of regions. The rest are only counted, so that
  comments and names stay out. An answer you have given a label is always
  listed. Read the list for any typed variable before you share the file.
- A variable with more than 100 values that have no label lists only the
  labelled ones, and says how many it leaves out.
- The Excel workbook has two sheets, one of the variables and one of their
  values, ready to filter.

Word, the PDF and the web page take the Report's theme.

**Copy script** on a result copies the Python that works out that result
alone.

## A sample report

This builds a short survey topline from the sample survey. It takes about
five minutes. [sample-report.html](sample-report.html) is the web page it
makes; download it and open it in a browser to see it in light and dark.

1. On the Data page, choose **Try the sample survey**.
2. In Analyse, run **Frequencies** on the region and gender variables, and
   **Crosstabs** of transport by gender with its chart.
3. Go to the Report. Choose **Layout**, **Template**, then **Survey topline**. Four
   headings with notes appear at the end.
4. Move Frequencies under **Who took part**, and Crosstabs under **Main
   findings**. Alt+Up on a focused result moves it up one place.
5. On the crosstab's chart, choose **Edit chart**. Under **Stand out**, tick
   only "Car", and write a headline that says what the chart shows.
6. Write over the note under **Summary**. Choose **Quote a figure** to put
   in the share of people who travel by car, from the crosstab's table.
7. Choose **Download**, then **Web page**. Open the file, and switch your
   system between light and dark to see both.

To see the figures follow their results, choose **Make a copy** from the
sample survey's menu under Files, change something in the copy, such as
filtering out one region, and on the copy choose **Layout**, **Repeat from another file**, with the
original. The new Report has the same headings, notes and chart edits, with
figures from the changed data.
