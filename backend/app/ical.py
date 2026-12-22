"""Builds an iCalendar (RFC 5545) feed of a user's cards, no HTTP concerns.

Every date is an all-day event that repeats yearly. A date with a known year
starts on that year, so calendar apps don't show it before it first happened;
one without starts in a fixed leap reference year."""

from datetime import date, datetime, timedelta, timezone

from .events_logic import _today, occurrences_between
from .lunar import format_lunar_zh
from .models import Person

# Leap, so a Feb 29 date with no year is still a valid DTSTART.
REFERENCE_YEAR = 2000
REFRESH_INTERVAL = "PT12H"
# Rolling horizon for lunar VEVENT expansion (RFC 5545 RRULE cannot express
# Chinese lunar recurrence natively across calendar clients).
LUNAR_PAST_YEARS = 1
LUNAR_FUTURE_YEARS = 10


def escape_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
    )


def fold_line(line: str) -> str:
    """Folds at 75 octets (not characters), never inside a UTF-8 sequence.
    Continuation lines start with a space, which counts toward their 75."""
    out = []
    current = ""
    size = 0
    limit = 75
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > limit:
            out.append(current)
            current, size, limit = " ", 1, 75
        current += char
        size += width
    out.append(current)
    return "\r\n".join(out)


def _stamp(value) -> str:
    if value is None:
        value = datetime.now(timezone.utc)
    elif value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _recurrence_rule(event) -> str:
    interval, unit = event.event_type.interval, event.event_type.unit
    every = f";INTERVAL={interval}" if interval > 1 else ""
    if unit == "day":
        return f"FREQ=DAILY{every}"
    if unit == "week":
        return f"FREQ=WEEKLY{every}"
    if unit == "month":
        if event.day > 28:
            # Days past the end of a short month fall back to its last day.
            return f"FREQ=MONTHLY{every};BYMONTHDAY={event.day},-1;BYSETPOS=1"
        return f"FREQ=MONTHLY{every}"
    if event.month == 2 and event.day == 29:
        # Candlr shows Feb 29 on Feb 28 in non-leap years, so the feed does
        # the same: the last of the two candidate days that exists that year.
        return f"FREQ=YEARLY{every};BYMONTH=2;BYMONTHDAY=28,29;BYSETPOS=-1"
    return f"FREQ=YEARLY{every}"


def _lunar_event_lines(person: Person, event, user_id: int, today: date | None = None) -> list[str]:
    today = today or _today()
    start_window = date(max(1900, today.year - LUNAR_PAST_YEARS), 1, 1)
    end_window = date(min(2100, today.year + LUNAR_FUTURE_YEARS), 12, 31)
    occurrences = occurrences_between(
        event.month,
        event.day,
        start_window,
        end_window,
        year=event.year if event.year_known else None,
        interval=event.event_type.interval,
        unit=event.event_type.unit,
        is_lunar=True,
        is_leap_month=bool(event.is_leap_month),
    )
    lunar_label = format_lunar_zh(event.month, event.day, is_leap=bool(event.is_leap_month))
    summary = f"{person.name}'s {event.event_type.name} ({lunar_label})"
    desc_parts = [format_lunar_zh(event.month, event.day, event.year if event.year_known else None, bool(event.is_leap_month))]
    if event.notes:
        desc_parts.append(event.notes)
    description = "\n\n".join(desc_parts)
    location = (
        ", ".join(part.strip() for part in person.address.splitlines() if part.strip())
        if person.address
        else None
    )
    stamp = _stamp(event.created_at)
    lines: list[str] = []
    for occ in occurrences:
        end = occ + timedelta(days=1)
        lines += [
            "BEGIN:VEVENT",
            f"UID:candlr-{user_id}-event-{event.id}-{occ:%Y%m%d}@candlr",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{occ:%Y%m%d}",
            f"DTEND;VALUE=DATE:{end:%Y%m%d}",
            f"SUMMARY:{escape_text(summary)}",
        ]
        if location:
            lines.append(f"LOCATION:{escape_text(location)}")
        lines.append(f"DESCRIPTION:{escape_text(description)}")
        lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    return lines


def _event_lines(person: Person, event, user_id: int, today: date | None = None) -> list[str]:
    if getattr(event, "is_lunar", False):
        return _lunar_event_lines(person, event, user_id, today=today)
    year = event.year if event.year_known and event.year else REFERENCE_YEAR
    start = date(year, event.month, event.day)
    end = start + timedelta(days=1)
    rule = _recurrence_rule(event)
    summary = f"{person.name}'s {event.event_type.name}"
    lines = [
        "BEGIN:VEVENT",
        f"UID:candlr-{user_id}-event-{event.id}@candlr",
        f"DTSTAMP:{_stamp(event.created_at)}",
        f"DTSTART;VALUE=DATE:{start:%Y%m%d}",
        f"DTEND;VALUE=DATE:{end:%Y%m%d}",
        f"RRULE:{rule}",
        f"SUMMARY:{escape_text(summary)}",
    ]
    if person.address:
        lines.append(f"LOCATION:{escape_text(', '.join(part.strip() for part in person.address.splitlines() if part.strip()))}")
    if event.notes:
        lines.append(f"DESCRIPTION:{escape_text(event.notes)}")
    lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    return lines


def build_calendar(people: list[Person], user_id: int, today: date | None = None) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Candlr//Birthday Calendar//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Candlr",
        f"REFRESH-INTERVAL;VALUE=DURATION:{REFRESH_INTERVAL}",
        f"X-PUBLISHED-TTL:{REFRESH_INTERVAL}",
    ]
    for person in sorted(people, key=lambda p: p.name.lower()):
        for event in person.events:
            lines += _event_lines(person, event, user_id, today=today)
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold_line(line) for line in lines) + "\r\n"
