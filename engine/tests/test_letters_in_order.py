"""Letters that stand in an order only where the heading says what they are,
and a trace of something weighed."""
import pytest

from tally_engine import amounts, ratings


@pytest.mark.parametrize("asked, lowest_first", [
    ("Council tax band", ("A", "B", "C", "D", "E")), ("CTax_band", ("Band A", "Band B", "Band C", "Band D")), ("Social grade", ("DE", "C2", "C1", "AB")), ("SEG", ("E", "D", "C2", "C1", "B", "A")), ("Nutri-Score", ("E", "D", "C", "B", "A")),
])
def test_letters_under_a_heading_that_says_their_order(asked, lowest_first):
    found = ratings.grades(tuple(sorted(lowest_first)), asked)
    assert ratings.as_asked(found, asked).steps == lowest_first


@pytest.mark.parametrize("asked", ["Section", "Block", "Region", "Bay"])
def test_letters_under_any_other_heading_are_names(asked):
    assert ratings.grades(("A", "B", "C", "D", "E"), asked) is None and ratings.grades(("A", "B", "C1", "C2"), asked) is None


def test_a_trace_of_sugar():
    table, unit = amounts.read(["6.2g", "1.4g", "<0.5g", "trace", "9.9g"], "Sugars")
    assert unit == "g" and table["trace"] == 0.25 and amounts.a_guess("trace", "Sugars")
    table, _ = amounts.as_written(["6.2 hours", "1.4 hours", "2 hours", "trace"], "Time taken")
    assert "trace" not in table
