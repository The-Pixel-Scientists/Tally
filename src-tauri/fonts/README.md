# Fonts embedded in PDF reports

The shell builds these into the app and embeds them in every PDF report
(#96). Aaron chose the typeface on 21 Dec 2026. They are used for nothing
else: the app itself uses the system's fonts.

| File | Family | Licence | Source |
| --- | --- | --- | --- |
| AtkinsonHyperlegibleNext.ttf | Atkinson Hyperlegible Next, variable weight | OFL-1.1 | google/fonts `ofl/atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext[wght].ttf` |
| AtkinsonHyperlegibleNext-Italic.ttf | Atkinson Hyperlegible Next Italic, variable weight | OFL-1.1 | google/fonts `ofl/atkinsonhyperlegiblenext/AtkinsonHyperlegibleNext-Italic[wght].ttf` |
| AtkinsonHyperlegibleMono.ttf | Atkinson Hyperlegible Mono, variable weight | OFL-1.1 | google/fonts `ofl/atkinsonhyperlegiblemono/AtkinsonHyperlegibleMono[wght].ttf` |
| AtkinsonHyperlegibleMono-Italic.ttf | Atkinson Hyperlegible Mono Italic, variable weight | OFL-1.1 | google/fonts `ofl/atkinsonhyperlegiblemono/AtkinsonHyperlegibleMono-Italic[wght].ttf` |

Taken from the `main` branch of https://github.com/google/fonts on
21 Dec 2026. The files are unchanged apart from their names; the font names
inside them are untouched. Each family's licence is next to it:
OFL-AtkinsonHyperlegibleNext.txt and OFL-AtkinsonHyperlegibleMono.txt.

SHA-256, checked by `report::tests::fonts_are_the_ones_recorded`:

```
5a455d1cfa099b601ab70751bb9673e8fe1854dc4500c80e1a220d0d75e31745  AtkinsonHyperlegibleNext.ttf
ce9cffed32742ad2d9238c561a93220385e5934cdc02b8eb4097a50efa957dc6  AtkinsonHyperlegibleNext-Italic.ttf
5ce8b1698d1ded7dff2178c1a3ad159470085a58ea239e8b2cb88f4fb4a6f646  AtkinsonHyperlegibleMono.ttf
e18f523877530e4abe229df6a36d394326254da488a7f5abb9b7b5ea8f780cd4  AtkinsonHyperlegibleMono-Italic.ttf
```

To update them, replace the files, update the hashes here and in
`src/report.rs`, and check the licence files still match.
