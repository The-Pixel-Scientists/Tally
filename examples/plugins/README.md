# Example plugins

`gini/` is a whole plugin, written to be read: one analysis with a box, two
options, a weight, a table and a chart. [docs/PLUGINS.md](../../docs/PLUGINS.md)
explains each part. The engine's tests run it.

`market-research/` is a plugin to use: TURF, MaxDiff and conjoint. It is on each
release's page as `market-research.tallyplugin`. [Its guide](../../docs/guide/market-research.md)
says how to lay out a file for it. It holds more than one module, and uses NumPy.
