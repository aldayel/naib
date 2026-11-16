"""Hijri (Umm al-Qura) and Gregorian date helpers built on the ``hijridate`` library."""

from __future__ import annotations

import calendar
import re
from datetime import date

from hijridate import Gregorian, Hijri  # type: ignore[attr-defined]

from naib.text.normalize import normalize

_DATE_RE = re.compile(r"^\s*([0-9]{1,4})\s*[-/]\s*([0-9]{1,2})\s*[-/]\s*([0-9]{1,4})\s*$")


def parse_date(value: str) -> tuple[int, int, int]:
    """Parse ``YYYY-MM-DD`` or ``DD/MM/YYYY`` (any digits, - or /) into (year, month, day)."""
    match = _DATE_RE.match(normalize(value))
    if match is None:
        raise ValueError("date must look like YYYY-MM-DD")
    first, month, last = (int(part) for part in match.groups())
    year, day = (first, last) if first > 31 else (last, first)
    return year, month, day


def hijri_to_gregorian(year: int, month: int, day: int) -> date:
    converted = Hijri(year, month, day).to_gregorian()
    return date(converted.year, converted.month, converted.day)


def gregorian_to_hijri(value: date) -> tuple[int, int, int]:
    converted = Gregorian(value.year, value.month, value.day).to_hijri()
    return converted.year, converted.month, converted.day


def hijri_month_length(year: int, month: int) -> int:
    return int(Hijri(year, month, 1).month_length())


def format_hijri(parts: tuple[int, int, int]) -> str:
    return f"{parts[0]:04d}-{parts[1]:02d}-{parts[2]:02d}"


def add_hijri_months(start: date, months: int) -> date:
    """Add Hijri months; a day past the end of the target month becomes its last day."""
    year, month, day = gregorian_to_hijri(start)
    index = (year * 12 + (month - 1)) + months
    year, month = divmod(index, 12)
    month += 1
    return hijri_to_gregorian(year, month, min(day, hijri_month_length(year, month)))


def add_gregorian_months(start: date, months: int) -> date:
    """Add Gregorian months with the same end-of-month rule."""
    index = start.year * 12 + (start.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))
