# SPDX-License-Identifier: Apache-2.0
"""The order that answers in words run in, lowest first: Strongly disagree
to Strongly agree, Never to Always, Under 18 to 65 or over.

Survey tools often export the words and not the codes, and the alphabet
puts Agree before Disagree. in_order() reads the order from the words
themselves, or gives None: it never guesses. Every answer has to be a step
of one and the same scale, and no two may be the same step.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, replace
from datetime import date
from functools import lru_cache

from .datasets import text_key
from .rates import how_long_ago, how_often
from .textfiles import two_dates, whole_year

MOST = 30               # different answers a scale in words may have
MOST_IN_TURN = 1200     # and as many months as anyone has

# Answers that stand beside a scale and not on it.
NO_ANSWER = re.compile(r"^(i )?(do not|don'?t|dont|didn'?t|did not) (know|remember|recall)|\bdk\b|\brefuse|^(not applicable|not relevant|does not apply|doesn'?t apply|n[/ ]?a|n\.a\.)\b|no answer|no response|no opinion|prefer not|rather not|^missing|not stated|not asked|^no ?data!?$|^(?:data[ _]?expired|consent[ _]?revoked)$|^invalid!?$|^(unknown|unspecified|undisclosed|not (known|recorded|given|provided|specified|disclosed|reported|available))$|"
                       r"^(i'?m |i am )?(not sure|unsure)|^(can'?t|cannot|could not|couldn'?t) (say|choose|decide|remember)|^(-+|\.+|\?+|null|nan|nil)$")


def no_answer(word) -> bool:
    """Whether a label says that there was no answer: Don't know, Refused."""
    return bool(NO_ANSWER.search(text_key(word)))


_ALLOWED = re.compile(r"^(approved|granted|permitted|accepted|allowed|consented|agreed)\b")


def none_among(words) -> set:
    """Those of these that are no answer. Refused is one beside Approved: it is what was decided, and nobody declined to say."""
    decided = any(_ALLOWED.match(text_key(w)) for w in words)
    return {w for w in words if no_answer(w) and not (decided and text_key(w).startswith("refused"))}


NEUTRAL = re.compile(r"^(neither|neutral|undecided|mixed|in between|unchanged|(about |much |roughly )?(the )?same|(about |stayed )?(the )?same|no (change|difference)|medium|moderate|average|middling)\b")

# "My child has not been bullied", beside Strongly agree and the rest: no answer to how much, though a question of its own might be asked of it.
HAS_NOT = re.compile(r"\b(not|never|haven'?t|hasn'?t|didn'?t|don'?t|doesn'?t|no longer) (ever |yet |currently )?(been|had|have|used?|needed|need|tried|visited|attended|attend|received|receive|experienced|raised|taken|applied|asked|seen|done|got)\b")

# How far along its pole an answer stands. The longer phrases are looked for first.
DEGREES = (
    (-6.0, r"not at all|not in the least|not remotely"),
    (-1.0, r"not very|not too|not particularly|not especially|not so|not really|not that|not much"),
    (-3.0, r"not"),
    (5.0, r"completely|totally|entirely|absolutely|wholly|fully|strongly|extremely|definitely|exceptionally"),
    (4.0, r"very much|very|highly|a great deal|a lot|greatly|much|far"),
    (2.5, r"mostly|generally|largely"),
    (2.0, r"fairly|quite a bit|quite|rather|moderately|reasonably|pretty"),
    (1.5, r"somewhat|partly|partially|to some extent"),
    (1.0, r"slightly|a little bit|a little|a bit|mildly|tend to|a tad"),
)
BARE = 3.0
# Words for the two ends of one thing. Any other word is its own upper end: Very proud, Not very proud.
PAIRS = {low: (high, -1) for low, high in (
    ("disagree", "agree"), ("dissatisfied", "satisfied"), ("unsatisfied", "satisfied"), ("unlikely", "likely"), ("improbable", "probable"), ("unimportant", "important"), ("unhappy", "happy"), ("sad", "happy"), ("unsafe", "safe"),
    ("difficult", "easy"), ("hard", "easy"), ("uninterested", "interested"), ("unhelpful", "helpful"), ("uncomfortable", "comfortable"), ("unclear", "clear"), ("unfamiliar", "familiar"), ("unwilling", "willing"),
    ("ineffective", "effective"), ("irrelevant", "relevant"), ("unfavourable", "favourable"), ("unfavorable", "favorable"), ("negative", "positive"), ("oppose", "support"), ("dislike", "like"),
    ("unacceptable", "acceptable"), ("inappropriate", "appropriate"), ("unfair", "fair"), ("unconcerned", "concerned"), ("worse", "better"), ("less", "more"), ("fewer", "more"), ("lower", "higher"), ("low", "high"),
    ("decreased", "increased"), ("decrease", "increase"), ("smaller", "larger"), ("weak", "strong"), ("poor", "good"), ("bad", "good"), ("pessimistic", "optimistic"), ("dissatisfactory", "satisfactory"),
)}
# Scales whose steps are words of their own, lowest first. Words on one line mean the same step.
SCALES = [[[text_key(w) for w in step.split("|")] for step in scale.split(";")] for scale in (
    "never|none of the time|not at all;almost never|hardly ever|very rarely|hardly any of the time;rarely|seldom|not very often|not often|infrequently|a little of the time;occasionally|once in a while|now and then;sometimes|some of the time;about half the time|half the time;fairly often|quite often;"
    "often|frequently|regularly|a good bit of the time;very often|very frequently;usually|most of the time|mostly;almost always|nearly always|almost all of the time;always|all of the time|all the time",
    "never|not at all;less than once a year|less than yearly;yearly|annually|once a year|every year;a few times a year|several times a year;quarterly|every quarter;less than once a month|less than monthly;monthly|once a month|every month;fortnightly|every two weeks|a few times a month|several times a month|two or three times a month;"
    "less than once a week|less than weekly;weekly|once a week|every week;two or three times a week|2-3 times a week|a few times a week|several times a week;most days|almost every day|nearly every day;daily|once a day|every day;several times a day|more than once a day|many times a day",
    "not at all;several days;more than half the days;nearly every day",
    "😡|😠|🤬|😫|😩|😭;😢|😞;🙁|☹|☹️|😟|😕;😐|😑;🙂|😊|☺|☺️;😀|😃|😄|😁|😍",
    "worst;terrible|awful|dreadful|horrible;extremely poor|extremely bad;very poor|very bad;poor|bad;below average;fair|average|ok|okay|acceptable|adequate|satisfactory|so-so|neither good nor bad|neither good nor poor|neutral;above average;good;very good|great|really good;excellent|outstanding|extremely good|exceptional|brilliant|amazing|fantastic;best",
    "hated it|hate it|hated|hate;didn't like it|did not like it|disliked it|dislike it|disliked;it was ok|it was okay|ok|okay|it was alright|neutral|indifferent;liked it|like it|liked;really liked it;loved it|love it|loved|love",
    "pd|progressive disease;sd|stable disease;pr|partial response;cr|complete response",
    "no pain|no pain at all|none;mild|mild pain;moderate|moderate pain;severe|severe pain;very severe|very severe pain;worst pain|worst|worst pain imaginable|worst possible pain|worst imaginable|worst possible|worst imaginable pain|extreme pain",
    "not at all|none|nothing|none at all;hardly any|very little|hardly at all;a little|slightly|a small amount|a little bit|not very much|not much|to a small extent;some|somewhat|to some extent;a moderate amount|moderately|to a moderate extent;a fair amount|quite a bit|quite a lot;"
    "a lot|very much|a great deal|a large amount|to a great extent|to a large extent;extremely|completely|to a very great extent|an extreme amount",
    "definitely not|no way|definitely no|no definitely not|definitely would not|definitely will not|definitely won't;probably not|probably no|no probably not|probably would not|probably will not|probably won't;might or might not|maybe|possibly|perhaps|not sure|unsure;probably|probably yes|yes probably|probably would|probably will;definitely|definitely yes|yes definitely|definitely would|definitely will",
    "no|no not at all|no not really|no never;partly|to some extent|somewhat|sometimes|maybe|in part|yes to some extent|yes somewhat|yes partly|yes sometimes|yes a little|yes a bit|yes some|yes slightly|yes in part|yes to a limited extent;"
    "yes|yes definitely|yes completely|yes always|yes fully|yes very much|yes a lot|yes very much so|yes to a great extent",
    "no|not at all|no not at all;not really|no not really;a little|a bit|somewhat|sort of|kind of|partly|to some extent|yes a little|yes somewhat;mostly|yes mostly;yes|very much so|very much|absolutely|definitely|completely|yes definitely|yes very much",
    "no;yes mild|yes slight|yes minor;yes moderate|yes medium;yes severe|yes serious|yes major",
    "no|not at all;a bit|a little|slightly;some|somewhat;quite a bit|quite a lot;a lot|very much",
    "none|none of them|none of it;hardly any|very few|almost none;a few|few|a little|a minority;some|some of them|some of it;half|about half|around half;most|most of them|most of it|a majority;nearly all|almost all;all|all of them|all of it|everyone",
    "none|nil|no|no risk;very low;low;medium|med|mod|moderate|average|middle|mid;high;very high;extreme|critical",
    "low|lower;lower middle|lower-middle;middle;upper middle|upper-middle;upper|high|higher",
    "bottom;middle;top",
    "none|nil|absent;minimal|very mild;mild|slight|minor;mild to moderate;moderate;moderate to severe;severe|major|serious;very severe|critical|extreme;life threatening|life-threatening;fatal|death",
    "none|nil|no harm;negligible|insignificant|trivial;minor|slight;moderate|medium|significant;major|serious;severe|critical;catastrophic|extreme|fatal",
    "rare|remote|very unlikely|highly unlikely;unlikely;possible|occasional;likely|probable;almost certain|very likely|highly likely|certain|frequent",
    "reject|rejected|decline;resubmit|revise and resubmit|reject and resubmit;major revisions|major revision|major corrections;minor revisions|minor revision|minor corrections;accept|accepted|accept as is|no corrections",
    "fail|failed|ungraded|unclassified|refer|u;pass|passed;merit|credit;distinction;distinction*|starred distinction|high distinction",
    "inadequate|special measures;requires improvement|satisfactory|ri;good;outstanding",
    "well below average|much worse than average|much lower than average|far below average|well below the average;below average|worse than average|lower than average|below the average;average|about average|about the same|around average|"
    "same as average|close to average|at the average;above average|better than average|higher than average|above the average;well above average|much better than average|much higher than average|far above average|well above the average",
    "well below|well below expected|pre-key stage;below|below expected|working below|working towards|working towards expected|towards|emerging|developing;expected|at expected|as expected|at|met|meeting|secure|working at;"
    "above|above expected|working above|exceeding|exceeded|greater depth|mastered;well above|well above expected",
    "unskilled;semi-skilled|semi skilled|partly skilled;skilled;highly skilled",
    "novice;advanced beginner;competent;proficient;expert",
    "not met;partly met|partially met|nearly met;met|fully met;exceeded",
    "none;partial|partly|in part;full|fully|complete",
    "complete beginner;beginner|novice;improver;elementary;pre-intermediate|pre intermediate|lower intermediate;intermediate;upper intermediate|upper-intermediate;advanced;expert|fluent|native|proficient|proficiency",
    "hnm|has not met;exs|has met",
    "young;semi-mature|semi mature|middle aged|middle-aged;early mature|early-mature;mature;over-mature|over mature|late mature;veteran|ancient;dead",
    "pre-key stage|pre key stage|pks|well below;below|working below;towards|working towards|working towards expected|working towards the expected standard|wts;at|working at|expected|expected standard|working at expected standard|working at the expected standard|met expected standard|exs;greater depth|working at greater depth|higher standard|working above|exceeding|gds",
    "beginning|beginner|entering;emerging;developing;secure|expected;exceeding|mastery|mastered|advanced",
    "not important|not at all important|unimportant;slightly important|a little important;quite important|fairly important|somewhat important|moderately important;important;very important;extremely important;essential|critical|vital",
    "unsatisfactory;satisfactory;good;very good;excellent|outstanding",
    "would not|wouldn't|will not|won't;might|may|might or might not|may or may not;would|will",
    "getting worse|got worse|worsening|declining;staying the same|stayed the same|stable|no change|unchanged|the same|same;getting better|got better|improving|improved",
    "critical;serious;fair|stable;good",
    "dead;dying|nearly dead;poor;fair;good;excellent",
    "near miss;no harm|none;low harm|low|minor harm;moderate harm|moderate;severe harm|severe|major harm;death|died|fatal",
)]

