# SPDX-License-Identifier: Apache-2.0
"""What a file's variables are told to be as it opens."""

import numpy as np
import pandas as pd
import pytest

from tally_engine import datasets


@pytest.mark.parametrize("values, places", [
    ([5000.25, 12.5], 2),                           # was shown as 5000.2, as a fraction of a large number seems small
    ([31038478.83, 29795082.07], 2),
    ([51.507351, -0.127758], 6),                    # a map reference
    ([0.1 + 0.2, 0.5], 1),
    (np.array([3.3, 2.45], dtype="float32"), 2),    # as Stata keeps them
    ([1 / 3, 2.0], 3),
    ([0.0023104587, 0.0019745231], 5),
    ([1.0, 2.0], 0),
])
def test_numbers_are_shown_with_the_places_they_were_written_with(values, places):
    assert datasets.guess_decimals(pd.Series(values).astype("float64")) == places
