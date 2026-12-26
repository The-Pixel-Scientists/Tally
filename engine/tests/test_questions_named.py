# SPDX-License-Identifier: Apache-2.0
"""A question named in the middle of a sentence goes in quotation marks, its mark there or not."""
import pytest

from tally_engine.procedures import a_question
from tally_engine.textfiles import a_count


@pytest.mark.parametrize("said", ["How old are you?", "How stressed are you (1 to 10)", "On a scale of 1 to 10, how likely are you to recommend us", "Which of these do you use", "Do you smoke",
                                  "Please say how far you agree [The course was clear]", "I feel valued at work", "I’m paid fairly", "My manager listens to me", "The pace was right", "To what extent do you agree", "Thinking about your last visit"])
def test_a_question(said):
    assert a_question(said)


@pytest.mark.parametrize("said", ["Is in work", "What if score", "Hours of sleep", "Has the patient fallen", "When admitted", "Will to live", "Number who have the flu", "Weight (kg)",
                                  "The rest", "The number who came", "My total income", "Type I error rate", "People in the household", "I band"])
def test_a_name(said):
    assert not a_question(said)


@pytest.mark.parametrize("said,counts", [("Falls", True), ("No. of incidents", True), ("Staff actual", True), ("Readmissions", True), ("Staff", False), ("Errors in care worry me", False), ("Fruit spots", False)])
def test_things_counted_by_their_name(said, counts):
    assert a_count(said) is counts