# How far each got: whoever was interviewed was shortlisted first.
STAGES = (
    "applied|application|application received|applicant|sifted out;longlisted|long-listed|long listed|longlist;shortlisted|short-listed|short listed|shortlist;invited to interview;"
    "interviewed|interview|first interview|1st interview;second interview|2nd interview|final interview;offered|offer|offer made|job offered|offered post;offer accepted|accepted|accepted offer;"
    "appointed|hired|started|started work|in post|recruited",
    "lead|enquiry|enquired|new lead|prospect;contacted;qualified|qualified lead;meeting|meeting held|demo|demo given|viewing|viewed;proposal|proposal sent|quoted|quote|quote sent;negotiation|negotiating|in negotiation;won|closed won|sold|signed|contract signed",
    "invited;registered|signed up|enrolled|booked;attended|started;completed|finished",
)

# What runs in an order that says nothing of when, and that nobody would average.
RANKS = [[[text_key(w) for w in step.split("|")] for step in rank.split(";")] for rank in (
    "red;amber|yellow|orange;green",
    "r;a;g",
    "↓|⬇|▼|↓↓;↘;→|↔|➡|⟷|=;↗;↑|⬆|▲|↑↑",
    "averse;minimal|minimalist;cautious;open;hungry|eager|seeking|seek",
    "calm|calm (glassy)|glassy;rippled|calm (rippled);smooth;slight;moderate|mod;rough;very rough;high;very high;phenomenal",
    "fog|very poor;poor;moderate|mod;good;very good|excellent",
    "light;medium-light|medium light|light-medium|light to medium;medium;medium-full|medium full|medium to full;full",
    "bone dry;dry;off-dry|off dry;medium dry|medium-dry;medium;medium sweet|medium-sweet;sweet;very sweet|luscious",
    "y;sm;em;m;om;v",
    "am|morning;pm|afternoon;eve|evening|evenings;night|nights",
    "bedbound|bed bound|bed-bound;hoist|hoisted;wheelchair|wc|w/c|wheelchair user|chairbound;frame|zimmer|zimmer frame|walking frame|rollator;crutches|two sticks|2 sticks;stick|one stick|1 stick|walking stick;independent|unaided|no aid|no aids|walks unaided",
    "too short|too small|too little|too few|too easy|too slow|too low|too cold|too quiet|too simple|too early|too light|too thin|not enough;about right|just right|right|the right amount;"
    "too long|too big|too large|too much|too many|too hard|too difficult|too fast|too high|too hot|too loud|too complicated|too late|too heavy|too thick",
    "basement|lower ground|lower ground floor;ground|ground floor|g;first|first floor|1st|1st floor;second|second floor|2nd|2nd floor;third|third floor|3rd|3rd floor;fourth|fourth floor|4th|4th floor;fifth|fifth floor|5th|5th floor;top|top floor|attic|loft",
    "uc|u;pg;12a|12;15;18;r18", "economy|standard;premium economy|economy plus;business|business class;first|first class",
    "low;normal|optimal;elevated|raised|borderline|borderline high;high|abnormal;very high",
    "mild;medium;hot;very hot|extra hot", "light;medium;dark;very dark|extra dark", "calm|still;breezy|light breeze|breeze;windy;very windy|gale|gales|stormy|storm", "egg|eggs;larva|larvae;pupa|pupae;adult|adults",
    # Flocks, herds, birds, fish and woods: how old each is, by name.
    "lamb|lambs;hogg|hoggs|hogget|hoggets|teg|tegs|ewe lamb|ewe lambs;shearling|shearlings|gimmer|gimmers|theave|theaves|two tooth;2 crop|2-crop|two crop|2 shear;3 crop|3-crop|three crop|3 shear;4 crop|4-crop|four crop|4 shear;"
    "5 crop|5-crop|five crop|5 shear;6 crop|6-crop|six crop;full mouth|full mouthed;broken mouth|broken mouthed|broken-mouthed|draft|cull|aged",
    "calf|calves;yearling|yearlings|stirk|stirks;heifer|heifers;cow|cows",
    "hatchling|hatchlings|nestling|nestlings|chick|chicks|pullus|pulli|pup|pups|cub|cubs;fledgling|fledglings;juvenile|juveniles|juv|yearling|yearlings;immature|subadult|subadults|sub-adult|sub-adults;adult|adults|ad",
    "egg|eggs;alevin;fry;parr;smolt;grilse;salmon|adult|adults",
    "seedling|seedlings;sapling|saplings;pole|poles|pole stage;mature|mature tree|mature trees;veteran|ancient",
    "nulliparous|nullip;primiparous|primip;multiparous|multip;grand multiparous|grand multip",
    # How many came at once, or how many times it was done.
    "empty|barren|none|not in lamb;single|singles;twin|twins;triplet|triplets;quad|quads|quadruplet|quadruplets;quin|quins|quintuplet|quintuplets",
    "solo;duo;trio;quartet;quintet;sextet",
    "first|1st;second|2nd|second or later|second or more;third|3rd|third or later|third or more;fourth|4th|fourth or later|fourth or more;fifth|5th|fifth or later|fifth or more;sixth|6th|sixth or later|sixth or more",
    # Under 11s to seniors.
    ";".join(f"u{k}|u{k}s|under {k}|under {k}s|under-{k}|under-{k}s" for k in range(5, 24)) + ";senior|seniors|open|open age|adult|adults;vet|vets|veteran|veterans|masters",
    "easy;moderate|medium;hard|difficult|challenging;severe|strenuous|very severe",
    "blue;rare;medium rare|medium-rare;medium;medium well|medium-well;well done|well-done",
    "n;nne;ne;ene;e;ese;se;sse;s;ssw;sw;wsw;w;wnw;nw;nnw",
    "commended|highly commended|honourable mention;bronze;silver;gold;platinum;diamond",
    "free;basic|starter;standard|plus;premium|pro|professional;enterprise",
    "freshman;sophomore;junior;senior",
    "trainee|apprentice|intern;junior|entry level|entry-level;mid|mid-level|mid level|middle|intermediate;senior;lead|principal;manager;director",
    "junior;mid|mid-level|mid level;senior;lead|team lead;principal|staff;head;director",
    "assistant;officer|associate;senior officer;manager|team manager;senior manager;head|head of department|head of service;director;chief executive",
    "routine|non-urgent|non urgent|not urgent;soon;urgent;emergency|immediate",
    "lower class;working class;lower middle class;middle class;upper middle class;upper class",
    "micro;small;medium|medium-sized|mid-sized;large;enterprise|very large",
    "very rare;rare|scarce|uncommon;occasional;frequent;common;abundant;dominant|very common|superabundant",
    "won't have|won't|would|would have;could have|could;should have|should;must have|must",
    "trivial|cosmetic|lowest;low;minor;normal|medium;major;high;critical|highest|urgent;blocker|immediate",
    "entry level|entry;level 1;level 2;level 3;level 4;level 5;level 6;level 7;level 8",
    "down|fell|falling;same|the same|no change|level|flat|unchanged|stable;up|rose|rising", "lost|loss|lose|defeat|l;drawn|draw|drew|tie|tied|d;won|win|victory|w",
    "under target|below target;on target|at target;over target|above target", "late;on time|on-time;early", "detractor|detractors;passive|passives;promoter|promoters",
    "lowest|poorest|bottom;second;middle|third;fourth;highest|richest|top", "poorest;poorer;middle;richer;richest",
    "first|1st|first class|1st class|first class honours;2:1|2.1|2i|upper second|upper second class;2:2|2.2|2ii|lower second|lower second class;third|3rd|third class|3rd class;pass|ordinary;fail|failed",
    "none|no education|no formal education|no schooling|no qualifications|no qualification|no formal qualifications;some primary;primary|primary school|primary education|elementary|elementary school|elementary education;"
    "less than high school|did not finish high school|some high school|some secondary|lower secondary|middle school|incomplete secondary;"
    "secondary|secondary school|secondary education|high school|high school graduate|high school diploma|hs graduate|hs grad|gcse|gcses|gcse or equivalent|gcses or equivalent;"
    "a level|a levels|a-level|a-levels|a level or equivalent|a levels or equivalent|sixth form|upper secondary|some college|some university|further education|vocational|vocational training|technical|trade school;"
    "college|associate|associates|associate degree|associate's degree|associates degree|diploma|foundation degree|hnd;"
    "tertiary|tertiary education|university|university degree|higher|higher education|degree|undergraduate|undergraduate degree|bachelor|bachelors|bachelor's|bachelor degree|bachelors degree|bachelor's degree|college graduate|college degree;"
    "graduate;postgraduate|post-graduate|post graduate|postgraduate degree|graduate degree|graduate school|master|masters|master's|master degree|masters degree|master's degree|advanced degree|professional degree;"
    "phd|ph.d.|ph.d|doctorate|doctoral|doctoral degree|doctorate degree",
    "never|never smoked|never smoker|non-smoker|non smoker;former|ex|former smoker|ex-smoker|ex smoker|past smoker|past;current|current smoker|smoker",
    "underweight;normal|normal weight|healthy|healthy weight;overweight;obese;severely obese|morbidly obese",
    "infant|baby;toddler;child|children;teenager|teen|teenagers|teens|adolescent|adolescents|youth|young person;young adult|young adults|young;adult|adults;middle-aged|middle aged;older adult|older adults|senior|seniors|elderly|old|older",
    "breakfast;lunch;dinner|supper|evening meal",
    "short;medium|med|average;long", "light;medium|med|moderate;heavy", "slow;medium|moderate|average;fast", "freezing;cold;cool;mild;warm;hot", "dry;damp|moist;wet", "early;mid|middle;late", "young;middle-aged|middle aged;old",
    "control|placebo|none|no dose|vehicle;low|low dose;medium|med|mid|medium dose|mid dose|middle dose;high|high dose",
    "new;not started|open|to do|todo|planned|backlog;in progress|started|under way|underway|ongoing|doing;on hold|waiting;resolved;completed|complete|done|finished|closed",
    *STAGES,
    "micro|tiny;xxs|2xs;extra small|xs|x-small|very small;small|s;medium|m|medium-sized|mid-sized;large|l;extra large|xl|x-large|very large;xxl|2xl;xxxl|3xl|huge|giant",
)]
_LETTER = re.compile(r"^([a-gu])(\*{1,2}|[+-])?$")
_CREDIT = re.compile(r"^([a-d])\1{0,2}([+-])?$")
_AWARD = re.compile(r"(?:[pmd]\*?)+")               # P, M, D and D*, or DDM for a course worth three
_IS_A_GRADE = re.compile(r"(?<![a-z])(?:grades?|graded|gcses?|a[ -]?levels?|as[ -]?levels?|btec|epc|nutri[ -]?score|eco[ -]?score|green[ -]?score|energy (?:rating|efficiency|class|band))(?![a-z])", re.I)
_NOT_SAT = {"x", "q", "abs", "absent", "w", "not entered", "did not sit"}
_STEPPED = re.compile(r"^(\d{1,2})([-=+])?$")
_ROMAN = re.compile(r"^(?:([a-z]+) )?(x|ix|iv|v?i{0,3})([a-e])?$")          # ASA IIIE is an emergency

