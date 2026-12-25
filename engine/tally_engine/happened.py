"""Which of two answers is the one a question is about: Died and not
Survived, Cancer and not No cancer. By the alphabet it would be whichever
comes last, and a result would be told the wrong way round."""

from __future__ import annotations

import re

_NOT = re.compile(r"(no|not|non|never|none|without|negative|absent|false|normal|healthy|well|controls?|still|awaiting|pending)\b", re.I)
_UN = re.compile(r"(un|non|not|no|in)\W?", re.I)
_NONE = re.compile(r"(no|never|none|without|negative|normal|healthy)\b", re.I)
_NO_ANSWER = re.compile(r"no (answer|reply|response|opinion|idea|data|comment|information|one)\b|non(e of|e given| binary)", re.I)
GIVEN = re.compile(r"\b(controls?|cont|ctrl|ctl|placebo|sham|usual (care|practice)|standard( care)?|wait(ing)? ?list|comparison|untreated|nothing|as usual)\b", re.I)
_UNANSWERED = re.compile(r"\b(refus\w*|declin\w*|no (reply|answer|response|contact)|non ?respon\w*|unanswered|bounced|unreturned|missing)\b", re.I)
_NOT_YET = re.compile(r"\b(no|not|non|never|none|false|alive|surviv\w*|censor\w*|still|current(ly)?|active|open|ongoing|on going|pending|retain\w*|stay\w*|remain\w*|working|running|employed|"
                      r"in (progress|post|work|remission|use)|unsold|unresolved|(event|disease|relapse) free|healthy|well)\b", re.I)
_IT_HAS = re.compile(r"\b(event|happened|died|dead|death|deceased|left|leavers?|churn\w*|cancel\w*|closed|resolved|relaps\w*|recur\w*|fail\w*|resign\w*|quit|lost|convert\w*|complet\w*|finish\w*|return\w*|"
                     r"default\w*|broken|broke|expired|dropped|progress(ed|ion)|readmi\w*|sold|withdr\w*|lapsed|exited|gone|ended|terminated|dismissed|former|past)\b", re.I)
_THE_OTHER_WAY = re.compile(r"(^|[^a-z])(censored|survived|surviving|alive|active|retained|still .*|in (post|work|remission|use))\W*$", re.I)
_WENT_WELL = re.compile(r"\b(pass\w*|succe\w*|won|win|correct|met|achieved|qualified)\b", re.I)
_YES, _NO = ("1", "1.0", "yes", "y", "true", "t", "✓", "✔", "✅", "☑", "√"), ("0", "0.0", "no", "n", "false", "f", "✗", "✘", "❌", "☒", "×")


def _said(answers: list) -> list[str]:
    return [re.sub(r"[_\-‐–]+", " ", str(a)).strip().casefold() for a in answers]


def _the_other(which: list[bool]) -> int | None:
    return which.index(False) if len(which) == 2 and sum(which) == 1 else None


def yes_of(answers: list) -> int | None:
    """Cancer of Cancer and No cancer, and Treated of Treated and Untreated;
    None where neither answer denies the other."""
    said = _said(answers)
    if len(said) != 2:
        return None
    for i in (0, 1):
        if (short := _UN.match(said[1 - i])) and said[1 - i][short.end():].strip()[:5] == said[i][:5] and len(said[i]) > 2:
            return i
    return _the_other([bool(_NOT.match(a)) for a in said])


def control_of(answers: list) -> int | None:
    """The group the rest are measured against: the placebo of three
    treatments, Never of Never, Former and Current. None where none stands
    out, and the first is as good as any."""
    if len(answers) == 2 and (yes := yes_of(answers)) is not None:
        return 1 - yes
    said = _said(answers)
    plainly = [i for i, a in enumerate(said) if GIVEN.search(a) or _NONE.match(a) and not _NO_ANSWER.match(a)]
    return plainly[0] if len(plainly) == 1 else None


def treated_of(answers: list) -> int | None:
    """The answer that is not the control, the placebo or the usual care."""
    by_words = yes_of(answers)
    return by_words if by_words is not None else _the_other([bool(GIVEN.search(a)) for a in _said(answers)])


def answered_of(answers: list) -> int | None:
    """The answer that says they did, beside one such as Refused."""
    by_words = yes_of(answers)
    return by_words if by_words is not None else _the_other([bool(_UNANSWERED.search(a)) for a in _said(answers)])


def told_of(answers: list) -> int | None:
    """The answer a table or a model of two is about: Cancer and not No
    cancer, Died and not Survived. Passed and Failed are left as they come,
    as either may be asked about."""
    by_words = yes_of(answers)
    return by_words if by_words is not None or any(_WENT_WELL.search(a) for a in _said(answers)) else happened_of("", answers)


def happened_of(name: str, answers: list) -> int | None:
    """Which of two answers says that it happened. Yes under Survived says
    that it did not. None where the words do not settle it."""
    said = _said(answers)
    if len(said) != 2:
        return None
    if all(a in _YES + _NO for a in said) and _the_other([a in _NO for a in said]) is not None:
        yes = _the_other([a in _NO for a in said])
        return 1 - yes if _THE_OTHER_WAY.search(name.replace("_", " ")) else yes
    not_yet = [bool(_NOT_YET.search(a)) for a in said]
    if sum(not_yet) == 1:
        return not_yet.index(False)
    has = [bool(_IT_HAS.search(a)) for a in said]
    return has.index(True) if sum(has) == 1 and not any(not_yet) else None
