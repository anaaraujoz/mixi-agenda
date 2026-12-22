"""Parse common pt-BR planner phrases into editable drafts, without side effects."""

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mixi.shared.pt_br import LOCALE

_WEEKDAYS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_DAY = re.compile(
    r"\b(?:(?:na|no|em|até(?: a| o)?)\s+)?"
    r"(?:(?:dia\s+)?(?P<numeric>\d{1,2}/\d{1,2}(?:/\d{4})?)|"
    r"(?P<relative>depois de amanhã|amanhã|hoje)|"
    r"(?:(?P<next>próxim[ao])\s+)?(?P<weekday>" + "|".join(_WEEKDAYS) + r")(?:-feira|(?=\s*[.,!?]?$)))\b",
    re.I,
)
_TIME = re.compile(
    r"\b(?:[àa]s?\s+)?(?P<hour>\d{1,2})"
    r"(?:(?:h|:)(?P<minutes>\d{2})|h|\s+horas?|(?=\s+da\s+(?:manhã|tarde|noite)))"
    r"(?:\s+da\s+(?P<period>manhã|tarde|noite))?\b",
    re.I,
)
_APPOINTMENT = re.compile(r"^(?:dentista|consulta|reunião|compromisso|entrevista|aula)\b", re.I)
# A second or malformed schedule must not be silently left in a ready draft.
_UNRESOLVED = re.compile(r"\d[/:]\d|\d+h\d*\b|\bàs\s+\d|\b(?:hoje|amanhã)\b", re.I)


def _resolve_date(match: re.Match, today: date) -> date:
    if numeric := match["numeric"]:
        day, month, year = map(int, numeric.split("/"))
        return date(year, month, day)
    if relative := match["relative"]:
        days = {"hoje": 0, "amanhã": 1, "depois de amanhã": 2}[relative.lower()]
    else:
        target = _WEEKDAYS.index(match["weekday"].lower())
        days = (target - today.weekday()) % 7
        if match["next"] and days == 0:
            days = 7
    return today + timedelta(days=days)


def parse_capture(*, text: str, capture_source: str, locale: str, reference_time: str,
                  timezone: str, default_reminder_minutes: int) -> dict:
    """Consume the validated quick-capture body and the account's reminder setting."""
    if locale != LOCALE or capture_source not in ("text", "voice_transcript"):
        raise ValueError("VALIDATION_ERROR")
    try:
        reference = datetime.fromisoformat(reference_time)
        if reference.tzinfo is None:
            raise ValueError
        zone = ZoneInfo(timezone)
        today = reference.astimezone(zone).date()
    except (ValueError, ZoneInfoNotFoundError, OverflowError):
        raise ValueError("VALIDATION_ERROR") from None

    check = {"parsed": False, "failure_reason": "CHECK_SCHEDULE"}
    title = text.strip()
    clock = None
    day = None
    try:
        if match := _TIME.search(title):
            hour = int(match["hour"])
            if period := match["period"]:
                if not 1 <= hour <= 12:
                    return check
                hour = hour % 12 + (0 if period.lower() == "manhã" else 12)
            clock = time(hour, int(match["minutes"] or 0))
            title = title[:match.start()] + title[match.end():]
        if match := _DAY.search(title):
            day = _resolve_date(match, today)
            title = title[:match.start()] + title[match.end():]
    except (ValueError, OverflowError):
        return check
    if _UNRESOLVED.search(title) or _DAY.search(title):
        return check
    if day or clock:
        title = title.strip(" \t.,")
    if not any(c.isalpha() for c in title):
        return {"parsed": False, "failure_reason": "UNRECOGNIZED_INPUT"}

    if _APPOINTMENT.match(title):
        if not (day and clock):
            return check
        start = datetime.combine(day, clock, tzinfo=zone)
        # A repeated or skipped wall time needs an explicit correction.
        if start.utcoffset() != start.replace(fold=1).utcoffset():
            return check
        draft = dict(kind="appointment", title=title, starts_at=start.isoformat(),
                     time_zone=timezone, reminder_minutes=default_reminder_minutes)
    else:
        draft = dict(kind="task", title=title, due_date=day.isoformat() if day else None,
                     local_scheduled_time=clock.isoformat(timespec="minutes") if clock else None)
    return {"parsed": True, "draft": draft}
