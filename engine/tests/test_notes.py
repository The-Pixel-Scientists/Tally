# SPDX-License-Identifier: AGPL-3.0-or-later
"""Notes written in the Report's editor (#93): the Markdown subset read the
same way as the page reads it, and drawn into every export."""

from tally_engine.notes import inline, note_blocks, note_html, plain_lines


def test_a_note_reads_as_the_page_reads_it():
    assert note_blocks("Men worry **less**, *a little*.\n\n- North\n- South [map](https://example.org)\n\n1. first\n2. second") == [
        {"kind": "p", "spans": [{"text": "Men worry "}, {"text": "less", "bold": True}, {"text": ", "}, {"text": "a little", "italic": True}, {"text": "."}]},
        {"kind": "ul", "items": [[{"text": "North"}], [{"text": "South "}, {"text": "map", "href": "https://example.org"}]]},
        {"kind": "ol", "items": [[{"text": "first"}], [{"text": "second"}]]},
    ]
    assert note_blocks("First line\nsecond line") == [{"kind": "p", "spans": [{"text": "First line"}, {"text": "", "br": True}, {"text": "second line"}]}]
    assert inline("2 \\* 3 = 6 and snake_case_name") == [{"text": "2 * 3 = 6 and snake_case_name"}]
    assert inline("[click](javascript:alert(1))") == [{"text": "click"}, {"text": ")"}]
    assert plain_lines("**Bold** words\n\n- one\n- two\n\n1. a") == ["Bold words", "• one", "• two", "1. a"]
    assert note_html("<b>x</b> **y**") == "<p>&lt;b&gt;x&lt;/b&gt; <strong>y</strong></p>"
