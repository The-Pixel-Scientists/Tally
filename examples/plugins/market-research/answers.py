# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading answers: which of them mean yes, and names set out in a sentence."""

from tally_plugin import Stop

YES = {"yes", "y", "true", "ticked", "checked", "selected", "chosen", "mentioned"}
UNSURE = {"don't know", "don’t know", "do not know", "dk", "not sure", "unsure", "refused", "prefer not to say", "not applicable", "n/a", "no answer"}
NO = {"no", "n", "false", "not ticked", "not checked", "unchecked", "not selected", "not chosen", "not mentioned"}


def said_yes(variable, counts="", box=""):
    """True for each case whose answer means yes, None where there is no
    answer. counts: the answers to take as yes, as somebody typed them."""
    here = {v for v in variable.values if v is not None}
    named = {v: {variable.label_of(v).strip().casefold(), code(v).casefold()} for v in here}
    asked = {part.strip().casefold() for part in counts.split(",") if part.strip()}
    if asked:
        yes = {v for v in here if named[v] & asked}
    else:
        yes = {v for v in here if named[v] & YES}
        no = {v for v in here if named[v] & NO}
        if not yes and here <= {0, 1}:
            yes = here & {1}
        elif not yes and not no and len(here) == 1 and not named[next(iter(here))] & UNSURE:
            yes = here                            # a tick, exported as one value and blanks
        elif here - yes - no and not (yes and len(here) == 2):
            raise Stop(f"{variable.label} has answers other than yes and no. {box}")
    return [None if v is None else v in yes for v in variable.values]


def only_ticks(variable, said):
    """Whether a blank can only mean "not ticked": every answer is the same
    yes, and none of the labels is a no. said: from said_yes."""
    return all(said[c] for c, v in enumerate(variable.values) if v is not None) and len({v for v in variable.values if v is not None}) <= 1 and not any(str(label).strip().casefold() in NO for label in variable.labels.values())


def code(value):
    """A value as somebody would type it: 4 for 4.0."""
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)


def listed(names):
    names = list(names)
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def counted(n, one, many=None):
    return f"{n:,} {one if n == 1 else many or one + 's'}"
