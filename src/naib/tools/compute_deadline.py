"""compute_deadline: statutory period arithmetic in the Hijri and Gregorian calendars.

Counting convention (stated in every result so the lawyer can check it against the governing
article): the day of the event is not counted, the period ends at the end of its last day,
and a last day that is a weekly rest day or a recorded official holiday moves to the next
working day.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field

from naib.text.hijri import (
    add_gregorian_months,
    add_hijri_months,
    format_hijri,
    gregorian_to_hijri,
    hijri_to_gregorian,
    parse_date,
)
from naib.tools.base import ToolContext, ToolInput, ToolResult, error_result

HOLIDAYS_PATH = Path(__file__).parents[3] / "data" / "holidays.yaml"
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_WEEKDAYS_AR = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")

DESCRIPTION = """Computes the last day of a legal period in both the Hijri (Umm al-Qura) and Gregorian calendars.
Use when: any deadline or period must be stated, e.g. an appeal period counted from a judgment date. Do not use when: you only need to convert a date you will not add a period to (still allowed with period 0). Never do date arithmetic yourself.
Arguments: event_date — the starting event as YYYY-MM-DD, e.g. "1444-03-14"; calendar — "hijri" or "gregorian", the calendar of event_date and of month/year periods; period — a non-negative integer, e.g. 30; unit — "days" | "months" | "years"; business_days — true to count only working days (Sunday-Thursday, minus recorded holidays), valid with unit "days".
Returns: due_date_hijri, due_date_gregorian, weekday_ar, rolled_forward (true when the last day fell on a rest day or holiday), steps[] (the arithmetic, in order), warnings[] (e.g. Eid holiday span not recorded for that year), convention.
Errors: invalid_date (fix the format or the calendar), unsupported_combination (business_days needs unit days), out_of_range (Umm al-Qura data covers 1343-1500 AH)."""


class Input(ToolInput):
    event_date: str = Field(description="Event date, YYYY-MM-DD.", max_length=20)
    period: int = Field(ge=0, le=20000, description="Length of the period.")
    unit: Literal["days", "months", "years"] = Field(description="Unit of the period.")
    calendar: Literal["hijri", "gregorian"] = Field(description="Calendar of the date and unit.")
    business_days: bool = Field(default=False, description="Count only working days.")


@dataclass(frozen=True)
class Holidays:
    weekend: frozenset[int]
    fixed_gregorian: tuple[dict[str, Any], ...]
    fixed_hijri: tuple[dict[str, Any], ...]
    announced: dict[int, tuple[dict[str, Any], ...]]

    def name(self, day: date) -> str | None:
        """Return the holiday name of ``day``, or None for a normal day."""
        for item in self.fixed_gregorian:
            if (day.month, day.day) == (item["month"], item["day"]) and day.year >= item[
                "from_year"
            ]:
                return str(item["name"])
        hijri = gregorian_to_hijri(day)
        for span in self.announced.get(hijri[0], ()):
            if date.fromisoformat(span["start"]) <= day <= date.fromisoformat(span["end"]):
                return str(span["name"])
        for item in self.fixed_hijri:
            if (hijri[1], hijri[2]) == (item["month"], item["day"]):
                return str(item["name"])
        return None

    def is_working(self, day: date) -> bool:
        return day.weekday() not in self.weekend and self.name(day) is None


@lru_cache
def load_holidays(path: Path = HOLIDAYS_PATH) -> Holidays:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Holidays(
        weekend=frozenset(_WEEKDAYS.index(name) for name in raw["weekend"]),
        fixed_gregorian=tuple(raw.get("fixed_gregorian", ())),
        fixed_hijri=tuple(raw.get("fixed_hijri", ())),
        announced={int(y): tuple(spans) for y, spans in (raw.get("announced_spans") or {}).items()},
    )


def _both(day: date) -> str:
    return f"{format_hijri(gregorian_to_hijri(day))} هـ ({day.isoformat()} م)"


def _eid_warnings(start: date, end: date, holidays: Holidays) -> list[str]:
    """Warn when the period touches an Eid whose official holiday span is not recorded."""
    warnings: list[str] = []
    day = start
    seen: set[tuple[int, int]] = set()
    while day <= end:
        year, month, hijri_day = gregorian_to_hijri(day)
        near_fitr = (month == 9 and hijri_day >= 25) or (month == 10 and hijri_day <= 7)
        near_adha = month == 12 and 5 <= hijri_day <= 15
        key = (year, 10 if near_fitr else 12)
        if (near_fitr or near_adha) and year not in holidays.announced and key not in seen:
            seen.add(key)
            eid = "عيد الفطر" if near_fitr else "عيد الأضحى"
            warnings.append(
                f"The official {eid} holiday span for {year} AH is not recorded in "
                "data/holidays.yaml; only the Eid day itself was treated as a holiday. "
                "Check the announced holiday before relying on this date."
            )
        day += timedelta(days=1)
    return warnings


def compute(args: Input, holidays: Holidays) -> dict[str, Any]:
    """Pure computation; raises ValueError / OverflowError on bad dates."""
    year, month, day = parse_date(args.event_date)
    event = (
        hijri_to_gregorian(year, month, day) if args.calendar == "hijri" else date(year, month, day)
    )
    steps = [f"Event date: {_both(event)}. The event day is not counted."]

    if args.business_days:
        due, counted = event, 0
        while counted < args.period:
            due += timedelta(days=1)
            if holidays.is_working(due):
                counted += 1
        steps.append(
            f"Counted {args.period} working days (Sunday-Thursday, holidays skipped): {_both(due)}."
        )
    elif args.unit == "days":
        due = event + timedelta(days=args.period)
        steps.append(f"Added {args.period} calendar days: {_both(due)}.")
    else:
        months = args.period * (12 if args.unit == "years" else 1)
        add = add_hijri_months if args.calendar == "hijri" else add_gregorian_months
        due = add(event, months)
        steps.append(
            f"Added {args.period} {args.calendar} {args.unit} "
            f"(a day past the end of the month becomes its last day): {_both(due)}."
        )

    last_day = due
    while not holidays.is_working(due):
        reason = holidays.name(due) or _WEEKDAYS_AR[due.weekday()]
        steps.append(f"{_both(due)} is not a working day ({reason}); moved to the next day.")
        due += timedelta(days=1)
    return {
        "event_date_hijri": format_hijri(gregorian_to_hijri(event)),
        "event_date_gregorian": event.isoformat(),
        "due_date_hijri": format_hijri(gregorian_to_hijri(due)),
        "due_date_gregorian": due.isoformat(),
        "weekday_ar": _WEEKDAYS_AR[due.weekday()],
        "rolled_forward": due != last_day,
        "steps": steps,
        "warnings": _eid_warnings(event, due, holidays),
        "convention": (
            "Event day excluded; a last day on Friday, Saturday or a recorded official "
            "holiday moves to the next working day. Confirm against the governing article."
        ),
    }


def run(ctx: ToolContext, args: Input) -> ToolResult:
    if args.business_days and args.unit != "days":
        return error_result("unsupported_combination", detail="business_days needs unit=days")
    try:
        return ToolResult(compute(args, load_holidays()))
    except OverflowError:
        return error_result("out_of_range", detail="supported range is 1343-1500 AH")
    except ValueError as error:
        return error_result("invalid_date", detail=str(error))
