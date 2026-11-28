"""Turn spoken day words (English or German) into real dates."""
import re
from datetime import date, timedelta

WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    "montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5,
    "sonnabend": 5, "sonntag": 6,
}
MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "januar": 1, "jänner": 1, "februar": 2, "märz": 3, "maerz": 3, "mai": 5, "juni": 6, "juli": 7,
    "oktober": 10, "dezember": 12,
}
WEEK_DAYS = 7


def _words(text: str) -> str:
    return " " + re.sub(r"[^\wäöüß\-]+", " ", text.lower()) + " "


def _has(words: str, *options: str) -> bool:
    return any(f" {option} " in words for option in options)


def _next_weekday(today: date, weekday: int, skip_today: bool = False) -> date:
    offset = (weekday - today.weekday()) % 7
    if offset == 0 and skip_today:
        offset = 7
    return today + timedelta(offset)


def _named_date(words: str, today: date) -> date | None:
    """'5 December', '5. Dezember', 'December 5'. The next such date from today."""
    month_names = "|".join(MONTHS)
    match = re.search(rf" (\d{{1,2}})\.? ({month_names}) ", words) or re.search(
        rf" ({month_names}) (\d{{1,2}})(?:st|nd|rd|th)? ", words
    )
    if not match:
        return None
    first, second = match.groups()
    day_number, month = (int(first), MONTHS[second]) if first.isdigit() else (int(second), MONTHS[first])
    try:
        candidate = date(today.year, month, day_number)
        if candidate < today:
            candidate = date(today.year + 1, month, day_number)
    except ValueError:
        return None
    return candidate


def resolve_days(phrase: str | None, today: date) -> list[date]:
    """Return the dates a phrase means. An empty list means it is not understood.

    No phrase means today. 'Weekend' is Saturday and Sunday (only Sunday on a Sunday).
    'Week' or 'next 7 days' is today and the 6 days after it.
    """
    if phrase is None or not str(phrase).strip():
        return [today]
    text = str(phrase).strip()
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if iso:
        try:
            return [date(*map(int, iso.groups()))]
        except ValueError:
            return []
    words = _words(text)
    for greeting in (" guten morgen ", " good morning ", " moin "):
        words = words.replace(greeting, " ")
    if _has(words, "weekend", "wochenende"):
        saturday = _next_weekday(today, 5)
        sunday = _next_weekday(today, 6)
        return [sunday] if today.weekday() == 6 else [saturday, sunday]
    if (
        _has(words, "week", "woche", "seven days", "7 days", "sieben tage", "7 tage")
        and not _has(words, "next week", "nächste woche", "naechste woche")
    ):
        return [today + timedelta(offset) for offset in range(WEEK_DAYS)]
    if _has(words, "day after tomorrow", "übermorgen", "uebermorgen"):
        return [today + timedelta(2)]
    if _has(words, "yesterday", "gestern"):
        return [today - timedelta(1)]
    if _has(words, "today", "tonight", "heute", "heut", "this evening", "this morning", "now", "jetzt"):
        return [today]
    if _has(words, "tomorrow", "morgen"):
        return [today + timedelta(1)]
    named = _named_date(words, today)
    if named:
        return [named]
    next_word = _has(words, "next", "nächsten", "nächster", "nächste", "naechsten", "kommenden")
    for name, weekday in WEEKDAYS.items():
        if _has(words, name, name + "s"):
            return [_next_weekday(today, weekday, skip_today=next_word)]
    return []
