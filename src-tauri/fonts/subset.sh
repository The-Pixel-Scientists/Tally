#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Makes the cut-down Noto fallback fonts in this folder (see README.md).
# Needs fontTools (pip install fonttools) and the google/fonts files:
#   ./subset.sh NotoSans[wdth,wght].ttf NotoSans-Italic[wdth,wght].ttf NotoSansMath-Regular.ttf
set -euo pipefail
# A fixed date in the fonts' head table, so the same input gives the same bytes.
export SOURCE_DATE_EPOCH=0
here=$(cd "$(dirname "$0")" && pwd)
sans="U+0000-024F,U+0250-02FF,U+0300-036F,U+0370-03FF,U+0400-04FF,U+1E00-1EFF,U+2000-206F,U+20A0-20CF,U+2100-214F,U+2190-21FF,U+2200-22FF"
math="U+2190-21FF,U+2200-22FF,U+2300-23FF,U+25A0-25FF,U+27C0-27EF,U+27F0-27FF,U+2980-29FF,U+2A00-2AFF"
keep=(--layout-features='*' --name-IDs='*' --name-languages='*' --notdef-outline)
tmp=$(mktemp --suffix=.ttf)
trap 'rm -f "$tmp"' EXIT
python3 -m fontTools.varLib.instancer "$1" wdth=100 -o "$tmp" -q
python3 -m fontTools.subset "$tmp" --unicodes="$sans" "${keep[@]}" --output-file="$here/NotoSans.ttf"
python3 -m fontTools.varLib.instancer "$2" wdth=100 -o "$tmp" -q
python3 -m fontTools.subset "$tmp" --unicodes="$sans" "${keep[@]}" --output-file="$here/NotoSans-Italic.ttf"
python3 -m fontTools.subset "$3" --unicodes="$math" "${keep[@]}" --output-file="$here/NotoSansMath.ttf"
