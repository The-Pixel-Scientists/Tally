# Getting started with Fairfold Tally

Tally runs statistics on your own computer. Your data stays on it: nothing is
sent anywhere unless you turn on an AI assistant and choose to let it read your
results.

This guide takes you from opening Tally to a finished report. Shortcuts are
written for Windows and Linux; on a Mac, use Cmd where it says Ctrl. If Tally is
not on your computer yet, start with [Installing Fairfold Tally](INSTALL.md).

Last updated 24 December 2026.

## The first time you open Tally

Tally asks how you would like to choose your analyses:

- **Basic** walks you from your question to the right test, a step at a time,
  and explains its choice.
- **Expert** lists all 84 analyses, with every setting in view.

You can change this at any time in Preferences (Ctrl+,).

## Open your data

Choose **Open a file…** (Ctrl+O), drop a file on the window, or paste a table
copied from a spreadsheet. Tally reads CSV and other text files, Excel,
OpenDocument, SPSS, jamovi, Stata, SAS, R, Parquet, JSON and SQLite, and Fairfold's
[warehouse snapshot](guide/fairfold-snapshot.md). Variable and value labels come
across from SPSS, jamovi and Stata files, and missing-value codes from SPSS and
jamovi.

A workbook with several sheets of data asks which to open. Where sheets have the
same headings, such as one for each month, the first choice is to open them
together, with a variable that says which sheet each case is from. Each sheet opens as a
file of its own, so open the workbook again for another.

Several files can be opened at once, by choosing them all or dropping them on the
window. Where they have the same headings, such as an export for each month,
Tally offers to **put them together** as one new file, with a variable that says
which file each case is from. Such files in one .zip can be opened together too. Files whose
answers are labelled in different ways, such as two waves of a survey, are better joined with **Add cases or variables from another file**, which lines
their answers up.

An R file (.rds, or .RData with several data frames to choose from) brings its
data frames. A factor's answers keep their order, and labels and missing codes
from the haven package come across. Tally never runs anything in the file.

An SQLite database (.sqlite, .db), as survey apps and field collection tools keep
their answers in, asks which of its tables to open. A saved query can be opened
as well. Tally reads the file and never writes to it.

A jamovi file (.omv) brings its data, with computed variables as they stood and
any filter still on. Its analyses stay behind, so run those again in Tally. If
the file has a weight, switch it on again under **Change**,
**Weights and filters**, **Weight cases**.

A CSV, a sheet or a pasted table does not say how it is meant to be read, so Tally
settles that from the whole file and tells you when there is something to know:

- **Dates** are read one way round for the whole column. If any date can only be
  American (12/25/2026), all of them are. If none settles it, the day comes
  first, and **Data check** offers to swap day and month.
- **No answer** is an empty cell, and NA or N/A among numbers, dates or words.
  “None” among words stays an answer, and NA among two-letter country codes
  stays Namibia.
- **A Qualtrics export** has two extra rows under its headings. The question
  wording becomes each variable's label, and neither row is read as a case.
- **A title above the headings**, as in many published spreadsheets, is left
  out, and Tally says which row it took the headings from.
- **Numbers with more than about 15 digits**, such as some IDs, are kept as text
  so that no two of them become the same.
- **A Total row**, at the foot or under each group, is left out when it says it
  is one and adds up. So is a line of notes under the table. Tally says which
  rows it left out.
- **A cell merged down the sheet** counts for every row it covers.
- **Two rows of headings**, as SurveyMonkey writes them, are put together: the
  question, then its answer. The second row is not counted as a person.
- **Several tables on one sheet or in one text file**, one under another as Zoom
  and Teams write attendance, or side by side, are offered to choose from. A line
  about the meeting above the table is left out, and Tally says so.
- **A pivot table** has each group's total above its parts. The data check takes
  those rows out in one press and gives each part its group.
- **Published statistics** open as they are downloaded, among them those of the
  Office for National Statistics, the World Bank, Nomis, Eurostat and the Met
  Office. A mark beside a figure (9.9 e,
  110.3*) is left out, and one in place of a figure ([c], :) counts as missing.
  Tally says so. Columns lined up with spaces are read too.
- **A column for each year**, quarter, month, day or time of day is right for
  comparing two of them. For a chart over time, the Data check makes a row for each
  in one press. Rotas, registers and smart meter readings come this way.
- **A comma for the decimal point** (61,4) is read as one where semicolons part the
  columns, as Excel writes files in much of Europe.
