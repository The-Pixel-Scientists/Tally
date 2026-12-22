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
| NotoSans.ttf | Noto Sans, variable weight, cut down | OFL-1.1 | google/fonts `ofl/notosans/NotoSans[wdth,wght].ttf` |
| NotoSans-Italic.ttf | Noto Sans Italic, variable weight, cut down | OFL-1.1 | google/fonts `ofl/notosans/NotoSans-Italic[wdth,wght].ttf` |
| NotoSansMath.ttf | Noto Sans Math, cut down | OFL-1.1 | google/fonts `ofl/notosansmath/NotoSansMath-Regular.ttf` |

Atkinson Hyperlegible covers Latin only. Noto Sans and Noto Sans Math are
fallbacks for what it lacks: Greek letters (chi, eta, alpha, lambda),
Cyrillic, arrows and maths signs, in the text and in charts (found
22 Dec 2026, when a PDF drew them as empty boxes). `subset.sh` makes them
from the google/fonts files with fontTools: Noto Sans fixed at normal
width and cut to Latin, Greek, Cyrillic, punctuation, letterlike signs,
arrows and maths operators; Noto Sans Math cut to arrows, maths operators,
technical signs and shapes. Neither family declares a Reserved Font Name,
so the cut-down files keep their names.

Taken from the `main` branch of https://github.com/google/fonts, the
Atkinson files on 21 Dec 2026 and the Noto files on 22 Dec 2026. The
Atkinson files are unchanged apart from their names. Each family's licence
is next to it: OFL-AtkinsonHyperlegibleNext.txt,
OFL-AtkinsonHyperlegibleMono.txt, OFL-NotoSans.txt and
OFL-NotoSansMath.txt.

SHA-256, checked by `report::tests::fonts_are_the_ones_recorded`:

```
5a455d1cfa099b601ab70751bb9673e8fe1854dc4500c80e1a220d0d75e31745  AtkinsonHyperlegibleNext.ttf
ce9cffed32742ad2d9238c561a93220385e5934cdc02b8eb4097a50efa957dc6  AtkinsonHyperlegibleNext-Italic.ttf
5ce8b1698d1ded7dff2178c1a3ad159470085a58ea239e8b2cb88f4fb4a6f646  AtkinsonHyperlegibleMono.ttf
e18f523877530e4abe229df6a36d394326254da488a7f5abb9b7b5ea8f780cd4  AtkinsonHyperlegibleMono-Italic.ttf
c6de760bffe612af514b92ca31661590b0728b65cd2480beb3bf3569fd149471  NotoSans.ttf
6bb177f8871343bd662b121f1c845ca008b8f5b6127ada5230ac885f5b3d9be5  NotoSans-Italic.ttf
3995ddb0e3c704650c0374a6156554033f99f449386509e76a5ab9ad2b7c0bae  NotoSansMath.ttf
```

To update them, replace the files, update the hashes here and in
`src/report.rs`, and check the licence files still match.