_LETTERED = re.compile(r"^(p|pr|cat|cat\.|category|level|lvl|band|tier|grade|gd|class|stage|step|priority|sev|severity)\s?(?=\d+(?:\s*[-–—.:)=(\[]\s*|\s+)[^\W\d])")          # P1 Emergency, Level 2: Basic
_NUMBERED = re.compile(r"^(\d+)(?:\s*[-–—.:)=(\[]\s*|\s+)(?=[^\W\d])(.+?)[)\]]?$")
_AMOUNT = r"[£$€]?\s*(-?\d[\d,]*(?:\.\d+)?)\s*(k|m|%)?"
_MEASURED = r"kg|mg|g|lbs?|oz|tonnes?|ml|cl|l|litres?|cm|mm|metres?|acres?|hectares?|ha|mph"
_UNIT = r"(?:\s*(?:" + _MEASURED + r"|years?|yrs?|months?|weeks?|days?|hours?|minutes?|mins?|seconds?|secs?|s|people|employees|staff|times?|miles?|km|points?|items?|units?|drinks?|portions?|cigarettes?|child|children|rooms?|beds?|visits?|old|of age|a (?:year|month|week|day)|per (?:year|month|week|day)))*"
_UNDER = re.compile(rf"^(?:<\s?=?|=<|≤|under|less than|fewer than|below|up to|younger than)\s*{_AMOUNT}{_UNIT}$|^{_AMOUNT}{_UNIT}\s*(?:or|and|&) (?:under|less|fewer|below|younger){_UNIT}$")
_OVER = re.compile(rf"^(?:>\s?=?|=>|≥|over|more than|above|older than|at least)\s*{_AMOUNT}{_UNIT}$|^{_AMOUNT}{_UNIT}\s*(?:\+|plus|(?:or|and|&) (?:over|more|older|above|up)){_UNIT}$")
_BAND = re.compile(rf"^{_AMOUNT}{_UNIT}\s*(?:-|–|—|to)\s*{_AMOUNT}{_UNIT}$")
_POINT = re.compile(rf"^{_AMOUNT}{_UNIT}$")
_NOUGHT = ("none", "never", "nothing")


@dataclass(frozen=True)
class Order:
    """steps: the answers from lowest to highest. beside: those that are no
    answer to the question, such as "Don't know". rating: words that say how
    much, and not bands of a number. ranked: words that say neither how much
    nor when, such as school grades and sizes. listed: only the numbers in front give
    the order ("1. North", "2. South"), which may count nothing at all.
    best_first: school grades and credit ratings, shown from A* down, and
    numbered from the bottom up (as_asked)."""
    steps: tuple[str, ...]
    beside: tuple[str, ...]
    rating: bool = True
    listed: bool = False
    ranked: bool = False
    best_first: bool = False


# Words cut short in front of others, as people type them: "v good", "Str. agree", "Dissat".
_CUT_SHORT = tuple((re.compile(short), whole) for short, whole in (
    (r"\b(?:v|vry)\s+(?=[^\W\d]{3})", "very "), (r"\b(?:s|st|str|strng|strgly)\s+(?=(?:dis)?agree)", "strongly "), (r"\bext(?=\s+[^\W\d]{3})", "extremely"), (r"\bmod(?=\s+(?:dis)?(?:agree|sat))", "moderately"),
    (r"\bsl(?=\s+(?:dis)?(?:agree|sat))", "slightly"), (r"\bdis\s?sat\b", "dissatisfied"), (r"\bunsat\b", "unsatisfied"), (r"(?:(?<=very )|(?<=fairly )|(?<=quite )|^)sat$", "satisfied"),
    (r"(?<!\S)\+ ?ve\b", "positive"), (r"(?<!\S)[-\u2212\u2013] ?ve\b", "negative"),
    (r"^(yes|no)\s?[-\u2013\u2014]\s?(?=[^\W\d])", r"\1 "),                                             # Yes - some; Yes - a lot
    (r"^yes (?!to |very )\w+ (?=an? (?:lot|little|bit)$)", "yes "), (r"^no not \w+(?: at all)?$", "no"),              # Yes, limited a lot; Yes, limited a little; No, not limited at all
))


def _plain(word: str) -> str:
    said = " ".join(re.sub(r"[.,;:!\"“”()\[\]_/]+", " ", text_key(word).replace("’", "'")).split())
    for short, whole in _CUT_SHORT:
        said = short.sub(whole, said)
    return said


_TIMES = {"year": 365.25, "yr": 365.25, "month": 365.25 / 12, "week": 7.0, "day": 1.0, "hour": 1 / 24, "min": 1 / 1440}       # in days
_RATE = re.compile(r"\b(?:a|per) (year|month|week|day)\b")
_TIME = re.compile(r"\b(year|yr|month|week|day|hour|min)(?:ute)?s?\b(?! old)")
_KIND = re.compile(rf"[£$€]|\bmiles?\b|\bkm\b|(?<![a-z])(?:{_MEASURED})\b")


