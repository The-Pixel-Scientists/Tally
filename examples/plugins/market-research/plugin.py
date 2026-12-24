# SPDX-License-Identifier: AGPL-3.0-or-later
"""Three analyses market research asks for: TURF, MaxDiff and conjoint. Each
is in a module of its own; logit.py holds the model the last two share."""

from choices import conjoint
from best_worst import maxdiff
from reach import turf

__all__ = ["conjoint", "maxdiff", "turf"]
