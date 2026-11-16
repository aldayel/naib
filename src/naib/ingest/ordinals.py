"""Parse and render Arabic article ordinals.

The source JSONL stores truncated labels such as ``الحادية`` for article 11 or 21, so the
parser reads the full heading from the article text first and only falls back to the stored
label.  The grammar is additive: ``الحادية والعشرون`` is 1 + 20, and
``الثالثة والأربعون بعد المائتين`` is 3 + 40 + 200.
"""

from __future__ import annotations

import re

from naib.text.normalize import normalize

_UNITS: dict[str, int] = {
    "الاولي": 1,
    "الاول": 1,
    "الواحد": 1,
    "الواحده": 1,
    "الحاديه": 1,
    "الحادي": 1,
    "الثانيه": 2,
    "الثاني": 2,
    "الثالثه": 3,
    "الثالث": 3,
    "الرابعه": 4,
    "الرابع": 4,
    "الخامسه": 5,
    "الخامس": 5,
    "الخاميه": 5,
    "السادسه": 6,
    "السادس": 6,
    "السابعه": 7,
    "السابع": 7,
    "الثامنه": 8,
    "الثامن": 8,
    "التاسعه": 9,
    "التاسع": 9,
    "العاشره": 10,
    "العاشر": 10,
    "عشره": 10,
    "عشر": 10,
}

_TENS: dict[str, int] = {
    "العشرون": 20,
    "العشرين": 20,
    "الثلاثون": 30,
    "الثلاثين": 30,
    "الاربعون": 40,
    "الاربعين": 40,
    "الخمسون": 50,
    "الخمسين": 50,
    "الستون": 60,
    "الستين": 60,
    "السبعون": 70,
    "السبعين": 70,
    "الثمانون": 80,
    "الثمانين": 80,
    "التسعون": 90,
    "التسعين": 90,
}

_HUNDREDS: dict[str, int] = {
    "المائه": 100,
    "المئه": 100,
    "مائه": 100,
    "مئه": 100,
    "المائتان": 200,
    "المئتان": 200,
    "مائتان": 200,
    "مئتان": 200,
    "المائتين": 200,
    "المئتين": 200,
    "المائ": 200,
    "المالتين": 200,
    "الاربعمائه": 400,
    "الخمسمائه": 500,
    "خمسمائه": 500,
    "الستمائه": 600,
    "ستمائه": 600,
    "السبعمائه": 700,
    "سبعمائه": 700,
    "الثمانمائه": 800,
    "ثمانمائه": 800,
    "التسعمائه": 900,
    "تسعمائه": 900,
    "الثلاثمائه": 300,
    "ثلاثمائه": 300,
}

_DIGITS_RE = re.compile(r"[0-9]+")
_PREFIX_RE = re.compile(r"^(?:ال)?ماد(?:ه|تان|تين)\s*")
_ARTICLE_SUFFIX_RE = re.compile(r"\s+من\s+.*$")
_MARKER_RE = re.compile(r"\s*(?:\(?\s*مكرر(?:ه)?\s*\)?|\[\s*مضاف(?:ه)?\s*\])\s*$")
_SPLIT_RE = re.compile(r"\s+و\s*|\s+|(?<=\S)و(?=ال)")

_FORMAT_UNITS = {
    1: "الاولي",
    2: "الثانيه",
    3: "الثالثه",
    4: "الرابعه",
    5: "الخامسه",
    6: "السادسه",
    7: "السابعه",
    8: "الثامنه",
    9: "التاسعه",
    10: "العاشره",
}
_FORMAT_TENS = {
    20: "العشرون",
    30: "الثلاثون",
    40: "الاربعون",
    50: "الخمسون",
    60: "الستون",
    70: "السبعون",
    80: "الثمانون",
    90: "التسعون",
}


def parse_article_number(label: str | None) -> int | None:
    """Return the integer article number in ``label``, or ``None`` when it cannot be parsed."""
    if not label:
        return None

    text = normalize(label)
    digits = _DIGITS_RE.search(text)
    if digits:
        return int(digits.group(0))

    text = _PREFIX_RE.sub("", text)
    text = _ARTICLE_SUFFIX_RE.sub("", text)
    while _MARKER_RE.search(text):
        text = _MARKER_RE.sub("", text)
    text = text.strip(" .:()[]،؛")

    total = 0
    for token in _SPLIT_RE.split(text):
        token = token.strip(" .:()[]،؛")
        if not token or token == "بعد":
            continue
        if token in _HUNDREDS:
            total += _HUNDREDS[token]
        elif token in _TENS:
            total += _TENS[token]
        elif token in _UNITS:
            total += _UNITS[token]
        else:
            return None
    return total or None


def format_article_number(number: int) -> str:
    """Render ``number`` as the feminine ordinal used after ``المادة`` (1 to 300)."""
    if not 1 <= number <= 300:
        raise ValueError("article number must be between 1 and 300")

    if number <= 10:
        return _FORMAT_UNITS[number]
    if number < 20:
        return f"{_FORMAT_UNITS[number - 10]} عشره"
    if number < 100:
        tens, unit = divmod(number, 10)
        if unit == 0:
            return _FORMAT_TENS[tens * 10]
        return f"{_FORMAT_UNITS[unit]} و{_FORMAT_TENS[tens * 10]}"
    if number == 100:
        return "المائه"
    if number < 200:
        return f"المائه و{format_article_number(number - 100)}"
    if number == 200:
        return "المائتان"
    if number < 300:
        return f"المائتان و{format_article_number(number - 200)}"
    return "الثلاثمائه"
