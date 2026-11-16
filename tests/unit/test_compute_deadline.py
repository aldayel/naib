# mypy: disable-error-code="index,union-attr,arg-type,attr-defined,operator,no-any-return,no-untyped-call,unused-ignore"
"""compute_deadline: calendar arithmetic, rest days, holidays and error results."""

from datetime import date

import pytest

from naib.text.hijri import (
    add_gregorian_months,
    add_hijri_months,
    gregorian_to_hijri,
    hijri_month_length,
    hijri_to_gregorian,
    parse_date,
)
from naib.tools.base import ToolContext
from naib.tools.compute_deadline import Holidays, Input, compute, load_holidays, run

HOLIDAYS = load_holidays()
NO_HOLIDAYS = Holidays(frozenset({4, 5}), (), (), {})


def due(event: str, period: int, unit: str, calendar: str, **extra: bool) -> dict[str, object]:
    return compute(
        Input(event_date=event, period=period, unit=unit, calendar=calendar, **extra),  # type: ignore[arg-type]
        HOLIDAYS,
    )


@pytest.mark.unit
@pytest.mark.parametrize("value", ["1444-03-14", "1444/03/14", "14/03/1444", "١٤٤٤-٠٣-١٤"])
def test_parse_date_accepts_common_forms(value: str) -> None:
    assert parse_date(value) == (1444, 3, 14)


@pytest.mark.unit
def test_parse_date_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        parse_date("غدا")


@pytest.mark.unit
@pytest.mark.parametrize(
    "day", [date(2022, 10, 10), date(2023, 4, 21), date(2024, 2, 29), date(2026, 11, 16)]
)
def test_gregorian_hijri_round_trip(day: date) -> None:
    assert hijri_to_gregorian(*gregorian_to_hijri(day)) == day


@pytest.mark.unit
def test_hijri_months_have_29_or_30_days() -> None:
    lengths = {hijri_month_length(1444, month) for month in range(1, 13)}

    assert lengths == {29, 30}


@pytest.mark.unit
def test_hijri_month_end_is_clamped() -> None:
    # Find a 30-day month followed by a 29-day month and add one month to its 30th day.
    month = next(
        m
        for m in range(1, 12)
        if hijri_month_length(1444, m) == 30 and hijri_month_length(1444, m + 1) == 29
    )
    start = hijri_to_gregorian(1444, month, 30)

    assert gregorian_to_hijri(add_hijri_months(start, 1)) == (1444, month + 1, 29)


@pytest.mark.unit
def test_hijri_months_roll_into_next_year() -> None:
    assert gregorian_to_hijri(add_hijri_months(hijri_to_gregorian(1444, 11, 10), 3)) == (
        1445,
        2,
        10,
    )


@pytest.mark.unit
def test_gregorian_month_end_is_clamped() -> None:
    assert add_gregorian_months(date(2023, 1, 31), 1) == date(2023, 2, 28)
    assert add_gregorian_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_gregorian_months(date(2023, 11, 30), 3) == date(2024, 2, 29)


@pytest.mark.unit
def test_thirty_days_from_a_hijri_date() -> None:
    result = due("1444-03-14", 30, "days", "hijri")

    assert result["event_date_gregorian"] == "2022-10-10"
    assert result["due_date_gregorian"] == "2022-11-09"
    assert result["due_date_hijri"] == "1444-04-15"
    assert result["rolled_forward"] is False


@pytest.mark.unit
def test_last_day_on_friday_moves_to_sunday() -> None:
    result = due("2022-11-01", 10, "days", "gregorian")  # 11 Nov 2022 is a Friday

    assert result["due_date_gregorian"] == "2022-11-13"
    assert result["weekday_ar"] == "الأحد"
    assert result["rolled_forward"] is True


@pytest.mark.unit
def test_last_day_on_saturday_moves_to_sunday() -> None:
    assert due("2022-11-02", 10, "days", "gregorian")["due_date_gregorian"] == "2022-11-13"


