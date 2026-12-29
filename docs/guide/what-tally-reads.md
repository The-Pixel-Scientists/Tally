# What Tally reads in a column

A file typed by people holds `1h 20m`, `£1.2k` and `Fri 3 Jan` where a test
wants numbers and dates. Tally leaves the file as it came. **Data check** then
lists the columns it can read, shows an example of each, and one press reads
them. Where there are several, one button at the top makes them all, and one Undo
takes them all back. **Steps** takes back any of it too.

This page lists the ways of writing that Tally knows. The heading matters: `2-1`
is a score under Result and a range elsewhere, so give a column the name of what
it holds.

## Amounts

| Heading | Typed | Read as | In |
| --- | --- | --- | --- |
| Door to door | 1h 20m, 45 mins, 1/2 hr | 80, 45, 30 | minutes |
| Original Estimate | 2d 4h, 3h, 1w | 20, 3, 40 | working hours |
| Average handling time | 05:32, 06:04, 04:59 | 5.53, 6.07, 4.98 | minutes |
| Price | £1.2k, £950, £2.5m | 1200, 950, 2500000 | £ |
| Asking price | OIEO £250,000, £1.25m, Guide price £180,000 | 250000, 1250000, 180000 | £ |
| Energy bill | £60.34, £12.20 CR, £40.10 | 60.34, -12.2, 40.1 | £ |
| Unleaded | 149.9p, 151.2p, 147.5p | 149.9, 151.2, 147.5 | pence |
| Weight | 72 kg, 68.5kg, 80 kilos | 72, 68.5, 80 | kg |
| Birth weight | 7lb 3oz, 8lb, 6lb 12oz | 7.19, 8, 6.75 | pounds |
| Blood loss | 300ml, 150ml, 500ml, EBL 450, EBL 200 | 300, 150, 500, 450, 200 | ml |
| Guarantee | £400, £50 + rider, £1k, £150 | 400, 50, 1000, 150 | £ |
| Temperature | 36.4, 37.2, 99.1F, 35.9, 36.8 | 36.4, 37.2, 37.28, 35.9, 36.8 | °C |
| Days late | 27, on time, 12, 33 | 27, 0, 12, 33 | days |
| Weight (st lb) | 11-4, 9-0, 12-10 | 158, 126, 178 | pounds |
| Height | 5'11", 5'4", 6'0" | 71, 64, 72 | inches |
| Site area | 0.4ha, 450 sqm, 1.2 ha | 0.4, 0.045, 1.2 | ha |
| Download | 512MB, 1.2GB, 200MB | 512, 1200, 200 | MB |
| Upload speed | 596 Kbps, 1.2 Mbps, 20 Mbps, 3.4 Mbps | 0.6, 1.2, 20, 3.4 | Mbps |
| Distance | 2m, 2m4f, 2m 3½f, 1m7f | 16, 20, 19.5, 15 | furlongs |
| Beaten by | nk, hd, 1¼, 3½ | 0.3, 0.2, 1.25, 3.5 | lengths |
| Capacity | 500 kW, 1.2 MW, 3 MW | 0.5, 1.2, 3 | MW |
| Engine | 1.6L, 1998cc, 1.4L | 1.6, 2, 1.4 | l |
| Quality | 7, 8/10, 9, 6/10 | 7, 8, 9, 6 | out of 10 |
| Attended | 42/69 (61%), 30/60 (50%), 12/48 (25%) | 60.87, 50, 25 | % |
| Recall | 3/12, 6/12, 24/12 | 3, 6, 24 | months |
| Cups | 1 1/2, 3/4, 2, ½ | 1.5, 0.75, 2, 0.5 | |
| Odds | 5/2, Evens, 4/6, 10/1 | 2.5, 1, 0.67, 10 | to 1 |
| Shoe size | UK 7, UK 6.5, 9 | 7, 6.5, 9 | UK size |
| Date | c. 200 BC, AD 43-410, 50 BC-AD 50 | -200, 226.5, 0 | AD, with BC below 0 |
| Made | c.1860, 1780-1800, 19th C | 1860, 1790, 1850 | |

Units of one kind are put into the one most of the answers are in, and the label
says which. Where a heading names the unit, as `Yield (kg)` does, that is the one
used.

Some answers are read only as near as can be: `10-15` is 12.5, `about 20` is 20 and
`20+` is 20. Data check says how many there were.

## Dates

| Typed | Read as |
| --- | --- |
| 03/01/2025, 28/02/2025, 14/03/2025 | 3 January 2025 |
| 2025-01-03 09:30, 2025-02-28 14:00, 2025-03-14 10:15 | 3 January 2025 |
| 3 Jan 2025, 28 Feb 2025, 14 March 2025 | 3 January 2025 |
| w/c 06/01/2025, w/c 13/01/2025, w/c 20/01/2025 | 6 January 2025 |
| 28/09/1971 (54), 03/02/1960 (65), 14/12/1983 (41) | 28 September 1971 |
| 03JAN2025, 28FEB2025, 14MAR2025 | 3 January 2025 |
| Fri Jan 3 09:30:00 2025, Fri Feb 28 14:00:00 2025, Fri Mar 14 10:15:00 2025 | 3 January 2025 |