- **A date in parts**, with the year in one column and the month (and perhaps the
  day) in others, is pointed out by the data check, and by the guide when you ask
  for a series over time. One press makes one date of them. **Change**, **Date
  from its parts** does the same for columns you choose. A date and the time of
  day beside it, as loggers write them, are put together the same way.
- **Years that run across two**, written 202122, are labelled 2021/22 and kept in
  order. A column headed Month or Period that holds 202203 is read as March 2022.

To try Tally before using your own data, choose **Try the sample survey**. It is
600 made-up respondents to a clinic survey, with labels on every question.

To type your own answers in, from paper forms for example, choose **Start an empty
file**. [Type or paste your data](#type-or-paste-your-data) says how.

If a file looks too large for the memory on your computer, Tally says so before
reading it, and you choose whether to go ahead.

## The Data workspace (Ctrl+1)

- **Cases** shows the data. Type into a cell to change it. Click a column's
  heading, or press Alt+Up or Alt+Down in it, to sort the view.
- **Variables** lists every variable. Choose one to change its name, label,
  measure (nominal, ordinal or scale), value labels and missing-value codes.
  To describe several at once, tick them (Shift takes a run): **Use the labels
  of…** copies one variable's labels and missing codes to the rest, and
  **Describe them…** sets what you choose and leaves the rest alone.
- With a long list, tick those that belong together and choose **Put in a
  folder…** (Expert). Folders close, and wherever you choose variables their name
  adds all that is in them. The data itself stays as it is.
- **Data check** lists what is worth a look before you analyse, such as codes
  that look like missing values or a variable read as text. It knows the names
  large surveys give their weights, strata and clusters, and says so when they
  are not in use. Where one safe change would fix it, the check offers it as a
  button. Dates with a word among them, such as “On loan” where a book has not
  come back, are read as dates, and a second variable keeps the words.
- **Before you send a file to anyone**, the data check names the variables that say
  who people are, such as names, email addresses, phone numbers and NHS numbers.
  One press puts a code in place of each, the same code for the same answer, so
  that a person's cases still go together.
- **Steps** lists every change you have made to the file. Undo the newest, or
  go back to before any step. Gone back too far? **Redo** brings the changes
  back, until you change something else.

### Count and compare by month

A date has nearly as many answers as cases. To count or compare by when things
happened, choose **Change**, **Values**, **Group dates**, and say by year, quarter,
month, week, day of the week or hour. The groups keep their order and have their
names, such as Mar 2025, and a month with nobody in it stays on the list. In Basic,
choose the date itself, and Tally offers to group it. It then counts how many there
were each month, and says so when the first or last month is only part of one.

### One answer out of several

Where an outcome is Attended, Did not attend or Cancelled, and the question is who
did not attend, choose the outcome as it is. Before the test Tally offers a button
for each answer, and one press makes that answer a yes or a no to compare.

### How far each one got

Where the answers are stages, such as Applied, Shortlisted, Interviewed and Appointed,
whoever was appointed was shortlisted first. Tally offers to count everybody who got to
a stage or past it, a yes or a no, so that the groups can be compared at each.

### Who is in date

A training matrix or a list of memberships has the day each one runs out. Choose those
dates to describe, by team if you like, and Tally offers to work out which are in date
today, for all of them at once. Where some have no date, you choose whether that is a no
or is left out.

With one date, such as when each MOT is due or each contract ends, it also offers to see
which run out in the next three months. In a register of contracts, what they cost a year
is added up with the ones that have ended left out, if you say so.

Where the date is when something was last done, such as a service, a DBS check or a
donor's last gift, Tally offers to see which were in the last twelve months, or three
years, and then lists the ones that are due again. The same is under Change, Dates and
times, as What is in date, or was done lately.

### Stock to order again, and anything else with a limit

Where what is in stock stands beside its reorder level, or a speed beside the limit on
that road, the averages of the two say little. Choose the stock, and Tally says how many
are at or below their level and makes that a yes or a no for each, to count, to compare
by supplier or to list on their own.

### Money owed, by how late it is

A list of unpaid invoices with the days each is overdue can be added up in bands: not
late yet, up to 30 days, 31 to 60 and so on. Choose the amount and press **Add it up by
how late it is**.

### What is overdue

A list of tasks, bills or loans has the day each is due and whether it is done. Choose
the due date, and Tally offers to work out which are overdue today: past the day, and
not marked complete, paid or returned.

### Which ones they are

After either of those, and wherever a variable is a yes or a no,
[List of cases](guide/describe.md#list-of-cases) puts the ones that say yes in the Report,
a line for each: the task, who has it and the day it was due, the most overdue first. It
says so when the list names people. Think who will read it before you share it.

### Sales or grants that may not happen

Where each amount has a probability beside it, adding them all up says more than will
come. Tally offers to take each by how likely it is, so that £10,000 at 50% counts as
£5,000.

### So many, at so much each

A list of orders with a quantity and a price for each has the money in two parts, and so
has a timesheet with an hourly rate or a stock list with a unit cost. Choose the price
and Tally offers to work out what each row comes to, and says what that is in all. For
income beside costs, it offers what was left.

### Scores where some criteria count for more

Bids and grant applications are often marked on several criteria, each with a weight.
Tally offers a weighted score, so that the average for each bidder is the weighted one.

### Meter readings and mileage

A meter only goes up, so its readings are not for adding together. Choose the reading,
and Tally offers to work out what was used between each one and the next, for each
building or meter by itself. A journey's mileage at the start and the end works the
same way: one press gives the distance driven.

### Cancelled bookings and refunded sales

The money of a booking that was cancelled is often still on its row. Where amounts are
added up and another column says Cancelled, Refunded or Declined, Tally says how much
of the total is theirs and offers to leave those rows out. They stay in the file.

### A percentage for each school or branch

The average of the percentages takes a school of 12 pupils for as much as one of 120.
Where the file says how many pupils there are, Tally gives both averages and offers to
count each school by its pupils. That is a weight, and you can take it off again under
**Change**.

### Pay where some work part time

A salary by gender is lower wherever more of the staff work part time, whatever their
rate of pay. Where the file has an FTE or contracted hours, Tally says what part-timers
and the rest are paid, and offers to work out what each would be paid full time.

### An amount that is on several rows

An order's total is often on every line of the order, and what a grant application asked
for is on a row for each person who marked it. Added up as it stands, it is counted once
a row. Tally says what the true total is and offers the figure once for each order or
application. The first row of each keeps it and the others are left empty.

### Totals by two things at once

For sales by month and product, or hours by team and month, choose the amount
under **Describe my data** and both groupings under **Separately for each group
of**. One goes down the side of the table and the other across the top, with the
totals at the ends, as in a spreadsheet's pivot table. Where one of them is a date,
Tally offers to group it by month first.

With a date alone and more than one year of it, Tally also offers to set one year
beside another, January beside January. The difference is worked out over the
months that both years have, so a year that is not over yet is held against the
same part of the last one.

A budget and what was spent of it, chosen together, are set side by side for each
department: what each comes to, the difference, and who went over and by how much.
With departments and months both, a table shows where it went over and under.

### How many there were at a time

With a row for each member, member of staff, case or tenancy, and the day each
began and ended, choose the two dates under **Describe my data**.
[How many at a time](guide/time-series.md#how-many-at-a-time) counts how many there
were at the end of each month, quarter or year, how many came and went, and the
yearly turnover. In Basic it is offered as soon as the file has two such dates.

### How long something took

Two dates, such as when a case was opened and when it was closed, hold a length of
time. Choose **Change**, **Variables**, **Time between two dates or times** to count it in
minutes, hours, days, weeks, months or years. Two times of day, such as Arrived
and Seen, give minutes where most are under an hour, and hours otherwise; someone
seen a little early is below 0. A case with no second date yet is counted as
far as the last date in the file, and a second variable says that it is not over.
In Basic, choose the dates themselves under **Time until something happens**, and
Tally offers to work it out.

Beside a date each was due, Tally offers how late each one was, and also **On time, yes
or no**, which gives the share that met the target. One that has not come yet is late once
that day has gone by, and is left out until then.

For time off, a hire or a stay, choose **The first and the last as well** under **Which
days**, so that somebody off on Monday alone was off for one day. **Weekdays only** leaves
out Saturdays and Sundays; it counts public holidays, as Tally does not know which they are
where you are. The data check offers this for dates such as First day off and Last day
off. In a log with a Volunteer or an Employee for each row, the time from Start to
Finish is called hours volunteered or hours worked, and is added up for each of them.

### Ages from dates of birth

Choose **Change**, **Variables**, **Age from a date of birth**. Ages are in whole
years, on the day in another date, such as the day of the visit, or on one day for
everybody. In Basic, choose the date of birth itself, and Tally offers to work the
ages out, then to cut them into bands where groups are wanted.

### Meters, postcodes and other codes

A meter reading only ever goes up. Choose it to describe or as a series, and Tally
offers how far it went from each reading to the next, which is what was used.

Nobody shares a postcode, an email address or a reference such as HR0123. Choose one
as what to compare by, and Tally offers its beginning: the postcode area (or the
district, where nearly all are in one area), the email provider, or the letters HR.
**Change**, **Variables**, **Groups from how a code begins** does the same.

Some amounts are written in codes of their own, and the data check offers to read them:

| Typed | Read as |
| --- | --- |
| £95 pn, £20 pp, £550 pcm | the amount, with "a night" or whatever it is in the label |
| 1155kJ / 276kcal, 5 miles (8 km) | one of the two, as both say the same amount |
| 6/12, 20/40 or CF, for how well an eye sees | logMAR, which can be averaged: 0 is 6/6, and more is worse |
| 9 to 1 and U at GCSE | the grade, with U as 0. X, for somebody who was not there, is missing |
| 7-6 in combined science | 6.5, halfway between the two grades |

[What Tally reads in a column](guide/what-tally-reads.md) lists the ways of writing amounts,
dates and gaps that it knows.

### Before and after, with a row for each time

To compare the same people at two times, a test wants one row for each person,
with a column for each time. Many files have a row for each person at each time
instead, and a column that says which. Under **Compare the same people at
different times**, choose what was measured and the column that says when. Tally
finds the column that says who each row is about, offers to make a column for
each time in a new file, and carries on there. When nothing in the file says who
is who, it offers to compare the times as groups of different people. **Compare
groups** warns when the same people are in more than one of the groups.

Where each person has many rows, such as every go in an experiment or every
visit by a patient, a test would take 24 people for hundreds and find
differences that are not there. **Compare groups** and **See whether things go
together** say so, and offer to average each person's rows first, in a new file.

### A table that is already counted up

Sometimes there are only totals: 1,000 visitors and 120 buyers for each version of
a page, or how many gave each answer in each region. Open the table as it is. The
data check says that each row stands for many cases, and one press lays it out so
that crosstabs and tests count the cases and not the rows. To do it yourself,
choose **Change**, **Combine and reshape files**, **Lay out a table of counts**.

### Months, waves and quarters in order

Words that come one after another keep that order in every table, chart and
series: Jan-25 and February 2025, 2025 Q1, Monday, Wave 10, Before and After.

### Remove a file, and bring it back

Press Delete on a file in the side column, or choose **Remove** from its menu.
Tally keeps it for a week with its results and its steps, under **Removed files**
below the list, where you can bring it back. To clear the data off your computer
at once, choose **Delete now** there. The file you first opened it from is not
touched.

### Find a value, a case or a variable

Press **Ctrl+F**, or choose **Find in the Data** from the Edit menu.

- In **Cases**, type a value, part of a text or part of a value's label. Enter
  goes to the next one and Shift+Enter to the one before. **Only in** keeps to
  the variable you are on. Type # and a number, such as #412, to go to that case.
- In **Variables**, the list is cut down to the variables whose name or label has
  what you type.

### Use only some of the cases

Right-click a heading and choose **Filter by this…**, or open **Change**, **Weights
and filters**, **Select cases**.

- Tick the answers whose cases you want. To leave a few out, press **Tick all** and
  take those off.
- For an amount, an age or a date, say where it starts, where it ends, or both.
- **And another condition** goes by a second variable as well. As you go, the dialog
  says how many cases are left.
- The others stay in the file. In the table they are grey, with their numbers struck
  through, and **Those in use first** puts them after the rest. Every result says which
  cases it used.
- Press the filter beside the file's name to change it, or its cross to use every case
  again.

If you would sooner write a formula, **Type a formula instead** is in the same place.

### Put answers together

**Change**, **Values**, **Put answers together** lists the answers to a question, with how
many gave each. Tick some, say what to call them and press **Put together**: Agree and
Strongly agree as Agree, or the smaller towns as Elsewhere. **Leave out** takes the ticked
ones out altogether. The rest stay as they are. Choose several questions with the same
answers and they are all done alike.

The grouped answers go in a new variable. If they still run in order, Tally still treats
them as in order.

### Answers that stand for no answer

**Change**, **Values**, **Mark values as missing** lists every answer the variables you
choose have, with how many gave each. Tick the ones that are no answer, such as 9 for
“Refused”. The data stays as it is, and those answers are left out of the results.

**Count values across variables** has the same list, for how many questions each person
gave one of the answers you tick.

### Cut a number into bands

**Change**, **Values**, **Cut into bands** makes bands such as age groups. Choose equal
numbers of cases, equal widths or your own cut points, and the dialog says what each band
would be and how many cases it would have before you make them.

You can name what a change makes in plain words. Age band becomes the variable Age_band,
and is called Age band in results.

### Work one thing out from others

**Change**, **Variables**, **Add, take away or divide** makes a new variable from ones you
have, a step at a time and from the top down: income, less costs, as a percentage of
income. A step can go by a number you type, such as a rate or 12 months. As you go, the
dialog says from what to what the answer runs. A case with one of the figures missing
has no answer.

If you would sooner write a formula, choose **Compute a variable**.

### Groups of your own

**Change**, **Variables**, **Make your own groups** puts cases in groups that you name,
by what you tick: customers under 25 in the North, or contracts that are both long and
dear. Each group has its conditions, chosen as above, with how many cases are like that.
The rest can be a group as well or be left out. The groups go in a new variable, so you
can count them, or compare them in **Analyse**.

A case that fits two groups goes in the first. One with no age is not put in “under 25”
or with the rest, as nobody knows which it is.

### Type or paste your data

After the last case and the last variable there is always an empty one, marked
with a plus. Type there and Tally adds it.

- **Tab** goes across and **Enter** goes down, back to the column you began in.
  Tab past the last variable, with nothing typed, starts the next case.
- The first thing typed in a new variable settles its kind: numbers, dates or
  words.
- **Double-click a heading** to name its variable, or press Shift+F2. Tab goes on
  to the next heading. Words such as “How often do you go out?” are made into a
  name, and kept as the label.
- Right-click a heading, or open **Variables**, to add value labels. After that
  you can type either the code or its label. In the labels, Enter goes on to the
  next one and Ctrl+Enter saves.
- **Paste** (Ctrl+V) puts a block copied from a spreadsheet in from the cell you
  are on. In an empty file, headings on its first row become the variables'
  names. One Undo takes the whole block back.
- While the cases are sorted there is no empty case or variable. Press the
  sorted heading until its arrow goes.

The **Download** menu saves the data itself, for SPSS, Excel, R, Python or
anything that reads CSV. It also makes a codebook, a description of the file
for whoever uses the data next: Word, Excel, a web page, or a PDF in the
desktop app. [The data itself](guide/reports.md#the-data-itself) and
[A codebook](guide/reports.md#a-codebook) say what is in each.

The **Change** menu holds the rest, under five headings: Variables, Values,
Cases, Weights and filters, and Combine and reshape files. There you can compute
a variable, put answers together, make your own groups, recode values, make a scale from several questions, cut into bands,
select or sort cases, weight cases (with a survey design if you have one), split
the output by group, add another file, summarise by group and restructure.
**Find anything** (Ctrl+K) opens any of them by its name. The menu can also
[use SPSS syntax](guide/from-spss.md#spss-syntax) that labels a data file.

Read the message after each change. It says what you may not expect:

- **Recode values** moves the value labels with their codes, and a missing code
  that is copied stays missing. The message names a rule that no case fitted,
  answers that no rule covered, and people with no answer that “else” took in.
- **Cut into bands**, **Standardise** and **Rank cases** go by the cases in use:
  the filter counts, and so does the weight. Under a survey weight, ranks still
  count cases.
- **Restructure** leaves missing codes missing in the new file.

### Making a scale from several questions

Choose **Change**, **Variables**, **Make a scale**, then the questions that ask about the same
thing in different words, such as eight on how satisfied people are.

- Put the questions worded the other way round in **Worded the other way
  round**. They are turned round for the score, and stay as they are in the
  file.
- The score is the mean answer, the total, or a number from 0 to 100. Choose 0
  to 100 when some questions run from 1 to 5 and others from 0 to 10.
- A person who skipped a few questions is scored on the rest. Say how many they
  must have answered, or leave it at half. A total is then their mean answer
  times the number of questions, so a skipped question does not count as 0.
- Read the message. It names any question that runs against the rest, which is
  usually one that should have been turned round.

Then run [Reliability analysis](guide/scales-and-structure.md#reliability-analysis)
on the same questions, to see whether they belong together.

### Marking a quiz

A quiz or a test often comes with its answer key as the first row, with KEY or Answers where a name would be. The data check finds it, as it would otherwise count as somebody's paper. Press **Mark the answers** and Tally adds whether each question was right and how many each person got right, keeps what they answered, and takes the key out. An answer left blank is marked wrong.

To see which questions were hardest, choose **Describe my data** and pick the new variables: one table and one chart give the share who got each right. **Check a set of questions** points out any question that those who did well on the rest got wrong, which is often a slip in the key.

### Questions where people choose all that apply

Microsoft Forms and Google Forms put everything one person chose in one cell,
such as “Email;Phone”. SurveyMonkey, Typeform and Qualtrics give each answer a
column that is blank where it was not chosen. The **Data check** finds both.
Press **Make a tick for each answer** there.

- Each answer becomes a variable: 1 for those who chose it, 0 for those who
  answered the question and did not. Together they are a set, ready for
  [Multiple response](guide/describe.md#multiple-response).
- Someone who left the whole question empty is missing in all of them, because
  the file does not say whether they saw it.
- Answers that only one person gave, usually typed under “Other”, go together as
  “Another answer”. To keep them apart, or to say what stands between the
  answers, choose **Change**, **Variables**, **Split several answers in one cell**.
- The columns they came from stay as they were.

KoboToolbox, REDCap and LimeSurvey give each answer a column that says yes or
no. The **Data check** offers to **Keep it together** as one question: columns of
0 and 1 stay as they are, and columns of words get a tick beside them.

The multiple response sets in an SPSS file come with it, and are offered as one
question too. A set that counts a word and not a number is left out.

### Questions where people put things in order

A ranking question gives a column for each thing, with 1 for the first choice. Choose **Describe my data** and pick them all. Tally sees that people put them in order, and gives the average place of each, how often it came first, and whether people agree on the order. Where people named only their top three, what they left out shares the places that were left.

### Sorting answers given in people's own words

Choose **Change**, **Values**, **Sort open-text answers**, then the question.
The data check points such questions out too, with a **Sort the answers** button.

- Make a category for each kind of answer. Tick answers and choose a category,
  or go down the list with the arrow keys and press the number beside it.
- Answers that differ only in capitals or spaces are one answer, sorted once
  for everyone who gave it. **Find** narrows the list to a word, and the box at
  the top of the list ticks all it shows.
- **One category** gives one variable, with a code for each category. **As many
  as fit** gives a variable for each category, and a set of them ready for
  [Multiple response](guide/describe.md#multiple-response).
- Answers not sorted yet count as missing, and Tally says how many cases they
  are. Percentages leave them out, so sort them all, or put the rest in a
  category such as “Other”, before you report.
- Nothing changes in the file until you save, and closing Tally before then
  loses the sorting, so it asks first. Come back to a sorting whenever
  you like: after a new wave is added, only answers not seen before are left to
  sort.

### Downloading your answers again later

Answers often keep coming in after you have started. Download them again, open
the new file, and Tally says which of your files it looks like. Choose **Bring
in what is new**, look over what will happen, then choose **Add**.

- Only the new cases are added, below the ones you have. What you did to the
  file is done to them too: ticks made, codes marked, answers sorted, scales and
  bands worked out. Codes and bands stay as they were, but for a rating nobody
  had given before: it takes its place on the scale, and Tally says that the
  answers are numbered again.
- If you have worded a question another way since, Tally sees that the people in
  both files gave it the same answers, and takes it as the question it was.
- If someone has gone back and changed an answer, the later one is used. A
  variable you typed values into stays as it is for the people already here, and
  so does anything made from it, or drawn at random. Tally says when that leaves
  a later answer out.
- Nothing is taken away. A case or a variable the new download does not have
  stays as it is.
- Tally says what it could not do for the new cases, such as a weight, which has
  to be worked out again.
- Your Report stays. Its results say the file has changed: choose **Run again**.
  Two groups you chose to compare stay the same two, whatever their numbers are,
  and a variable you have renamed since is still the one it was.
- **Undo** puts the file back.

Cases are matched by a time, an ID or anything else that differs for each
person, or by their order. The same people asked again are not taken for a later
download, because their answers differ.

### The same again next month

Open this month's file while last month's is in your list of files. Where the
questions are the same, Tally says so over the cases, and **Do the same here**
does the rest in one press:

- The changes you made to last month's file are made to this one: ticks, codes,
  bands, scores, labels, the filter and the weight. An answer has the same
  number in both, unless one that nobody gave last month belongs among the rest.
- The analyses in last month's Report run on this month's answers, with its
  headings and notes. Read the notes again, as they are about last month.
- Tally names what it could not do, such as a value you typed into a cell, or a
  weight that an analysis worked out.

**Undo** takes the changes back as one. To see what has moved between the two
months, choose **Put them together** instead.

### Adding another file, such as a new wave

Open both files, then choose **Change**, **Combine and reshape files**, **Add cases or variables from another
file**. The dialog says what will happen before it does.

**Its cases, below these** is for other people asked the same questions.

- Variables with the same name are lined up, and their answers are matched by
  their labels. If 1 is “Very good” in one file and “Very bad” in the other,
  the added codes are changed to the ones here. Words such as “Female” take the
  code that has that label.
- Where the same code has two labels, such as 3 for “Other” here and “Rather
  not say” there, Tally asks: the same answers in other words, different
  answers, or another question. Questions worded differently are listed, so you
  can keep one apart if it asks something else.
- A variable that cannot be lined up, such as numbers here and words there,
  comes in under a name of its own.
- A code that means no answer in one file and not in the other is mentioned,
  also when it changes what counts as an answer for the cases already here.
- What you did to this file is done to the added cases first: ticks, codes, bands
  and scores. Where the other file has been changed too, or its numbers mean
  something else, it is added as it is.
- **Telling the two apart** makes a variable, `wave`, that says which file each
  case came from. In Basic, the Analyse workspace then starts with **See what
  changed**. In Expert, choose **Change between waves**. Add a third wave to the same file and it joins the others.
  Where the names say when each wave was, such as October 2026, the earliest comes first whichever you opened first.

- Where the two files hold mostly the same people, told by a name, an email or a
  number of their own, Tally says so. **Put their answers side by side** then
  brings each person's second answers in beside the first, and the labels say
  which is which: “How sure are you? (before)” and “How sure are you? (after)”.
  Names match however they are typed, and Tally asks about any that are nearly the
  same, such as Billal Ford there and Bilal Ford here.
  In Basic, Analyse then starts with **See how each person changed**. In Expert,
  choose **Change for each person**. A third file, from three months later say,
  goes in beside them the same way, and each time is then held against the first,
  so you can see whether the change lasted. To see whether the people on the course
  changed more than those still waiting, give it the variable that says who is
  who under **Groups of people to compare**.

**Its variables, beside these** is for more about the same people. Where
the other file has hardly a question in common with this one and mostly the same
people, Tally turns to this by itself and finds what says who is who. Otherwise
choose it, such as a student number. It may have another name in the other file,
and be written another way: 001234 there is 1234 here. To bring in
questions both files have, give them an ending such as `_2`. Cases with no ID are
matched to nothing.

## The Analyse workspace (Ctrl+2)

In **Basic**, answer four steps: your question, the variables, a look at them,
and the test Tally suggests, with the reason it chose it.

In **Expert**, choose an analysis from the list, or press Ctrl+K and type its
name. Add variables to each slot, set the options, and choose **Run** (or press
Ctrl+Enter). On smaller files a preview updates as you go. Press Escape to stop
a long analysis.

Expert can keep an analysis's options as a **preset**, to use again on any file.
Mark one as the starting point and the analysis opens with it.

Seven that survey work often asks for:

- [Summary table](guide/describe.md#summary-table) describes everyone in one
  table, averages and percentages together, with a column for each group.
- [Question grid](guide/describe.md#question-grid) puts questions that share the
  same answers in one table and one chart.
- [Share saying yes](guide/describe.md#share-saying-yes) puts the yes or no checks of
  an audit or an inspection in one table, and says which come up to the standard
  you set, such as 90%.
- [Net score](guide/describe.md#net-score) gives the high answers less the low
  ones, such as a Net Promoter Score, with an interval and a test between groups.
- [Crosstabs](guide/describe.md#crosstabs) can put letters under each figure to
  say which groups it is higher than, as SPSS's custom tables do.
- [Tables](guide/describe.md#tables) puts a whole questionnaire down the side and
  several questions side by side across the top, such as region, gender and age,
  each with its base.
- [Change between waves](guide/describe.md#change-between-waves) says what moved
  since the last wave, and by more than chance would easily give.
- [Change for each person](guide/compare-groups.md#change-for-each-person) does
  the same where the same people answered twice, as before and after a course,
  and counts how many went up, stayed and went down. Give it groups, and it says
  whether one changed more than another.
- [Equivalence tests](guide/compare-groups.md) say whether two averages are close
  enough to count as the same, which finding no difference does not show.

Every analysis, with its boxes, options and how its figures are worked out,
is in [the guide to the analyses](guide/README.md).

## The Report workspace (Ctrl+3)

Every result starts with a plain sentence saying what was found, then its tables
and charts.

- Click a table's column heading to sort it. **Copy table** puts it on the
  clipboard ready to paste into Word or a spreadsheet.
- Under each chart, **Description and data** gives the chart in words and the
  figures behind it. Tab to a chart and use the arrow keys to read its values one
  by one.
- **Save chart** saves it as SVG or PNG.
- Add your own **headings** and **notes**, and move any item up or down, or with
  Alt+Up and Alt+Down.
- Where an answer calls for something, a button under it does it: **Reverse it
  and look again** for a question worded the other way round, **Make the score**
  for questions that hang together, **Save each case's cluster as a new
  variable**. The analysis runs again in its place, and Undo puts it back.
- When the file has changed since a result was run (another filter or weight, a
  recoded answer, corrected values), the result says what changed. **Run again**
  works it out again in its place, and **Run all again** does all of them. Undo
  puts the old results back.
- **Layout**, **Repeat from another file** runs another file's report on this file: the same analyses,
  headings and notes. If you have changed nothing here and they use something you made there, that is made here first.
- **Layout**, **Theme** puts your organisation's colours, type and logo on every download.
- **Download** gives the report as a Word document, a PDF (in the desktop app),
  slides, an Excel workbook, a web page, or a Python script that works every
  result out again from the data.
- **One file for each group**, in the same menu, makes the whole report again for
  each country, region or wave.

[Charts and reports](guide/reports.md) covers all of it.

## Save your work

**Save** (Ctrl+S) keeps the data, its steps and the report together as a Tally
project (.tally). **Save As** (Ctrl+Shift+S) saves a copy somewhere new. If you
close Tally with unsaved changes, it asks first.

Open the project again and its Report and the list of its steps are as you left
them. The steps are kept as a record: undo starts afresh each time a project is
opened.

A report written in Quoin can take its numbers, tables and charts from the saved
project, and offers the new ones each time you save. See
[Figures that stay up to date in a document](guide/reports.md#figures-that-stay-up-to-date-in-a-document).

## When something goes wrong

Tally keeps its own copy of every file you open, with its Report, and updates it
as you go. So if Tally or the computer stops, open Tally again and carry on from
your last change. Only a project (.tally) needs saving by you.

- **The engine stops part way through an analysis.** Tally starts it again by
  itself, and that analysis is not done: run it once more.
- **The disk is full, or a folder may not be written to.** Tally says so, leaves
  the older copy as it was, and offers to save somewhere else.
- **Someone else has saved the project**, in a shared or synced folder. Tally
  asks before it saves over their work. Save yours under another name to keep
  both.
- **A project was moved or renamed.** Tally asks where to save rather than make
  a second one quietly.
- **A project was damaged**, by a disk or a sync that broke off. Tally opens
  what can still be read, tells you what is missing, and leaves the damaged one
  as it was. If the data itself cannot be read, look for an earlier copy in your
  backups or your cloud folder's version history.
- **The same file is open in two windows.** Each window catches up with the
  other when you come back to it.

## Make Tally fit you

In Preferences (Ctrl+,):

- **Appearance**: light, dark, or the same as your computer.
- **Reading**: a larger text size, a font for results and data (including a
  serif and a wide one), and whether results stay dark on light in the dark
  scheme.
- **Shortcuts**: after you click a button that has a shortcut, a quiet tip names
  it. Turn the tips off here.
- **Add-ons**: DuckDB, for very large files. It is only offered when a file
  would benefit.
- **AI assistant**: Tally has no AI built in. If you use an assistant that can
  connect to other apps, you can let it read your results and summaries, and
  separately let it make gentler changes to the data. Both are off unless you
  turn them on, and what the assistant reads goes to the company that runs it.

In a narrow or zoomed window, the side column folds behind a **Workspaces and
files** button.

## Keyboard shortcuts

| Keys | What they do |
|---|---|
| Ctrl+K | Find a workspace, analysis, variable or action |
| Ctrl+F | In Data, find a value, a label, a case or a variable |
| Ctrl+1, Ctrl+2, Ctrl+3 | Go to Data, Analyse or Report |
| Ctrl+O | Open a file |
| Ctrl+S, Ctrl+Shift+S | Save the project, or save it somewhere new |
| Ctrl+, | Open Preferences |
| ? | Show every shortcut, unless you are typing |
| Ctrl+/ | Show every shortcut |
| Ctrl+Enter | Run the analysis, or keep the note you are writing |
| Enter, in Find an analysis | Open the closest match |
| Up and Down, in the list of analyses | Move along it; Home and End go to its ends |
| Alt+Up, Alt+Down | Sort the cases by a column, or move a report item |

Everything in Tally can be done from the keyboard. With a screen reader, a
result is read out with what it found when its analysis has run, each row of
a table has a name, and a chart has a description and its data as a table.
If a button is not ready, press it and it says what it is waiting for.

---

This guide is licensed under [CC BY 4.0](../LICENSE-docs), as is the rest of `docs/`.
