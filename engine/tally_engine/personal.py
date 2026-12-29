# SPDX-License-Identifier: Apache-2.0
"""What in a file says who people are: names, email addresses, phone, NHS and
National Insurance numbers, home addresses and the address of a computer. A
survey's download holds some of them without being asked, and they go along
with every copy that is sent to somebody.

A code can stand in place of each (codes): the same code for the same answer,
so cases of one person are still theirs, and nothing in the code to say whose
it is. The codes come from a key made by chance, kept with the change so that
a later download gets the same ones (later.py), and never saved in a project."""

from __future__ import annotations

import hashlib
import hmac
import re

LOOK = 200              # answers looked at, spread over all of them
MOST = 0.8              # of those that have to be written as one kind is
FEWEST = 3              # different answers, below which a column says who nobody is

_WHOSE = r"(?:patient|pupil|student|participant|employee|client|customer|member|respondent|applicant|staff|recipient|parent|guardian|carer|child|mother|father|tenant|volunteer|donor|resident|user|mum|dad|contact|your)(?:'?s)?"
_NAME = re.compile(rf"\b(?:(?:first|last|middle|full|given|family|maiden|preferred|christian|sur|fore)[ -]?names?|{_WHOSE} (?:first |last |full )?name)\b", re.I)
_NOT_A_PERSON = re.compile(r"\b(schools?|shops?|stores?|offices?|compan(y|ies)|business(es)?|organi[sz]ations?|venues?|sites?|practices?|gps?|hospitals?|suppliers?|branch(es)?|councils?|trusts?|charit(y|ies)|clubs?|hotels?|authors?|consent|agree\w*|happy|prefer to|best way|has an?|got an?|type|provider|model|make|bill|cost)\b", re.I)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
_PHONE_SAID = re.compile(r"\b(tele)?phones?\b|\bmobiles?\b|\btel\b|\bwhats ?app\b|\bcontact (no|num|number)\b", re.I)
_PHONE = re.compile(r"^\+?[\d\s()./-]{9,20}$")
_PHONE_UK = re.compile(r"^(?:\+44|0044)\s?\(?0?\)?\s?\d(?:[\s-]?\d){8,9}$|^\(?0[1-37]\d{1,4}\)?[\s-]\d{3,4}[\s-]?\d{3,4}$|^07\d{9}$")
_NHS_SAID = re.compile(r"\bnhs\b.{0,3}\b(no|num|number|id)\b", re.I)
_INSURANCE = re.compile(r"^[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\s?\d\d\s?\d\d\s?\d\d\s?[A-D]$", re.I)
_COMPUTER = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$|^[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7}$", re.I)
_ADDRESS_SAID = re.compile(r"\b((home|street|postal|full|mailing|contact|current|permanent)? ?address( line)?( ?1)?)\W*$", re.I)
_POSTCODE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}$", re.I)
_BORN = re.compile(r"\b(date of birth|birth ?dates?|birthdays?|d\.?o\.?b)\b", re.I)
_CODED = re.compile(r"^(?:[A-HJ-NP-Z][2-9]){4,}$")         # as codes writes them

LETTERS, FIGURES = "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789"         # without I, O, 0 and 1, which are read for one another


def said(v: dict) -> str:
    """A variable's label and name as words: RecipientLastName is Recipient Last Name, and IPAddress is IP Address."""
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", f"{v.get('label') or ''}\n{v['name']}".replace("_", " "))


def nhs_number(text: str) -> bool:
    """Whether ten figures are an NHS number: the last one checks the rest."""
    n = re.sub(r"[\s-]", "", text)
    if not re.fullmatch(r"\d{10}", n) or len(set(n)) == 1:
        return False
    left = 11 - sum(int(x) * (10 - i) for i, x in enumerate(n[:9])) % 11
    return left != 10 and left % 11 == int(n[9])


def kind(about: str, answers: list[str], cases: int = 0) -> tuple[str, bool] | None:
    """What a variable tells of who somebody is, and whether that alone would
    do. A postcode or a date of birth would not, but may beside the rest.
    about: its label and its name, a line each. answers: the different ones, in
    so many cases. Three phone numbers among 500 cases are those of offices."""
    some = answers[:: max(1, len(answers) // LOOK)]
    if len(some) < FEWEST or all(map(_CODED.match, some)):
        return None
    if len(answers) < 10 and cases > 2 * len(answers) and not _NAME.search(about):
        return None
    like = lambda test: sum(1 for a in some if test(a.strip())) >= MOST * len(some)
    if like(_EMAIL.match):
        return "email addresses", True
    if like(_INSURANCE.match):
        return "National Insurance numbers", True
    if (len(some) >= 10 or _NHS_SAID.search(about)) and like(nhs_number) or _NHS_SAID.search(about) and like(re.compile(r"^\d{3}[\s-]?\d{3}[\s-]?\d{4}$").match):
        return "NHS numbers", True
    if _NOT_A_PERSON.search(about):
        return None
    if like(_PHONE_UK.match) or _PHONE_SAID.search(about) and like(lambda a: _PHONE.match(a) and 9 <= sum(c.isdigit() for c in a) <= 15):
        return "phone numbers", True
    if re.search(r"\bip\b", about, re.I) and like(_COMPUTER.match):
        return "addresses of their computers", True
    if _NAME.search(about) and like(lambda a: not any(c.isdigit() for c in a) and any(c.isalpha() for c in a) and len(a) <= 60):
        return "names", True
    if any(_ADDRESS_SAID.search(line) for line in about.splitlines()) and like(lambda a: re.search(r"\d", a) and re.search(r"[a-z]{3}", a, re.I)):
        return "addresses", True
    if like(_POSTCODE.match):
        return "postcodes", False
    return None


# KoboToolbox and ODK write where each interview was held as _gps_latitude, which is somebody's door; Qualtrics has a guess, LocationLatitude.
_THE_DOOR = re.compile(r"\bgps\b.*\b(lat|lon|lng|long)(itude)?\b", re.I)
_ABOUT_WHERE = re.compile(r"\blocation (latitude|longitude)\b", re.I)


def place(about: str) -> tuple[str, bool] | None:
    """What a number tells of where somebody was, and whether that alone would do."""
    if _THE_DOOR.search(about):
        return "where they were, to the door", True
    return ("roughly where they were", False) if _ABOUT_WHERE.search(about) else None


def born(about: str) -> bool:
    return bool(_BORN.search(about)) and not _NOT_A_PERSON.search(about)


def codes(answers, key: str) -> dict:
    """A code for each different answer: K7Q2ZM and so on, from the answer and a key that is kept apart from it."""
    pairs = 4
    whole = {a: hmac.new(key.encode(), " ".join(str(a).split()).casefold().encode(), hashlib.sha256).digest() for a in answers}
    want = len(set(whole.values()))
    while True:
        made = {}
        for a, digest in whole.items():
            n, code = int.from_bytes(digest, "big"), ""
            for _ in range(pairs):
                n, x = divmod(n, len(LETTERS))
                n, y = divmod(n, len(FIGURES))
                code += LETTERS[x] + FIGURES[y]
            made[a] = code
        if len(set(made.values())) == want:             # two with one code: a pair more for all
            return made
        pairs += 1