Where every day is 12 or less, nothing says whether 03/04 is in March or in April.
Tally reads the day first, and Data check offers to swap.

`25/12/19`, `25/12/20` and `25/12/21` may be Christmas Day in three years or three days in
December 2025. Tally leaves them as they are, and Data check has a button for each way of
reading them.

`Fri 3 Jan`, with no year, takes the year in which the third of January was a Friday.

## Two things in one answer

| Heading | Typed | Read as |
| --- | --- | --- |
| Blood pressure | 120/80, 135/85, 118/76 | systolic and diastolic |
| Battery | 34% → 80%, 20% → 55%, 8% → 100% | before and after |
| Apgar | 8/10, 7/9, 9/10, 6/8 | 1min and 5min |
| Size (L x W) | 30 x 40, 25 x 60, 32 x 41 | length and width |
| Height/Weight | 170cm/72kg, 182cm/95kg, 165cm/70kg | height in cm and weight in kg |
| Dose | 5 mg / 10 ml, 20 mg / 10 ml, 5 mg / 2 ml | mg and ml |

Each gets a variable of its own. So do a number and a word together: `41F` under
Age/Sex is an age and a sex, and `SW 4` under Wind is a direction and a speed.
Where some say `Yes (20)` and some `No`, the answer and the amount part too.

Three or more numbers part in the same way: `7/2/11` under K/D/A, and `E4V5M6` under GCS,
which has its total too.

A question that asks people to rank things comes from Microsoft Forms with the whole order in
one cell: `Lower prices;Longer hours;More classes;`. **Give each thing its place** makes a
variable for each that says where it came, and Question grid then gives the average place of
each, how often it came first and whether people agree.

One amount told twice, such as `10 miles (16 km)`, is one number, in the metric unit.

## Codes that look like numbers

A sample called `72E4`, section `3.10` beside section `3.1`, the code `01.12` and a phone
number that starts with `+44` are all numbers to a computer, and wrong ones. Tally keeps
them as they were typed.

## Numbers that stand for words

Where Gender holds 1 and 2, or Region holds 1 to 5, and nothing in the file says what each
means, Data check asks. Press **Say what they mean**, type the words, and tables and charts
use them from then on. The numbers stay in the file.

## What a workbook shows

Excel and LibreOffice may show `£12.50`, `68.4%` or `00123` where the cell holds 12.5, 0.684
or 123. Tally reads what they show: the £ goes in the label, the percentage is 68.4, and the
code keeps its noughts. Where only some cells of a column are shown as percentages, the
numbers are left as they are.

## A table you have copied

Copy a table from a spreadsheet, a web page, a report or an assistant's answer, and
press `Ctrl+V` (`⌘V` on a Mac) in Tally. It makes a file of it. The first row is the
headings. A table drawn with `|` bars is read too.

## Data typed in by hand

**Start an empty file** gives a sheet to type in, as a spreadsheet does. `Tab` goes across
and `Enter` goes down. Type the headings into the first row if that comes naturally: Tally
sees them, and one press makes them the names. A `Total` at the foot is pointed out, as it
would be counted as a case.

| Typed in a column of | Goes in as |
| --- | --- |
| numbers: 1,204, £5, 12%, 12,5 | 1204, 5, 12, 12.5 |
| numbers: 5 kg, where the heading says kg | 5 |
| numbers: =12+8 | 20 |
| numbers: n/a or a dash | nothing |
| dates: 5 May or 5/5 | 5 May of the year nearest to the other dates |

A word in a column of numbers stops there, and one press lets the column hold words.
There are no formulas in the cells: `=SUM(A1:A9)` is a table under Analyse, and
Change, Compute a variable works one variable out from others.

Data check names the cases it is telling of, such as `Case 12`. Press one to go to it.

## A sheet set out to be read

Titles, notes and totals round a table are left out, and two rows of headings are put
together: 2024 over Men and Women gives `2024: Men` and `2024: Women`, and Reading over
Aut, Spr and Sum gives `Reading: Aut`, whether the answers are figures or words.
Autumn, Spring and Summer are in the order of a school year. A region
merged over the rows of its reps is given to each of them. A line at the
foot that says how many there are, such as `Total members` and 14 under 14 rows, is not a
case either. Tally says what it left out under Data check, in the last item.

Nor are the lines other programs add for people to read: the `Percentage of total` under an
accounts program's totals, a web report's total with no word beside it, a survey form's
second heading that says what 0 and 10 mean, or `[note 1]` in a heading of official
statistics.

