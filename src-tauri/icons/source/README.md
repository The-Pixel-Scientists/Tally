# Tally's icon

The mark is a gate of four tally strokes cut to the shape of a histogram,
struck through by a trend line in Tally's first chart series blue. It reads as
a count at a glance and as a chart on a second look.

Copyright 2026 Aaron Ions Gardner. The drawings and the files made from them
are under the repository's licence.

## Drawings

| File | Used for |
| --- | --- |
| `tally-icon.svg` | macOS, on Apple's icon grid, 64 px and up |
| `tally-icon-full.svg` | Windows and Linux, 48 px and up, with less margin |
| `tally-icon-small.svg` | Every platform at 16 to 32 px: three heavier strokes, full bleed |

Colours: ink `#17181b`, paper `#f7f7f5`, blue `#338ced`.

## Making the icon files

The files one folder up (`32x32.png`, `128x128.png`, `128x128@2x.png`,
`icon.png`, `icon.ico`, `icon.icns`) are made from these drawings. After
changing a drawing, from this folder:

```sh
node render.cjs   # needs Playwright and its Chromium
python pack.py    # needs Pillow
```

`render.cjs` writes PNGs to `build/`, which git ignores. Don't use
`tauri icon` for this: it makes every size from one drawing, so the small
sizes lose the simplified version.
