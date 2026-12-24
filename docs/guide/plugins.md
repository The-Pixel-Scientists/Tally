# Use a plugin

A plugin adds analyses that somebody other than Tally's makers wrote. It comes as
one file, ending in `.tallyplugin`.

## Install one

1. Open the file as you would a data file: drop it on Tally, or use File > Open.
   You can also press Install a plugin in Preferences.
2. Tally shows who says they wrote it, its licence, and the analyses it adds.
   Press Install if you want them.
3. The first time, get Python for plugins under Preferences. It is a separate
   download from Tally's own releases, checked before it is installed.

The new analyses are in Expert, under "From plugins". Choose variables and press
Run, as for any other. There is no preview, because a plugin runs only when you
say so.

To take one away, press Remove beside it in Preferences. Results it gave stay in
your reports.

For TURF, MaxDiff and conjoint, see [Market research](market-research.md).

## What a plugin can see

It is given the variables you put in its boxes, for the cases in use. If a weight
is on and the analysis uses one, it is given each case's weight. If the file is
split, it is given the name of each group, such as "Region = North". It is given
nothing else in your file. It runs shut off from the rest of the computer: it has no
internet, cannot open files, and keeps nothing between runs.

## What Tally does not check

Tally does not know whether the person named wrote the plugin, or whether its
figures are right, and every result says so. Before you rely on one, compare it
with a source you trust.

A plugin's result is not in the scripts Tally exports, because the script would
have to run the plugin's code outside its sealed room. The script says where the
result was.

## Turning plugins off

An organisation can turn plugins off for everyone. The settings are in
[UPDATES.md](../../src-tauri/UPDATES.md#switching-plugins-off).

To write a plugin, see [Writing a plugin](../PLUGINS.md).

This page is licensed under [CC BY 4.0](../../LICENSE-docs), as is the rest of `docs/`.