## Tables that are not cases

A table of correlations from a paper, or of the miles between towns, has the same names
down the side and along the top. Tally says so, and offers a new file with a row for each
pair, highest first. Stars, a dash on the diagonal, and `1. Trust` beside columns headed
1, 2 and 3 are all fine. A table that is not the same both ways, such as journeys from
one place to another, is left alone.

A plate reader's page, with rows A to H down the side and columns 1 to 12 along the top,
gets a row for each well: which it is, its row, its column and its reading. Plates of 24
and 384 wells are read too.

## One answer, typed several ways

`Tues` and `Tuesday`, `US` and `USA`, `M` and `Male`, `part-time` and `Part time`, or `1-2 yrs`
and `1 - 2 years` are one answer each, and Data check offers one spelling for them. Only where
both are in the column. England and the United Kingdom are left apart, and so are a boy and
a man.

`Year 7`, `Yr 7`, `Y7` and `7` in one column are one answer too, and so are `Castle` and
`Castle ward`, or `Tomato` and `Tomatoes` in a short list.

`Leds`, once, beside sixty of `Leeds` is likely to be a slip of the keyboard. Tally points it
out and asks, as only you can say whether it was.

## A question spread over several columns

A paper form where people tick one box is often typed up with a column for each box, and a
file made for a model has `region_north` and `region_south` of 0 and 1. Where nobody has
two of them and nearly everybody has one, Data check offers one variable that says which.
Where people could choose several, it makes a tick for each answer and keeps them together
for Multiple response.

A database or a laboratory may send a row for each thing it measured: `Patient`, `Test` and
`Result`, with Height, Weight and Smoker one under another. Tally offers a new file with a
row for each patient and a variable for each test. A unit in a column beside them goes into
the label.

KoboToolbox heads a column by the groups it is in, such as `household/water_source/well`. Tally's label for it is “Household water source [well]”. Typeform writes yes and no as 1 and 0: the data check offers to call them Yes and No, where the heading is a question that can be answered so.

What Qualtrics, LimeSurvey, Typeform, SurveyMonkey and KoboToolbox write down of each response by themselves, such as when it was sent and how long it took, stays in the file. **Every variable here** leaves it out, and says so, when you describe your data.

## A column for each month, quarter or week

Figures are often kept with a column for each time they were taken: `2022`, `2023`, `2024`, or
Mon to Sun in a rota. That is right for comparing one with another, and wrong for a chart over
time, which takes a row for each. Data check offers that as a new file and leaves yours as it
is. It reads headings that say what was measured as well as when, whichever comes first:
`Reading 1 Jan`, `Height wk4 (cm)`, `sales_2024` or `Q1: Gas`. Where there are several
measures, Gas and Electricity in each quarter, each keeps a column of its own. It takes at
least three times, as two are a before and an after. With `Week commencing` beside Mon to
Sun, each row is given its own date as well.

## A register

A register has a row for each person and a column for each day or session, or each morning and
afternoon (`05/01/2026 AM`, `Mon PM`), with P and A, a
tick and a cross, or a school's `/`, `L` and `N`. Data check offers how often each person came,
as a number and as a percentage, and says which marks it counted as there. Those can then be
compared between classes, or set beside anything else in the file. Once that is done, it
offers the same marks added up by the day: a new file with a row for each, how many were
there and out of how many, to see how the numbers go over time.

## No answer

N/A, n/k, a dash, a question mark, `#DIV/0!` and the like are gaps, as is a cell with
nothing in it. In a column of readings, so are the words that say why there is
none: Refused, DNA, Pending, Sample lost. So are the marks official statistics put for a
figure that is too small to show, such as `[c]`, `x` and `:`.

One value that keeps coming back, far from all the others, may be what a sensor or a form
puts where it has no reading: -127 among temperatures, or a blood pressure of 0. Data check
names it and offers to mark it as missing, and leaves that to you.

`None` may be no answer, or none of something. Under Downtime or Overtime it is 0,
and so it is beside 1, 2 and `lots` under Cakes left. `Never`, `once` and `twice` are 0, 1 and 2.

`<0.5` and `>200` are readings past what could be measured. Tally offers half of the
lower limit and the upper limit itself, and says how many there were.

"4+" or "4 or more" at the end of a short count (1, 2, 3, 4+) is read as 4 and
keeps its name in tables and charts, so an average is a little low.

Where a bank statement has money in and money out in a column each, Tally offers
one amount: what came in, less what went out.

Where one date says when something was due and another when it came, Tally offers how
late each one was. Early is below 0.

## What it does not do

- Nothing is exchanged. Where some amounts are in pounds and some in euros, a
  second variable says which, so that you can look at one currency at a time.
- A column that is mostly words stays as words.
- Numbers that begin with a nought, such as 007, are codes and are left alone.