_FIGURES = {**{w: i for i, w in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"))}, "once": 1, "twice": 2}
_FIGURE = re.compile(rf"(?:^|(?<=than )|(?<=least )|(?<=to ))(?:{'|'.join(_FIGURES)})\b(?! (?:a|every|per) )")          # Once a month says how often
_ORDINAL = re.compile(r"(?<=\d)(?:st|nd|rd|th)\b")


def _said(word: str) -> str:
    """An answer's own words, with the one in "less than a year" as a figure."""
    said = re.sub(r"\b(under|less than|over|more than|up to|at least|about) (?:a|an|one)\b(?= (?:year|month|week|day|hour|min))", r"\1 1", text_key(word))
    said = _ORDINAL.sub("", said)            # 9th-25th, as a child's growth is given
    return _FIGURE.sub(lambda m: str(_FIGURES[m[0]]), said) if _FIGURE.search(said) else said


def _size(found: re.Match, at: int) -> float:
    more = {"k": 1e3, "m": 1e6}
    size, by = float(found.group(at).replace(",", "")), found.group(at + 1)
    if by not in more and found.re is _BAND and at == 1 and found.group(4) in more and size < float(found.group(3).replace(",", "")):
        by = found.group(4)                     # "£20-30k" begins at 20k
    return size * more.get(by or "", 1)


def _in_units(words: list[str]) -> dict[str, float] | None:
    """What each band's number is to be taken by, so that "6 to 12 months"
    goes before "1 to 2 years". None where the bands cannot be held against
    each other: miles beside kilometres, times a week beside times a month,
    or a time with no unit beside others in more than one."""
    said = {w: _said(w) for w in words}
    if len({r for s in said.values() for r in _RATE.findall(s)}) > 1 or len({k.rstrip("s") for s in said.values() for k in _KIND.findall(s)}) > 1:
        return None
    first = {w: next(iter(_TIME.findall(_RATE.sub(" ", s))), None) for w, s in said.items()}
    every = {_TIMES[u] for s in said.values() for u in _TIME.findall(_RATE.sub(" ", s))}
    if len(every) <= 1:
        return dict.fromkeys(words, 1.0)
    if any(u is None and said[w] not in _NOUGHT and re.sub(r"\D", "", said[w]).strip("0") for w, u in first.items()):
        return None
    return {w: _TIMES.get(u, 1.0) for w, u in first.items()}


_YEAR_BUILT = re.compile(r"\b1[5-9]\d\d ?(?:-|–|to) ?(?:\d\d)?\d\d\b|\b20\d\d ?(?:-|–|to) ?(?:20)?\d\d\b")
_YEARS_ENDS = ((re.compile(r"^(?:before|pre|up to|until|earlier than)[ -]*(?=\d{4}$)"), "under "), (re.compile(r"^(?:after|post|later than)[ -]*(?=\d{4}$)"), "over "),
               (re.compile(r"^(?:since|from)[ -]*(\d{4})$"), r"\1+"), (re.compile(r"(?<=\b\d{4}) (?:onwards?|on|(?:or|and) (?:later|after|newer)|to (?:date|present|now))$"), "+"))


def _in_years(said: dict[str, str]) -> dict[str, str]:
    """When a home was built: before 1900, 1900-1929 and 2007 onwards."""
    if not any(_YEAR_BUILT.search(s) for s in said.values()):
        return said
    for way, plain in _YEARS_ENDS:
        said = {w: way.sub(plain, s) for w, s in said.items()}
    return said


_FIRST = {"under", "less", "fewer", "below", "up", "younger", "over", "more", "above", "older", "at", "about"}
_LAST = {"under", "less", "fewer", "below", "younger", "over", "more", "older", "above", "up", "plus"}
_CUT = re.compile(r"[\[(]\s*(-?inf|-?\d[\d.]*(?:e[-+]?\d+)?)\s*,\s*(\+?inf|-?\d[\d.]*(?:e[-+]?\d+)?)\s*[\])]", re.I)


def _cut(words: list[str]) -> dict[str, float] | None:
    """(0,10] and (10,20], as R and pandas name the bands they cut."""
    found = {w: _CUT.fullmatch(w.strip()) for w in words}
    try:
        return {w: float(m[1]) for w, m in found.items()} if all(found.values()) and len({float(m[1]) for m in found.values()}) == len(words) else None
    except ValueError:
        return None


def _bands(words: list[str]) -> dict[str, float] | None:
    """Bands of a number by where they begin: "Under 18" before "18 to 24"."""
    by = _in_units(words)
    if by is None:
        return None
    out, ranges, back, kinds = {}, False, False, {}
    said = {w: _said(w) for w in words}
    if len(words) > 1 and len(before := {s.rpartition(": ")[0] for s in said.values()}) == 1 and before != {""}:          # England and Wales: 1930-1949
        said = {w: s.rpartition(": ")[2] for w, s in said.items()}
    said = _in_years(said)
    led = {re.split(r"[\s:]+", s, maxsplit=1)[0] for s in said.values()}           # ESR < 20 and ESR > 20
    if len(led) == 1 and (first := next(iter(led))).isalpha() and first not in _FIRST:
        said = {w: s[len(first):].lstrip(" :") for w, s in said.items()}
    last = {s.rsplit(" ", 1)[-1] for s in said.values()}                            # 1 to 4 GCSEs and 5 or more GCSEs
    fits = lambda s: s in _NOUGHT or any(p.match(s) for p in (_UNDER, _OVER, _BAND, _POINT))
    if len(words) > 1 and len(last) == 1 and not all(map(fits, said.values())) and (one := next(iter(last))).isalpha() and one not in _LAST and all(" " in s for s in said.values()):
        said = {w: s.rsplit(" ", 1)[0].rstrip() for w, s in said.items()}
    for w in words:
        s = said[w]
        if m := _UNDER.match(s):
            out[w] = _size(m, 1 if m.group(1) else 3) * by[w] - 0.5 * min(by[w], 1)
            kinds[w] = "under"
            ranges = True
        elif m := _OVER.match(s):
            out[w] = _size(m, 1 if m.group(1) else 3) * by[w] + 0.25 * min(by[w], 1)
            kinds[w] = "over"
            ranges = True
        elif m := _BAND.match(s):
            back = back or _size(m, 3) < _size(m, 1)
            out[w] = _size(m, 1) * by[w]
            kinds[w] = "band"
            ranges = True
        elif m := _POINT.match(s):
            out[w] = _size(m, 1) * by[w]
        elif s in _NOUGHT:
            out[w] = -1.0
        else:
            return None
    # "Under" begins below every band and "over" above them. Where a k left out says otherwise, the words do not say their order.
    at = lambda kind: [out[w] for w, k in kinds.items() if k == kind]
    if at("band") and (max(at("under"), default=float("-inf")) > min(at("band")) or min(at("over"), default=float("inf")) < max(at("band"))):
        return None
    if back and len(set(out.values())) < len(out):          # 2023-01 and 2023-02 are months; 1960-64 and 1965-69 are bands
        return None
    return out if ranges else None


def _numbered(words: list[str]) -> dict[str, float] | None:
    """"1 - Strongly disagree", 2, 3, 4, "5 - Strongly agree"."""
    ahead = {m[0] if (m := _LETTERED.match(text_key(w))) else "" for w in words}
    if len(ahead) == 1 and "" not in ahead and len(words) >= 3:
        at = {w: float(re.match(r"\d+", text_key(w)[len(m[0]):])[0]) for w in words if (m := _LETTERED.match(text_key(w)))}
        return at if len(set(at.values())) == len(words) else None
    found = {w: _NUMBERED.match(text_key(w)) for w in words}
    if not any(found.values()) or not all(m or re.fullmatch(r"\d+", text_key(w)) for w, m in found.items()):
        return None
    if any(re.match(rf"{_UNIT}$", " " + m.group(2)) for m in found.values() if m):       # "2 times" is an amount
        return None
    if len(words) > 3 and 1 <= sum(map(bool, found.values())) <= 2:          # 1 - Most deprived, 2, 3 ... 10 - Least deprived
        at = {w: float(found[w].group(1) if found[w] else text_key(w)) for w in words}
        if {w for w in words if found[w]} <= {min(at, key=at.get), max(at, key=at.get)}:
            return at
    said = {w: re.sub(r"^\d+", "", text_key(w)) for w in words}
    named = {w: found[w].group(2) for w in words if found[w]}
    if not (len(words) >= 3 and len(set(said.values())) >= 2 and _named([*named.values()]) is not None):
        return None
    return {w: float(found[w].group(1) if found[w] else text_key(w)) for w in words}


def _on_a_list(plain: dict[str, str], lists) -> dict[str, float] | None:
    """The places of the answers on the first list that has every one of
    them, each a step of its own: as they are, or without the words they
    share (Low income, High income)."""
    same = None
    for said in (plain, _bare(plain)):
        for steps in lists if said else ():
            at = {step: i for i, words in enumerate(steps) for step in words}
            if all(p in at for p in said.values()):
                found = {w: float(at[p]) for w, p in said.items()}
                if len(set(found.values())) == len(found):
                    return found
                same = same or found
    return same


_COVER = re.compile(r"r|\+|<\s?1\s?%?|(\d{1,3}(?:\.\d+)?)\s?%?(?:\s?[-–]\s?\d{1,3}\s?%?)?")


def _cover(said: dict[str, str]) -> dict[str, float] | None:
    """How much of a plot a plant covers: r for one or two of it, + for a
    little, then the steps from 1 to 5, or percentages."""
    found = {w: _COVER.fullmatch(p) for w, p in said.items()}
    if "+" not in said.values() or not all(found.values()) or sum(m[1] is not None for m in found.values()) < 2:
        return None
    return {w: float(m[1]) if m[1] else {"r": -3.0, "+": -2.0}.get(m[0], -1.0) for w, m in found.items()}


def _between_ends(said: dict[str, str]) -> dict[str, float] | None:
    """Most deprived, 2, 3, 4 and Least deprived, where 1 is the most."""
    ends = {w: m for w, p in said.items() if (m := re.fullmatch(r"(most|least) (\w+)", p))}
    if len(ends) != 2 or len({m[1] for m in ends.values()}) < 2 or len({m[2] for m in ends.values()}) > 1 or len(said) < 4 or not all(p.isdigit() for w, p in said.items() if w not in ends):
        return None
    return {w: (0.0 if ends[w][1] == "most" else float("inf")) if w in ends else float(p) for w, p in said.items()}


def _dafor(said: dict[str, str]) -> dict[str, float] | None:
    """How much of a plant there is, as ecologists write it: Rare, Occasional,
    Frequent, Common, Abundant, Dominant or Superabundant. O is no grade."""
    letters = set(said.values())
    return {w: float("rofcads".index(p)) for w, p in said.items()} if len(letters) > 2 and {"o", "f"} <= letters <= set("rofcads") else None


def _marks(said: dict[str, str]) -> dict[str, float] | None:
    """School marks and credit ratings: A*, A, B, or A+, A, A-, or 4-, 4=, 4+,
    or AAA, AA, A, BBB. Only where a sign or a doubled letter is there, as
    letters by themselves are in order already."""
    sign = {"**": -2, "*": -1, "+": -1, None: 0, "=": 0, "-": 1}
    if all(got := [_LETTER.match(p) for p in said.values()]) and any(m[2] for m in got):
        return {w: ord(m[1]) * 10.0 + sign[m[2]] for w, m in zip(said, got)}
    if all(got := [_CREDIT.match(p) for p in said.values()]) and any(len(p.rstrip("+-")) == 3 for p in said.values()):
        return {w: ord(m[1]) * 100.0 - 10 * len(p.rstrip("+-")) + sign[m[2]] for (w, p), m in zip(said.items(), got)}
    if all(got := [_STEPPED.match(p) for p in said.values()]) and len({m[2] for m in got} - {None}) > 1:
        return {w: int(m[1]) * 10.0 - sign[m[2]] for w, m in zip(said, got)}
    return None


def in_steps_of_a_grade(words) -> bool:
    """5-, 5= and 5+, as schools split a grade, and 2- and 2+ of a soil index."""
    said = [_STEPPED.match(text_key(str(w))) for w in words]
    return len(said) > 2 and all(said) and any(m[2] for m in said)


def _awards(said: dict[str, str]) -> dict[str, float] | None:
    """Distinction, Merit and Pass by their letters: D*, D, M, P and U, or
    D*D* to PP for a course worth two. DDP and DMM add up to the same, and
    where both are there, neither comes first."""
    marks = {w: p for w, p in said.items() if p != "u"}
    if len(said) < 4 and not any("*" in p for p in marks.values()) or len(marks) < 3 or not all(_AWARD.fullmatch(p) and "*" not in p.replace("d*", "") for p in marks.values()) or not {"p", "m", "d"} <= set("".join(marks.values())):
        return None
    at = {w: -sum({"p": 1.0, "m": 2.0, "d": 3.0}[c] for c in p if c != "*") - p.count("*") / 2 for w, p in marks.items()}
    return {w: at.get(w, 0.0) for w in said} if len({len(p.replace("*", "")) for p in marks.values()}) == 1 and len(set(at.values())) == len(at) else None


def _best_first(plain: dict[str, str], at: dict[str, float]) -> bool:
    """Grades run from the best down, where 3- to 4+ and a floor run up."""
    return at == _marks(plain) and not any(_STEPPED.match(p) for p in plain.values()) or at == _awards(plain) or {"2:1", "2.1", "2i", "upper second", "upper second class"} & set(plain.values()) != set()


_TAX_BAND = re.compile(r"council ?tax|(?<![a-z])(?:ctax|ct) ?band", re.I)
_HOME_ENERGY = re.compile(r"(?<![a-z])(?:energy (?:efficiency )?(?:rating|band|class|grade|label)|epc)", re.I)
_SOCIAL_GRADE = re.compile(r"(?<![a-z])(?:social (?:grade|class)|s[ce]g|nrs|abc1)(?![a-z])", re.I)
_SOCIAL_GRADES = ("a", "ab", "b", "abc1", "c1", "c2", "c2de", "d", "de", "e")


# Plants in a quadrat from rare to dominant, and how awake a patient is
_BY_LETTER_ALONE = (
    (re.compile(r"dafor", re.I), ("n", "absent", "r", "o", "f", "a", "d")),
    (re.compile(r"braun|blanquet", re.I), ("r", "+", "1", "2m", "2", "2a", "2b", "3", "4", "5")),
    (re.compile(r"(?<![a-z])ac?vpu(?![a-z])", re.I), ("a", "c", "v", "p", "u")),
    (re.compile(r"(?<![a-z])(?:cefr?|levels?|english|language|fluency|proficiency|esol|ielts)(?![a-z])", re.I), ("a0", "pre-a1", "a1", "a1+", "a2", "a2+", "b1", "b1+", "b2", "b2+", "c1", "c1+", "c2")),
)
_THE_GOING = re.compile(r"(?<![a-z])(?:going|track condition|state of (?:the )?ground)(?![a-z])", re.I)
_GOINGS = ("hard", "firm", "good to firm", "good", "good to yielding", "good to soft", "yielding", "yielding to soft", "soft", "soft to heavy", "heavy")


def _bands_in_letters(words, asked: str) -> Order | None:
    """Council tax bands, A the cheapest home and H the dearest, and social
    grades, AB at the top and DE at the foot. A home's energy rating, A the
    cheapest to heat. And the going at a racecourse, from firm to heavy."""
    said = {w: re.sub(r"^band\s*", "", text_key(w)) for w in words}
    if len(set(said.values())) < max(3, len(said)):
        return None
    if _THE_GOING.search(asked) and set(said.values()) <= set(_GOINGS):
        return Order(tuple(sorted(words, key=lambda w: _GOINGS.index(said[w]))), (), False, False, True)
    for heading, steps in _BY_LETTER_ALONE:
        if heading.search(asked) and set(said.values()) <= set(steps):
            return Order(tuple(sorted(words, key=lambda w: steps.index(said[w]))), (), False, False, True)
    if _TAX_BAND.search(asked) and all(re.fullmatch(r"[a-i]", s) for s in said.values()):
        return Order(tuple(sorted(words, key=said.get)), (), False, False, True)
    if _HOME_ENERGY.search(asked) and all(re.fullmatch(r"[a-g]", s) for s in said.values()):
        return Order(tuple(sorted(words, key=said.get)), (), False, False, True, True)
    if _SOCIAL_GRADE.search(asked) and set(said.values()) <= set(_SOCIAL_GRADES) and {"c1", "c2", "c2de"} & set(said.values()):
        return Order(tuple(sorted(words, key=lambda w: _SOCIAL_GRADES.index(said[w]))), (), False, False, True, True)
    return None


def grades(words, asked: str) -> Order | None:
    """School grades, best first: by their signs (A*, A+), or by letters
    alone where what was asked says that they are grades. An X, for an exam
    not sat, is no grade."""
    if banded := _bands_in_letters(words, asked.replace("_", " ")):
        return banded
    marks = [w for w in words if text_key(w) not in _NOT_SAT]
    found = in_order(tuple(marks)) if len(marks) >= 3 else None
    if found is None and len({text_key(w) for w in marks}) >= 4 and _IS_A_GRADE.search(asked.replace("_", " ")) and all(_LETTER.match(text_key(w)) for w in marks):
        found = Order(tuple(sorted(marks, key=lambda w: (text_key(w), w))), (), False, False, True, True)
    return replace(found, beside=(*found.beside, *(w for w in words if w not in marks))) if found and found.best_first else None


def _romans(said: dict[str, str]) -> dict[str, float] | None:
    """Stage I, Stage IIa, Stage IV, Stage IX."""
    got = {w: _ROMAN.match(p) for w, p in said.items()}
    if len(got) < 2 or not all(m and m[2] for m in got.values()) or len({m[1] for m in got.values()}) > 1 or not any(len(m[2]) > 1 for m in got.values()):
        return None
    size = {"i": 1, "v": 5, "x": 10}

    def number(r):
        return sum(-size[a] if size[a] < size.get(b, 0) else size[a] for a, b in zip(r, r[1:] + " "))
    return {w: number(m[2]) * 10.0 + " abcde".index(m[3] or " ") for w, m in got.items()}


def _named(words: list[str]) -> dict[str, float] | None:
    """Answers that each say how much of one thing."""
    plain = {w: _plain(w) for w in words}
    if found := _on_a_list(plain, SCALES):
        return found
    out, things, bare = {}, set(), False
    for w, p in plain.items():
        if NEUTRAL.match(p):
            out[w] = 0.0
            continue
        degree = BARE
        for size, words_ in DEGREES:
            if m := re.search(rf"\b(?:{words_})\b", p):
                degree, p = size, " ".join((p[:m.start()] + p[m.end():]).split())
                break
        else:
            bare = True
        thing, pole = "", 1
        rest = p.split()
        for i, part in enumerate(rest):
            if part in PAIRS:
                thing, pole = PAIRS[part]
                rest[i] = thing
                break
        things.add(" ".join(rest))
        out[w] = pole * degree
    known = {high for high, _ in PAIRS.values()}
    if len(things) != 1:
        return None
    # One thing nobody has heard of is a scale only when the words before it say how much, more than once.
    thing = next(iter(things))
    return out if known & set(thing.split()) or len(out) - bare >= 3 else None


MONTHS = ("jan(?:uary)?", "feb(?:ruary)?", "mar(?:ch)?", "apr(?:il)?", "may", "june?", "july?", "aug(?:ust)?", "sept?(?:ember)?", "oct(?:ober)?", "nov(?:ember)?", "dec(?:ember)?")
DAYS = ("mon(?:day)?", "tue(?:s|sday)?", "wed(?:nesday)?", "thu(?:r|rs|rsday)?", "fri(?:day)?", "sat(?:urday)?", "sun(?:day)?")
_MONTH = rf"({'|'.join(MONTHS)})\.?"
_YEAR = r"['’]?(\d{4}|\d{2})"
_PART = r"[\s,./_–—-]*"
_MONTH_YEAR = re.compile(rf"^{_MONTH}(?:\s*(?:-|–|—|to)\s*(?:{'|'.join(MONTHS)})\.?)?{_PART}{_YEAR}$")          # Jan-20, January 2020, Jan to Mar 2020
_YEAR_MONTH = re.compile(rf"^(\d{{4}}){_PART}{_MONTH}$")
_NUMBER_YEAR = re.compile(r"^(?:m(?:onth)? ?)?(0?[1-9]|1[0-2])[\s/.-]+(\d{4})$")
_YEARS = re.compile(r"^(?:fy ?)?(\d{4})\s*[/–—-]\s*(\d{4}|\d{2})$")                 # 2023/24 and 2023-2024: a school or a financial year
_MONTHS_OF = re.compile(rf"^{_MONTH}\s*(?:-|–|—|to)\s*{_MONTH}$")
_DAY_PART = re.compile(rf"^({'|'.join(DAYS)})\.?,? (am|pm|morning|afternoon|evening|night)$")
_YEAR_NUMBER = re.compile(r"^(\d{4})(?:[/.-]| ?m)(0?[1-9]|1[0-2])$")
_OF_YEARS = rf"(?:fy ?)?{_YEAR}(?:\s?[/–—-]\s?(?:\d{{4}}|\d{{2}}))?"                 # 20/21, a financial year
_QUARTER_YEAR = re.compile(rf"^(?:q|h|quarter |half )([1-4]){_PART}{_OF_YEARS}$")
_YEAR_QUARTER = re.compile(rf"^{_OF_YEARS}{_PART}(?:q|h|quarter |half )([1-4])$")
_DAY_MONTH = re.compile(rf"^(\d{{1,2}})(?:st|nd|rd|th)?[\s-]{_MONTH}$")
_SEASON = r"(spring|summer|autumn|fall)"                  # a winter with one year may be its start or its end, so its place is not known
_SEASON_YEAR = re.compile(rf"^{_SEASON}{_PART}{_YEAR}$")
_YEAR_SEASON = re.compile(rf"^(\d{{4}}){_PART}{_SEASON}$")
_COUNTED = re.compile(r"^(\D*)(\d+(?:\.\d+)?)(\D*)$")
_LED = re.compile(r"^(\d+)\s*[-–—.:)]\s*[^\W\d]")
# What comes first and what comes after, in words of their own. Words with | between them are the same step.
TURNS = [[[text_key(w) for w in step.split("|")] for step in turn.split(";")] for turn in (
    "spring;summer;autumn|fall;winter",
    "baseline|before|pre|pre-test|pretest|pre test|start;during|midline|mid|midpoint|interim;after|post|post-test|posttest|post test|endline|end;follow-up|follow up|followup",
    "first|1st;second|2nd;third|3rd;fourth|4th;fifth|5th;sixth|6th;seventh|7th;eighth|8th;ninth|9th;tenth|10th",
    "morning;afternoon;evening;night|overnight",
    "zero|none|never;one|once;two|twice;three;four;five;six;seven;eight;nine;ten",
)]


_A_YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)|['’]\d\d\b|(?<=[a-z])[-/ ]\d\d$")
_ROUNDS = re.compile(r"(?:.*[^a-z])?(?:wave|round|sweep|phase|stage|time ?point|week|year|month) ?\d{1,3}")
_ISO_DAY = re.compile(r"((?:19|20)\d\d)[-./]?(0[1-9]|1[0-2])[-./]?(0[1-9]|[12]\d|3[01])\b.*")
_LONG_DAY = re.compile(rf"(?:(?P<d>\d{{1,2}})(?:st|nd|rd|th)? )?{_MONTH}(?: (?P<e>\d{{1,2}})(?:st|nd|rd|th)?)?,? (?P<y>(?:19|20)\d\d)\b.*")


def by_when(names: list[str]) -> list[str] | None:
    """The waves of a survey, the earliest first, where their names say when
    each was: "Members October 2026" before "Members November 2026". None
    where they do not. December and January with no year say nothing: the
    January may be the next one."""
    said = {n: text_key(n).replace("_", " ") for n in names}
    if len(said) < 2 or len(set(said.values())) < len(said):
        return None
    parts = [s.split() for s in said.values()]
    same = 0
    while all(len(p) > same + 1 and p[same] == parts[0][same] for p in parts):
        same += 1
    said = {n: " ".join(p[same:]) for n, p in zip(said, parts)}
    at: dict[str, tuple] = {}
    for n, s in said.items():
        if m := _ISO_DAY.fullmatch(s):
            at[n] = int(m[1]), int(m[2]), int(m[3])
        elif m := _LONG_DAY.fullmatch(s):
            at[n] = int(m["y"]), 1 + next(i for i, x in enumerate(MONTHS) if re.match(x, s[m.start(2):])), int(m["d"] or m["e"] or 0)
        elif re.fullmatch(r"(?:19|20)\d\d", s):
            at[n] = (int(s), 0, 0)
    if len(at) == len(said):
        turn = sorted(said, key=at.get)
        clear = all(next((a and b for a, b in zip(at[m], at[n]) if a != b), 0) for m, n in zip(turn, turn[1:]))         # 2026 may be before or after October 2026
        return turn if clear else None
    whole = [" ".join(p) for p in parts]
    if not (all(_A_YEAR.search(s) for s in said.values()) or all(_ROUNDS.fullmatch(s) for s in whole) or all(re.match(r"(before|after|during|pre|post)\b", s) for s in said.values())):
        return None
    by = dict(zip(said.values(), said)) if all(_A_YEAR.search(s) for s in said.values()) else dict(zip(whole, said))
    found = in_order(tuple(by))
    if found is None or found.rating or found.ranked or found.beside or found.listed or len(found.steps) != len(names):
        return None
    return [by[s] for s in found.steps]


def _years(said: list[str]):
    """How to read the years of a list. Those in two figures are taken as one
    run, wherever the century turns: 98, 99, 00 and 28, 29, 30, 31."""
    short = sorted({int(y) for y in said if len(y) == 2})
    if not short or len(short) < len({int(y) for y in said}):
        return whole_year
    start = max(zip(short, [short[-1] - 100, *short]), key=lambda pair: pair[0] - pair[1])[0]         # the year after the widest gap
    first = whole_year(f"{start:02d}")
    return lambda y: first + (int(y) - start) % 100


def _filled(at) -> float:
    """How much of an evenly spaced run is there: 1 when nothing is missing."""
    at = sorted({int(v) for v in at})
    step = math.gcd(*(b - a for a, b in zip(at, at[1:])))
    return len(at) / ((at[-1] - at[0]) / step + 1) if step else 1.0


def _months_or_days(months: dict[str, float], days: dict[str, float]) -> dict[str, float] | None:
    """Mar-16 is March 2016 in a list of quarters and 16 March in a list of
    days. The reading that makes an even run of the list is the right one.
    Where neither does, and it matters, nobody can tell: None."""
    if sorted(months, key=months.get) == sorted(days, key=days.get):
        return months
    (m, d), years = (_filled(months.values()), _filled(days.values())), {v // 12 for v in months.values()}
    if len(months) > 2 and (m == 1) != (d == 1):
        return months if m == 1 else days
    if len(months) > 2 and max(m, d) >= 0.5 and max(m, d) >= 2 * min(m, d):
        return months if m > d else days
    return months if len(years) <= max(2, len({v % 12 for v in months.values()})) and max(years) - min(years) < len(years) else None


_TERM = re.compile(r"^(autumn|aut|fall|michaelmas|mich|spring|spr|lent|summer|sum|trinity|easter)\.?(?: term)?(?: ?([12]))?$")
_IN_THE_YEAR = {"autumn": 0, "aut": 0, "fall": 0, "michaelmas": 0, "mich": 0, "spring": 1, "spr": 1, "lent": 1, "summer": 2, "sum": 2, "trinity": 2, "easter": 2}


def terms(words) -> dict[str, float] | None:
    """The three terms of a school year, which begins in autumn, or their six
    halves: Aut 1, Aut 2, Spr 1. None for anything else, the four seasons and
    two of them among it."""
    at = {w: _TERM.match(text_key(w)) for w in words}
    if not at or not all(at.values()) or len({_IN_THE_YEAR[m[1]] for m in at.values()}) < 3 or len({bool(m[2]) for m in at.values()}) > 1:
        return None
    turn = {w: _IN_THE_YEAR[m[1]] + (int(m[2]) - 1) / 2 if m[2] else float(_IN_THE_YEAR[m[1]]) for w, m in at.items()}
    return turn if len(set(turn.values())) == len({m[0] for m in at.values()}) else None


def calendar(words) -> dict[str, float] | None:
    """Months, quarters, days of the week and the like by when they come,
    which the alphabet puts out of order: April before January."""
    plain = {w: text_key(w) for w in words}

    def all_of(shape: re.Pattern, value) -> dict[str, float] | None:
        got = {w: shape.match(p) for w, p in plain.items()}
        return {w: float(value(m)) for w, m in got.items()} if all(got.values()) else None

    if not plain:
        return None
    month = lambda said: next(i for i, m in enumerate(MONTHS) if re.fullmatch(m, said.rstrip(".")))
    for names in (DAYS, MONTHS):
        at = {w: next((i for i, n in enumerate(names) if re.fullmatch(rf"{n}\.?", p)), None) for w, p in plain.items()}
        if None not in at.values():
            return {w: float(i) for w, i in at.items()}
    if found := terms(words):
        return found
    part = lambda said: ("am", "pm", "morning", "afternoon", "evening", "night").index(said)
    years = all_of(_YEARS, lambda m: int(m[1]) if int(m[2]) % 100 == (int(m[1]) + 1) % 100 else math.nan)
    if years and not any(map(math.isnan, years.values())):       # otherwise 2023-01 is a month
        return years
    if found := (all_of(_MONTHS_OF, lambda m: month(m[1]) - 12 * (month(m[1]) > month(m[2])))
                 or all_of(_DAY_PART, lambda m: 10 * next(i for i, d in enumerate(DAYS) if re.fullmatch(d, m[1])) + part(m[2]))):
        return found
    year = _years([m[2] for p in plain.values() if (m := _MONTH_YEAR.match(p) or _QUARTER_YEAR.match(p))] or [m[1] for p in plain.values() if (m := _YEAR_QUARTER.match(p))])
    if got := all_of(_MONTH_YEAR, lambda m: year(m[2]) * 12 + month(m[1])):
        try:
            days = all_of(_MONTH_YEAR, lambda m: date(2000, month(m[1]) + 1, int(m[2])).toordinal())
        except ValueError:                      # there is no 98 January, and no 30 February
            return got
        return _months_or_days(got, days)
    return (all_of(_YEAR_MONTH, lambda m: int(m[1]) * 12 + month(m[2])) or all_of(_NUMBER_YEAR, lambda m: int(m[2]) * 12 + int(m[1])) or all_of(_YEAR_NUMBER, lambda m: int(m[1]) * 12 + int(m[2]))
            or all_of(_QUARTER_YEAR, lambda m: year(m[2]) * 4 + int(m[1])) or all_of(_YEAR_QUARTER, lambda m: year(m[1]) * 4 + int(m[2]))
            or all_of(_DAY_MONTH, lambda m: month(m[2]) * 100 + int(m[1])))


def months(words) -> dict[str, date] | None:
    """Jan 2024 and 2024-01 as the first day of each month. None for anything else, days of the month among them."""
    words = [str(w) for w in words]
    at = calendar(words) if words else None
    if not at or not all(1800 * 12 <= n < 2200 * 12 for n in at.values()):
        return None
    first = text_key(words[0])
    ahead = 1 if _NUMBER_YEAR.match(first) or _YEAR_NUMBER.match(first) else 0 if _MONTH_YEAR.match(first) or _YEAR_MONTH.match(first) else None          # 01 is January, and so is the first of twelve names
    return None if ahead is None else {w: date(int(n - ahead) // 12, int(n - ahead) % 12 + 1, 1) for w, n in at.items()}


def _seasons(plain: dict[str, str]) -> dict[str, float] | None:
    """Autumn 2024 before Spring 2025."""
    place = lambda season: 2 if season == "fall" else ("spring", "summer", "autumn").index(season)
    found = {w: (m[2], m[1]) if (m := _SEASON_YEAR.match(p)) else (m[1], m[2]) if (m := _YEAR_SEASON.match(p)) else None for w, p in plain.items()}
    if not found or None in found.values():
        return None
    year = _years([y for y, _ in found.values()])
    return {w: float(4 * year(y) + place(season)) for w, (y, season) in found.items()}


def _bare(plain: dict[str, str]) -> dict[str, str]:
    """The answers without the words they all begin or end with, so that
    Before the course and After the course read as Before and After."""
    said = {w: re.split(r"[\s-]+", p) for w, p in plain.items()}
    most = min(map(len, said.values())) - 1
    end = next((k for k in range(most, 0, -1) if len({tuple(s[-k:]) for s in said.values()}) == 1), 0)
    start = next((k for k in range(most - end, 0, -1) if len({tuple(s[:k]) for s in said.values()}) == 1), 0)
    return {w: " ".join(s[start:len(s) - end]) for w, s in said.items()} if start or end else {}


_WIND_FORCE = re.compile(r"(?:f|bf|force)\s?(\d{1,2})(?:\s?(?:-|–|/|to)\s?(?:f)?(\d{1,2}))?")


def _force(plain: dict[str, str]) -> dict[str, float] | None:
    """Calm, F2, F4, F4-5 and F5: how hard the wind blew."""
    at = {w: 0.0 if p == "calm" else (int(m[1]) + int(m[2] or m[1])) / 2 if (m := _WIND_FORCE.fullmatch(p)) else None for w, p in plain.items()}
    return at if len(at) >= 3 and None not in at.values() and max(at.values()) <= 12 and any(re.search(r"\d\s?(?:-|–|/|to)|calm", p) for p in plain.values()) else None


def _in_turn(words: list[str]) -> dict[str, float] | None:
    """Wave 2 before Wave 10, and Before before After."""
    if found := calendar(words):
        return found
    if spans := two_dates(words):               # Jan 22 - Feb 22
        return {w: float(a.toordinal()) + b.toordinal() / 1e7 for w, (a, b) in spans.items()}
    plain = {w: text_key(w) for w in words}
    if found := _seasons(plain) or _force(plain):
        return found
    if bare := _bare(plain):
        for turn in TURNS:
            at = {step: i for i, steps in enumerate(turn) for step in steps}
            if all(p in at and len(p) > 1 for p in bare.values()):
                return {w: float(at[p]) for w, p in bare.items()}
    first = {**{step: -1.0 for step in TURNS[1][0]}, "control": -1.0, "placebo": -1.0, "reception": -1.0, "kindergarten": -1.0, "pre-k": -2.0, "preschool": -2.0, "pre-school": -2.0, "nursery": -2.0}
    for turn in TURNS:
        at = {step: i for i, steps in enumerate(turn) for step in steps}
        if all(p in at for p in plain.values()) and (len(words) > 2 or max(map(len, plain.values())) > 1):       # S and M alone are single and married
            return {w: float(at[p]) for w, p in plain.items()}
    counted = {w: m for w, p in plain.items() if (m := _COUNTED.match(p))}
    # "Baseline", "Month 3", "Month 6": what the count starts from has no number.
    if len(counted) >= 2 and len({(m[1], m[3]) for m in counted.values()}) == 1 and any(c.isalpha() for m in counted.values() for c in m[1] + m[3]) and all(w in counted or p in first for w, p in plain.items()):
        return {w: float(counted[w][2]) if w in counted else first[plain[w]] for w in words}
    # Band 7, Band 8a and Band 8b, or T3, T4a and T4b
    parts = {w: re.match(r"^([a-z]+\s?)(\d{1,2})([a-e])?$", p) for w, p in plain.items()}
    if all(parts.values()) and len({m[1] for m in parts.values()}) == 1 and len({bool(m[3]) for m in parts.values()}) == 2:
        return {w: float(m[2]) + " abcde".index(m[3] or " ") / 10 for w, m in parts.items()}
    places = {w: re.fullmatch(r"(\d{1,2}(?:\.\d)?)\s?(?:st|nd|rd|th)?(?: (?:per)?centile)?", p) for w, p in plain.items()}
    if len(words) > 2 and all(places.values()) and sum(m[0] != m[1] for m in places.values()) > len(words) / 2:
        return {w: float(m[1]) for w, m in places.items()}               # the 0.4th, 9th and 25th centile
    led = {w: _LED.match(p) for w, p in plain.items()}
    return {w: float(m[1]) for w, m in led.items()} if all(led.values()) else None


_PLACE = re.compile(r"(\d{1,2})(?:st|nd|rd|th)(?: (?:choice|place|preference))?", re.I)


def _before_the_same_end(words: list[str]) -> dict[str, str] | None:
    """What each says before the words that all of them end in."""
    said = {w: " ".join(w.split()).split(" ") for w in words}
    n = 0
    while all(len(x) > n + 1 for x in said.values()) and len({text_key(x[-1 - n]) for x in said.values()}) == 1:
        n += 1
    rest = {w: " ".join(x[:-n]) for w, x in said.items()} if n else {}
    return rest if len(set(rest.values())) == len(words) else None


def in_bands(words) -> bool:
    """Whether they are bands of a number, three or more: 0, 1-2, 3-4 and 5+."""
    steps = [w for w in words if not NO_ANSWER.search(_plain(w))]
    return 3 <= len(steps) <= MOST and (_bands(steps) or _cut(steps)) is not None


@lru_cache(maxsize=512)
def _order(words: tuple[str, ...]) -> Order | None:
    beside = tuple(w for w in words if NO_ANSWER.search(_plain(w)))
    steps = [w for w in words if w not in beside]
    if len(steps) < 2:
        return None
    if (nil := [w for w in beside if text_key(w) == "nil"]) and (on_it := _named(sorted([*steps, *nil]))) and len(set(on_it.values())) == len(steps) + len(nil):          # Nil, Low, Moderate and High: none of it
        beside, steps = tuple(w for w in beside if w not in nil), sorted([*steps, *nil])
    if len(steps) > 2 and all(m := [_PLACE.fullmatch(w.strip()) for w in steps]):            # 1st, 2nd and 3rd choice
        at = {w: int(x[1]) for w, x in zip(steps, m)}
        return Order(tuple(sorted(steps, key=at.get)), beside) if len(set(at.values())) == len(steps) else None
    bands = at = None
    if len(steps) <= MOST:
        aside = [w for w in steps if HAS_NOT.search(_plain(w))]
        if len(aside) == 1 and len(steps) > 3 and _named(steps) is None and _named(rest := [w for w in steps if w not in aside]):
            beside, steps = tuple(sorted((*beside, *aside))), rest
        bands = _bands(steps) or _cut(steps)
        at = bands or _numbered(steps) or _named(steps) or how_often(steps)
        if at is None:
            at = bands = how_long_ago(steps)
        if at is None and len(steps) > 2 and (rest := _before_the_same_end(steps)):          # Would buy, Might buy, Would not buy
            at = _named([rest[w] for w in steps])
            at = at and {w: at[rest[w]] for w in steps}
    if at is None:
        plain = {w: text_key(w) for w in steps}
        turn = _in_turn(steps)
        rank = None if turn or len(steps) > MOST else (len(steps) > 2 or max(map(len, plain.values())) > 1) and _on_a_list(plain, RANKS) or _dafor(plain) or _cover(plain) or _between_ends(plain) or _marks(plain) or _awards(plain) or _romans(plain)
        turn = turn or rank
        return Order(tuple(sorted(steps, key=turn.get)), beside, False, all(_LED.match(text_key(w)) for w in steps), bool(rank), bool(rank) and _best_first(plain, rank)) if turn and len(set(turn.values())) == len(steps) else None
    if len(set(at.values())) < len(steps) or steps_say_little(steps, bands):
        return None
    return Order(tuple(sorted(steps, key=at.get)), beside, bands is None)


def steps_say_little(steps: list[str], bands) -> bool:
    """Yes and No have no order that anyone needs, and neither do two bands."""
    return bands is None and {text_key(s) for s in steps} in ({"yes", "no"}, {"pass", "fail"}, {"passed", "failed"})


_PLUSES = re.compile(r"(\+{1,5})|([1-5])\s?\+|(\+\s?/\s?[-\u2212\u2013]|±|trace|tr|weak(?: positive)?|scanty)|([-\u2212\u2013]|neg(?:ative)?|nil|none|absent|0|no growth)", re.I)


# Answers cut to their first letters, lowest first; how many of them there have to be; and those of which one must be there.
_LETTERS = (
    (("SD", "D", ("N", "U", "NAND", "NN", "NAD"), "A", "SA"), 3, {"SA", "SD"}),                   # Strongly disagree to Strongly agree
    (("VD", "D", ("N", "NSND", "NN"), "S", "VS"), 3, {"VS", "VD"}),                            # Very dissatisfied to Very satisfied
    (("VU", "U", ("N", "NN"), "L", "VL"), 3, {"VL", "VU"}),                                    # Very unlikely to Very likely
    (("VP", "P", "F", "G", "VG", ("E", "EX")), 4, {"P", "VP"}),                                 # Very poor to Excellent
    (("N", "R", "S", "O", "A"), 4, {"R"}),                                                     # Never, Rarely, Sometimes, Often, Always
    (("VL", "L", ("M", "MED"), "H", "VH"), 3, {"H"}),                                          # Low, Medium, High
)


def _by_letters(words) -> Order | None:
    """SA, A, N, D and SD, as people type the answers of a paper form."""
    said = {re.sub(r"[\s./]", "", w).upper(): w for w in words}
    beside = tuple(said.pop(k) for k in ("DK", "NA", "PNTS", "REF") if k in said)
    words = [w for w in words if w not in beside]
    if len(said) != len(words) or not all(len(k) <= 4 for k in said):
        return None
    for steps, least, one_of in _LETTERS:
        place = {s: i for i, step in enumerate(steps) for s in ((step,) if isinstance(step, str) else step)}
        if len(said) >= least and set(said) <= set(place) and one_of & set(said) and len({place[k] for k in said}) == len(said):
            return Order(tuple(said[k] for k in sorted(said, key=place.get)), beside)
    return None


def in_letters(words) -> bool:
    """Whether these are the answers to a rating cut to their first letters: SA, A, N, D and SD."""
    return _by_letters(tuple(words)) is not None


def _by_pluses(words: tuple[str, ...]) -> tuple[str, ...] | None:
    """Neg, Trace, +, ++ and +++, as a dipstick or a culture is graded."""
    found = {w: m for w in words if (m := _PLUSES.fullmatch(w.strip()))}
    at = {w: len(m[1]) if m[1] else float(m[2]) if m[2] else 0.5 if m[3] else 0.0 for w, m in found.items()}
    if len(found) < len(words) or len({x for x in at.values() if x >= 1}) < 2 or len(set(at.values())) < len(words) or not any(m[1] for m in found.values()) and "0" in words:
        return None                     # 0, 1+ and 2+ may be how many
    return tuple(sorted(words, key=at.get))


def _by_price(words: tuple[str, ...]) -> tuple[str, ...] | None:
    """£, ££ and £££, as places to eat are listed."""
    return tuple(sorted(words, key=len)) if len(words) > 1 and all(re.fullmatch(r"£{1,5}|\${1,5}|€{1,5}", w.strip()) for w in words) and len({w.strip()[0] for w in words}) == 1 else None


def in_order(words) -> Order | None:
    """The answers in the order their own words give, or None where the
    words do not say. Spellings that differ in capitals or spaces are one
    step, and stay together."""
    if len(words) > MOST_IN_TURN or not all(isinstance(w, str) for w in words):
        return None
    groups: dict[str, list[str]] = {}
    for w in sorted(words):
        if w.strip():
            groups.setdefault(text_key(w), []).append(w)
    firsts = tuple(sorted(g[0] for g in groups.values()))
    found = Order(graded, ()) if (graded := _by_pluses(firsts) or _by_price(firsts)) else _by_letters(firsts) or _order(firsts)
    if found is None and any(w.rstrip().endswith(")") for w in firsts):             # Low (0-3) and High (7-10): by what stands before the brackets
        bare = {re.sub(r"\s*\([^()]*\)\s*$", "", w).strip(): w for w in firsts}
        if len(bare) == len(firsts) and "" not in bare and (found := _order(tuple(sorted(bare)))):
            found = replace(found, steps=tuple(bare[w] for w in found.steps), beside=tuple(bare[w] for w in found.beside))
    if found is None:
        return None
    spread = lambda some: tuple(w for s in some for w in groups[text_key(s)])
    return Order(spread(found.steps), spread(found.beside), found.rating, found.listed, found.ranked, found.best_first)


_IN_THE_MIDDLE = re.compile(r"average|ok(?:ay)?|fair|moderate(?:ly)?|satisfactory|sometimes|occasionally|somewhat|not sure|unsure|maybe|perhaps|possibly|might or might not|adequate|acceptable|so so|no opinion", re.I)


def either_side(words) -> tuple[list[str], list[str]] | None:
    """The answers above and below the middle of a rating of four to seven:
    Good and Excellent, Poor and Terrible. Average is in neither, and with
    four answers and no such word they are two and two. Nobody may have said
    Terrible, so the middle is told by its word before it is by its place."""
    words = list(words)
    order = in_order(words) if 4 <= len(words) <= 9 else None
    if order is None or not order.rating or not 4 <= len(order.steps) <= 7:
        return None
    up = list(order.steps[::-1] if order.best_first else order.steps)
    middle = [i for i, w in enumerate(up) if NEUTRAL.search(w.strip().lower()) or _IN_THE_MIDDLE.fullmatch(w.strip())]
    if len(middle) == 1:
        low, high = up[: middle[0]], up[middle[0] + 1:]
    elif middle:
        return None
    else:
        half = len(up) // 2
        low, high = up[:half], up[-half:]
    return (high, low[::-1]) if 1 <= len(low) <= 3 and 1 <= len(high) <= 3 and len(low) + len(high) > 2 else None


def how_far(words) -> tuple[str, ...]:
    """The stages these are, from the first to the last, where each is gone through to get to the next. Empty where they are not."""
    order = in_order(words)
    if order is None or order.beside or len(order.steps) < 3:
        return ()
    said = [text_key(w) for w in order.steps]
    return order.steps if any(all(any(w in step.split("|") for step in line.split(";")) for w in said) for line in STAGES) else ()


_HOW_HARD = re.compile(r"(?<![a-z])difficult(?:y|ies)(?![a-z])|\bhow (?:hard|difficult|tricky)\b", re.IGNORECASE)


def as_asked(order: Order, asked: str) -> Order:
    """The order from the least of what was asked about: Difficulty runs from
    Easy to Hard, though easy is the good end of most questions. Grades run
    from the lowest."""
    if order.best_first:
        return replace(order, steps=order.steps[::-1])
    steps = [text_key(w) for w in order.steps]
    if steps and "easy" in steps[-1] and re.search("hard|difficult", steps[0]) and _HOW_HARD.search(asked.replace("_", " ")):
        return replace(order, steps=order.steps[::-1])
    return order


_NONE_OF_THEM = re.compile(r"^none of (these|those|the above|them)\b", re.IGNORECASE)
_OTHER = re.compile(r"^other\b(?!.*\d)", re.IGNORECASE)


POINTS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")
_NO_WIND = re.compile(r"calm|var(iable|ies)?|vrb|none|unknown", re.I)


def round_the_compass(words: list) -> list | None:
    """N, NE, E and round to NW, clockwise from north, with calm at the end;
    None for anything else. North, South and East alone may be sales regions,
    which keep the order of the alphabet."""
    if not 3 <= len(words) <= 20 or not all(isinstance(w, str) for w in words):
        return None
    beside = sorted(w for w in words if _NO_WIND.fullmatch(w.strip()))
    letters = {w: re.sub(r"[^a-z]", "", re.sub(r"(north|south|east|west)(erly|ern)?", lambda m: m[1][0], w.lower())).upper() for w in words if w not in beside}
    if len(letters) < 3 or not set(letters.values()) <= set(POINTS) or all(len(w.strip()) > 1 and len(x) == 1 for w, x in letters.items()):
        return None
    return [*sorted(letters, key=lambda w: (POINTS.index(letters[w]), w)), *beside]


def sort_words(words: list) -> list:
    """Answers in the order their words give, with those that are no answer
    last, and in the order of the alphabet where the words do not say."""
    if round_ := round_the_compass(words):
        return round_
    found = in_order(tuple(words))
    rest = [] if found is not None or not all(isinstance(w, str) for w in words) else [w for w in words if _OTHER.match(w.strip())]
    if rest:                                    # Bronze, Silver, Gold and Other
        found = in_order(tuple(w for w in words if w not in rest))
    if found is None:
        # Finance, Library, then Other, None of these and Don't know: a reader looks for those at the end
        codes = all(isinstance(w, str) and len(w.strip()) <= 3 for w in words)          # NA is Namibia among FR and GB
        last = lambda w: 0 if not isinstance(w, str) or codes else 3 if NO_ANSWER.search(w.strip().casefold().replace("’", "'")) else 2 if _NONE_OF_THEM.match(w.strip()) else 1 if _OTHER.match(w.strip()) else 0
        return sorted(words, key=lambda w: (last(w), w)) if any(last(w) == 0 for w in words) else sorted(words)
    return [*found.steps, *rest, *found.beside, *(w for w in words if not w.strip())]


_PERIOD = re.compile(rf"(?:(?:\d{{1,2}}[-/ ])?{_MONTH}(?:[-/ ]'?\d{{2,4}})?|(?:week|day|month|year|wave|round|quarter|q)\s?\d{{1,3}})", re.IGNORECASE)


def one_after_another(words: list[str]) -> bool:
    """1 Dec, 2 Dec and 3 Dec, Week 1 and Week 2, or Aut, Spr and Sum: words for when, whose
    order the words themselves give."""
    return len(words) > 1 and (terms(words) is not None or all(_PERIOD.fullmatch(w.strip()) for w in words) and in_order(tuple(words)) is not None)


_WHEN = re.compile(r"before|after|\bpre|\bpost|baseline|follow|start|begin|\bend|first|second|third|last|again|\bnow\b|\bthen\b|week|month|\bday|daily|year|hour|minute|morning|noon|evening|night|spring|summer|autumn|winter|visit(?!s\b|ors?\b)|wave|round|time|trial|session|"
                   r"occasion|stage|phase|final|\bmid|initial|earl(y|ier)|late(r|st)?\b|\bold\b|\bnew\b|current|previous|past|present|today|yesterday|\btest|\bre-?\w*test|term|quarter|entry|exit|admission|discharge|arriv|depart|intake|outcome|\bin(put)?\b|\bout(put)?\b|"
                   r"\b(jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec|mon|tue|wed|thu|fri|sat|sun)[a-z]*\b", re.I)


_FIGURE_AND_TIME = re.compile(r"\b\d+ ?(h|hrs?|d|w|wks?|m|mths?|mos?|yrs?|y|mins?|s|secs?)\b|\b(t|w|wk|d|v|m|q|y|p|s|r|h|yr|fu)\d+\b|\b(19|20)\d\d\b|\d$", re.I)


_IN_UNITS = re.compile(r"\s*\([^()]*\)$")


_IS_ASKED = re.compile(r"\?\s*$|^(?:q\d+\w?[.:)]?\s*)?(?:how|what|which|who|when|where|why|do|does|did|is|are|have|has|would|could|can|please|rate|rank|thinking|to what|overall|in the|on a)\b|(?:\S+\s+){7}", re.I)


def of_one_thing(labels: list[str]) -> tuple[str, list[str]]:
    """What several measures are all of, and what is left to call each: score,
    with Baseline and Month 3, of "score: Baseline" and "score: Month 3", as a
    file laid out with a column for each time has them. "" where they are not,
    or what they begin with is a question and no name of a thing."""
    parts = next((p for p in ([label.rsplit(between, 1) for label in labels] for between in (": ", " - ")) if all(len(x) == 2 for x in p)), [])
    if len(labels) > 1 and parts and not _IS_ASKED.search(parts[0][0]) and all(len(p) == 2 and p[1].strip() for p in parts) and len({p[0] for p in parts}) == 1 and len({p[1] for p in parts}) == len(parts):
        return parts[0][0], [p[1] for p in parts]
    return "", list(labels)


# Microsoft Forms has a full stop and no space: How useful was each session?.Keynote
_BETWEEN_THEM = re.compile(r" [-\u2013\u2014] |: |\?\.\s?|(?<=[a-z)])\.(?=[A-Z]|$)|\?\s+(?:[-\u2013\u2014/]\s+)?")
_IN_SQUARES = re.compile(r"^(.*\S)\s*\[([^\[\]]+)\]$")


def one_question(labels: list[str]) -> tuple[str, list[str]]:
    """The question that several labels all begin with, and what each asks of
    it: How much do you agree?, with The staff were kind and The room was
    clean, as every survey program heads a grid. "" where there is none."""
    none = "", list(labels)
    if len(labels) < 2 or len(set(labels)) < len(labels):
        return none
    if all(boxed := [_IN_SQUARES.match(x) for x in labels]):
        stems, parts = {m[1] for m in boxed}, [m[2].strip() for m in boxed]
        stem = stems.pop() if len(stems) == 1 else ""
    else:
        shared = os.path.commonprefix(labels)
        if not (at := list(_BETWEEN_THEM.finditer(shared))):
            return none
        stem, parts = shared[:at[-1].start() + (at[-1][0][0] == "?")].strip(), [x[at[-1].end():].strip() for x in labels]
    if len(stem.split()) < 2 or len(set(parts)) < len(parts) or not all(re.search(r"[^\W\d_]", p) for p in parts):
        return none
    return stem, parts


_WHEN_ASKED = re.compile(r"\b(?:(?:before|prior to|after|following|during|at the (?:start|beginning|end) of)\b(?: [\w'’-]+){0,4}?(?=\s*(?:[,?:;(]|$)| (?:how|what|did|do|were|are|was|is|would|have|had|could|can|i|you|my|your)\b)|(?:right )?now\b|today\b|at present\b|currently\b)", re.I)
_TENSES = {"was", "were", "is", "are", "am", "do", "does", "did", "have", "had", "has", "be", "been", "feel", "felt", "would", "will", "you", "i"}


def asked_again(labels: list[str]) -> tuple[str, list[str]]:
    """One question asked before something and again after it: how confident
    are you?, with Before the session and After the session, of "Before the
    session, how confident were you?" and "After the session, how confident
    are you?". "" where they are not."""
    none = "", list(labels)
    found = [list(_WHEN_ASKED.finditer(x)) for x in labels]
    if len(labels) < 2 or not all(len(f) == 1 for f in found):
        return none
    parts = [re.sub(r"^[A-Z]{3,}\b", lambda m: m[0].lower(), f[0][0].strip()) for f in found]           # BEFORE the course
    rest = [" ".join(re.sub(r"[\s,]+(?=[?,.])", "", x[:f[0].start()] + x[f[0].end():]).split()).strip(" ,;:-\u2013\u2014") for x, f in zip(labels, found)]
    asked = {tuple(w[:4] for w in re.findall(r"\w+", x.lower()) if w not in _TENSES) for x in rest}
    if len(asked) != 1 or len(rest[0].split()) < 3 or len({p.lower() for p in parts}) < len(parts):
        return none
    stem = max(reversed(rest), key=lambda x: bool(re.search(r"\b(?:is|are|am|do|does)\b", x, re.I)))              # as it is asked today
    return stem[0].upper() + stem[1:], [p[0].upper() + p[1:] for p in parts]


_IN_ENDS = re.compile(r"^(.*\S)\s*[(\[]([^()\[\]]+)[)\]]$")
_PIECES = re.compile(r"[^\W\d_]+|\d+")
_FOLLOW_UP = re.compile(r"follow[ _-]?up", re.I)
_FIRST_TIME = re.compile(r"\b(before|pre|baseline|first|start|initial|entry|t ?[01]|w(ave)? ?1|time ?1|1)\b", re.I)


def asked_twice(words: list[str]) -> tuple[list[tuple[int, int]], list[str], list[str]] | None:
    """Several questions that were each asked at the same two times, as
    "Confidence (before)" and "Confidence (after)" or pre_mood, pre_sleep,
    post_mood and post_sleep: the places of each pair, the earlier first,
    what each question is, and what the two times are called."""
    def whole(w: str) -> tuple[str, str]:
        return w, ""

    def in_ends(w: str) -> tuple[str, str]:
        m = _IN_ENDS.match(w)
        return (m[1], m[2].strip()) if m else whole(w)

    def at_an_end(w: str, last: bool) -> tuple[str, str]:
        found = list(_PIECES.finditer(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", w)))
        said = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", w)
        if len(found) < 2:
            return whole(w)
        m = found[-1] if last else found[0]
        if m[0].isdigit() and not last and m.end() < len(said) and said[m.end()].isalpha():
            return whole(w)
        if last and m[0].isdigit() and found[-2][0].lower() in ("t", "w", "wave", "time", "week", "month", "year") and len(found) > 2:         # mood_t1
            return said[:found[-2].start()].strip(" _-.:,"), said[found[-2].start():m.end()]
        if not last and len(found) > 2 and found[1][0].isdigit() and m[0].lower() in ("t", "w", "wave", "time", "week", "month", "year"):        # T1 mood
            return said[found[1].end():].strip(" _-.:,"), said[m.start():found[1].end()]
        return (said[:m.start()] if last else said[m.end():]).strip(" _-.:,"), m[0]

    words = [_FOLLOW_UP.sub("followup", w) for w in words]
    for cut in (in_ends, lambda w: at_an_end(w, True), lambda w: at_an_end(w, False)):
        parts = [cut(w) for w in words]
        for some in (parts, [p if p[1] and _WHEN.search(p[1]) else whole(w) for p, w in zip(parts, words)]):         # mood beside mood_after
            tags = list({text_key(t): t for _, t in some}.values())
            if len(tags) != 2 or all(t.isdigit() and len(t) < 4 for t in tags) or not (all(not t or _WHEN.search(t) or _FIGURE_AND_TIME.search(t) for t in tags) or by_when(tags)):
                continue
            of: dict[str, dict[str, int]] = {}
            for i, (stem, tag) in enumerate(some):
                of.setdefault(text_key(stem), {}).setdefault(text_key(tag), i)
            if not all(len(x) == 2 for x in of.values()) or 2 * len(of) != len(words) or "" in of:
                continue
            turn = by_when(tags) or sorted(tags, key=lambda t: not _FIRST_TIME.search(t) if t else bool(_FIRST_TIME.search(next(x for x in tags if x))))
            one, two = (text_key(t) for t in turn)
            pairs = [(x[one], x[two]) for x in of.values()]
            return pairs, [some[i][0] for i, _ in pairs], [t[:1].upper() + t[1:] if t != "followup" else "Follow-up" for t in turn]
    if len(words) > 40:
        return None
    pairs, stems, tags = [], [], []                     # Before the session, how confident were you?
    for i, w in enumerate(words):
        for j in range(i + 1, len(words)):
            stem, parts = asked_again([w, words[j]])
            if stem:
                turn = by_when(parts) or parts
                pairs.append((i, j) if turn[0] == parts[0] else (j, i))
                stems.append(stem)
                tags.append(tuple(turn))
    return (pairs, stems, list(tags[0])) if pairs and 2 * len(pairs) == len(words) and len({x for p in pairs for x in p}) == len(words) and len(set(tags)) == 1 else None


_AGED_BETWEEN = re.compile(r"\bage[ds]?\b\W*(?:\d{1,3} ?(?:-|–|to|and) ?\d{1,3}\b|\d{1,3} ?(?:\+|plus\b|(?:and|or) (?:over|older|above|under|younger|below)\b)|(?:under|over|below|above) \d{1,3}\b)"
                           r"|\b(?:under|over)[ -]\d{1,3}s\b", re.I)


def side_by_side(words: list[str]) -> bool:
    """Red and Blue, or Labour, Conservative and Green: things set beside one
    another for the same cases, where nothing in the names says when."""
    if len({m[0] if (m := _IN_UNITS.search(w)) else "" for w in words}) == 1:                  # Right (logMAR) and Left (logMAR), which is no March
        words = [_IN_UNITS.sub("", w) for w in words]
    said = [re.sub(r"(?<=[a-z])(?=[A-Z])", " ", w).replace("_", " ") for w in words]
    if len(set(said)) > 1 and all(_AGED_BETWEEN.search(w) for w in said):                      # Aged 16-24 and Aged 25-49 are other people. Age 7 and Age 11 are the same ones, later
        return True
    if found := taken_again(words):                             # WT 1 to WT 3 beside KO 1 to KO 3
        return side_by_side(list(found))
    # H4K12ac is a name with figures in it. T1 and T2, 3m and 6m, or Score 1 and Score 2 may be times.
    apart = {re.sub(r"[\d\W_]+", "", w).casefold() for w in said}
    numbered = any(any(c.isdigit() for c in w) for w in said) and (len(apart) < len(said) or "" in apart or any(_FIGURE_AND_TIME.search(w) for w in said))
    return len(set(said)) > 1 and not numbered and not any(_WHEN.search(w) for w in said) and not one_after_another(said) and in_order(tuple(said)) is None


_READING = re.compile(r"(.*?[^\W\d_])[\s_.\-]*(?:\b|_)(?:rep(?:licate|eat)?|reading|run|attempt|measurement)?[\s_.\-]*#?(\d{1,2})", re.I)
_A_NUMBERED_TIME = re.compile(r"(?:^|[^a-z])(t|w|d|m|q|h|week|day|month|year|yr|wave|round|visit|session|time|hour|hr|min|minute|quarter|phase|stage|term|step|item|question|no|age|year ?group)$", re.I)


def of_the_same(word: str, words: list[str]) -> tuple[str, list[int]] | None:
    """What a reading is one of, and where all of them are, in turn: Titre 1
    (cm3) is the first of Titre 1, 2 and 3. Week 1 and Item 1 are something else."""
    def taken(w: str):
        bare, unit = re.fullmatch(r"(.*?)\s*(\([^()]*\))?", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", w.strip())).groups()
        m = _READING.fullmatch(bare)
        return (m[1].replace("_", " ").strip(), unit, int(m[2])) if m and not _A_NUMBERED_TIME.search(m[1]) else None

    if not (this := taken(word)):
        return None
    at = {one[2]: i for i, w in enumerate(words) if (one := taken(w)) and one[:2] == this[:2]}
    return (this[0], [at[k] for k in sorted(at)]) if 2 <= len(at) <= 6 and sorted(at) == list(range(1, len(at) + 1)) else None


def taken_again(words: list[str]) -> dict[str, list[int]] | None:
    """The same few readings taken again of each of several things: WT_1, WT_2,
    WT_3, KO_1, KO_2 and KO_3 are three of WT and three of KO. Where each
    word is, by the thing it is a reading of. Week 1 and HR visit 2 are times."""
    found: dict[str, dict[int, int]] = {}
    for i, w in enumerate(words):
        m = _READING.fullmatch(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", w.strip()))
        if not m or _A_NUMBERED_TIME.search(m[1]) or int(m[2]) in (one := found.setdefault(m[1].replace("_", " ").strip(), {})):
            return None
        one[int(m[2])] = i
    sizes = {len(x) for x in found.values()}
    if len(found) < 2 or min(sizes) < 2 or any(sorted(x) != list(range(1, len(x) + 1)) for x in found.values()):
        return None
    return {k: [x[i] for i in sorted(x)] for k, x in found.items()}


SCALE_SAID = re.compile(r"[(\[]\s*(\d{1,2})\s*(?:[-\u2013\u2014]|to)\s*(\d{1,2})\s*[)\]]|\b(?:from|scale of)\s+(\d{1,2})\s+to\s+(\d{1,2})\b|\b(\d{1,2})\s*(?:[-\u2013\u2014]|to)\s*(\d{1,2})\s+scale\b", re.IGNORECASE)
WOULD_RECOMMEND = re.compile(r"\b[ec]?nps\b|\bpromoter\b|\blikel\w* .*\brecommend|\brecommend .*\b(friend|colleague|famil)", re.I)          # a question made to be told as a Net Promoter Score


def ends_in_words(question: str) -> tuple[float, float] | None:
    """The ends of a scale that a question names itself, such as "How likely
    are you to recommend us? (0-10)" or "on a scale of 1 to 7". Only a range
    in brackets, after "from" or beside "scale" is taken: "Children aged 0
    to 10" is not one."""
    found = SCALE_SAID.search(question or "")
    if not found:
        return None
    low, high = (float(x) for x in found.groups() if x is not None)
    return (low, high) if low in (0, 1) and 2 <= high - low <= 10 else None