@pytest.mark.unit
def test_national_day_is_skipped() -> None:
    result = due("2024-09-13", 10, "days", "gregorian")  # 23 Sep 2024 is a Monday

    assert result["due_date_gregorian"] == "2024-09-24"
    assert any("اليوم الوطني" in step for step in result["steps"])  # type: ignore[union-attr]


@pytest.mark.unit
def test_founding_day_counts_only_from_2022() -> None:
    assert HOLIDAYS.name(date(2023, 2, 22)) == "يوم التأسيس"
    assert HOLIDAYS.name(date(2021, 2, 22)) is None


@pytest.mark.unit
def test_eid_day_is_a_holiday_and_span_warning_is_raised() -> None:
    eid = hijri_to_gregorian(1444, 10, 1)
    start = hijri_to_gregorian(1444, 9, 20)

    result = due(start.isoformat(), (eid - start).days, "days", "gregorian")

    assert result["due_date_gregorian"] > eid.isoformat()
    assert any("عيد الفطر" in warning and "1444" in warning for warning in result["warnings"])  # type: ignore[union-attr]


@pytest.mark.unit
def test_no_warning_far_from_any_eid() -> None:
    assert due("1444-03-14", 30, "days", "hijri")["warnings"] == []


@pytest.mark.unit
def test_business_days_skip_the_weekend() -> None:
    # Thursday 3 Nov 2022 + 3 working days = Sun 6, Mon 7, Tue 8.
    result = due("2022-11-03", 3, "days", "gregorian", business_days=True)

    assert result["due_date_gregorian"] == "2022-11-08"


@pytest.mark.unit
def test_business_days_skip_a_holiday_span() -> None:
    spans = {1444: ({"name": "إجازة", "start": "2022-11-06", "end": "2022-11-08"},)}
    holidays = Holidays(frozenset({4, 5}), (), (), spans)

    result = compute(
        Input(
            event_date="2022-11-03", period=1, unit="days", calendar="gregorian", business_days=True
        ),
        holidays,
    )

    assert result["due_date_gregorian"] == "2022-11-09"


@pytest.mark.unit
def test_zero_period_only_converts_and_rolls() -> None:
    result = compute(
        Input(event_date="2022-11-09", period=0, unit="days", calendar="gregorian"), NO_HOLIDAYS
    )

    assert result["due_date_gregorian"] == "2022-11-09"
    assert result["due_date_hijri"] == "1444-04-15"


@pytest.mark.unit
def test_years_in_each_calendar() -> None:
    assert due("1444-01-10", 1, "years", "hijri")["due_date_hijri"].startswith("1445-01-1")  # type: ignore[union-attr]
    assert due("2023-03-01", 5, "years", "gregorian")["due_date_gregorian"] == "2028-03-01"


@pytest.mark.unit
def test_result_is_deterministic_and_explains_itself() -> None:
    first, second = due("1444-03-14", 30, "days", "hijri"), due("1444-03-14", 30, "days", "hijri")

    assert first == second
    assert len(first["steps"]) >= 2 and "Event day excluded" in str(first["convention"])  # type: ignore[arg-type]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        (
            {"event_date": "1444-13-01", "period": 1, "unit": "days", "calendar": "hijri"},
            "invalid_date",
        ),
        (
            {"event_date": "nonsense", "period": 1, "unit": "days", "calendar": "hijri"},
            "invalid_date",
        ),
        (
            {"event_date": "1200-01-01", "period": 1, "unit": "days", "calendar": "hijri"},
            "out_of_range",
        ),
        (
            {
                "event_date": "1444-01-01",
                "period": 1,
                "unit": "months",
                "calendar": "hijri",
                "business_days": True,
            },
            "unsupported_combination",
        ),
    ],
)
def test_errors_are_structured_results(arguments: dict[str, object], error: str) -> None:
    result = run(ToolContext(session=None, aliases=None), Input(**arguments))  # type: ignore[arg-type]

    assert result.error == error
