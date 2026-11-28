"""Small word rules the agent applies in code: language, yes/no, guests or bookings, numbers."""
import re

GERMAN_WORDS = {
    "ich", "wir", "haben", "hatten", "heute", "morgen", "übermorgen", "gestern", "wie", "viele",
    "gäste", "gäst", "und", "für", "der", "die", "das", "ist", "was", "brauchen", "genug",
    "bitte", "ja", "nein", "schick", "schicke", "bestell", "bestelle", "bestellen", "plan",
    "wochenende", "montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag",
    "sonntag", "reservierungen", "buchungen", "personen", "kilo", "bekommen", "geliefert",
    "verbraucht", "küche", "teig", "basilikum", "mehl", "nicht", "genau", "gerne", "abend",
    "noch", "mit", "auf", "es", "wird", "sind", "zum", "zur", "uns", "mir", "kannst", "du",
    "woche", "nächste", "tage", "wieviele", "wieviel", "sag", "mach", "okay", "jawohl", "klar",
    "nee", "steuer", "steuern", "gebucht", "einen", "eine", "dem", "den", "des", "auch", "aber",
}
ENGLISH_WORDS = {
    "i", "we", "have", "had", "today", "tomorrow", "yesterday", "how", "many", "guests", "and",
    "for", "the", "is", "what", "need", "enough", "please", "yes", "no", "send", "order",
    "plan", "weekend", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday", "reservations", "bookings", "people", "kilos", "received", "got", "used",
    "kitchen", "dough", "basil", "flour", "not", "sure", "evening", "tonight", "it", "do",
    "should", "be", "are", "will", "with", "on", "our", "my", "can", "you", "week", "next",
    "days", "tell", "me", "okay", "yeah", "yep", "nope", "tax", "taxes", "booked", "a", "an",
    "of", "to", "in", "also", "but", "there",
}

YES = (
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "please do", "go ahead", "do it", "send it",
    "send", "of course", "correct", "right", "ja", "jawohl", "genau", "klar", "gerne", "gern",
    "mach das", "mach es", "schick", "schicke", "schicken", "abschicken", "senden", "bitte",
    "richtig", "passt", "in ordnung",
)
NO = (
    "no", "nope", "don't", "do not", "dont", "not", "cancel", "stop", "wait", "nein", "nee", "nö",
    "nicht", "abbrechen", "stopp", "warte", "lieber nicht",
)

GUEST_WORDS = ("guest", "guests", "people", "persons", "gäste", "gäst", "gaeste", "personen", "leute", "covers")
BOOKING_WORDS = (
    "booking", "bookings", "table", "tables", "buchung", "buchungen", "tisch", "tische",
    "tischreservierungen",
)
AMBIGUOUS_WORDS = ("reservation", "reservations", "reservierung", "reservierungen", "reserviert", "reserved")

EN_SMALL = {
    "zero": 0, "none": 0, "nobody": 0, "one": 1, "a": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
    "ninety": 90,
}
DE_SMALL = {
    "null": 0, "keine": 0, "keiner": 0, "niemand": 0, "eins": 1, "ein": 1, "eine": 1, "einen": 1,
    "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9,
    "zehn": 10, "elf": 11, "zwölf": 12, "dreizehn": 13, "vierzehn": 14, "fünfzehn": 15,
    "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19, "zwanzig": 20, "dreißig": 30,
    "dreissig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60, "siebzig": 70, "achtzig": 80,
    "neunzig": 90,
}
HALF = {"eineinhalb": 1.5, "anderthalb": 1.5}


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-zäöüß']+|\d+(?:[.,]\d+)?", text.lower())


def detect_language(text: str, fallback: str = "en") -> str:
    """'de' or 'en', from common words. Ties keep the fallback."""
    words = tokens(text)
    german = sum(word in GERMAN_WORDS for word in words) + 2 * len(re.findall(r"[äöüß]", text.lower()))
    english = sum(word in ENGLISH_WORDS for word in words)
    if german > english:
        return "de"
    if english > german:
        return "en"
    return fallback


def _contains(text: str, phrases: tuple[str, ...]) -> bool:
    padded = " " + " ".join(tokens(text)).replace("'", "") + " "
    return any(f" {phrase.replace(chr(39), '')} " in padded for phrase in phrases)


def is_no(text: str) -> bool:
    return _contains(text, NO)


def is_yes(text: str) -> bool:
    """A clear yes. Anything with a no in it is not a yes."""
    return _contains(text, YES) and not is_no(text)


def _unit_of(words: list[str]) -> str | None:
    text = " ".join(words)
    if _contains(text, GUEST_WORDS):
        return "guests"
    if _contains(text, BOOKING_WORDS):
        return "bookings"
    if _contains(text, AMBIGUOUS_WORDS):
        return "unclear"
    return None


def booked_unit(text: str, number: float | None = None) -> str | None:
    """'guests', 'bookings', 'unclear' (only 'reservations' was said) or None (no unit word).

    With a number, the word right after it wins: '40 bookings, how many guests?' is bookings.
    """
    words = tokens(text)
    if number is not None:
        for index, word in enumerate(words):
            value = numbers_in(word) or word_numbers(word)
            if value and abs(value[0] - number) < 1e-9:
                unit = _unit_of(words[index + 1:index + 3])
                if unit:
                    return unit
    return _unit_of(words)


def numbers_in(text: str) -> list[float]:
    """Numbers said as digits, in order. '1,5' and '1.5' are both one and a half."""
    return [float(value.replace(",", ".")) for value in re.findall(r"\d+(?:[.,]\d+)?", text)]


def _german_number(word: str) -> int | None:
    """'zweihundertfünfzehn' -> 215, 'fünfundzwanzig' -> 25. None if it is not a number word."""
    if not word:
        return None
    if word in DE_SMALL:
        return DE_SMALL[word]
    for name, size in (("tausend", 1000), ("hundert", 100)):
        if name in word:
            before, after = word.split(name, 1)
            high = _german_number(before) if before else 1
            after = after.removeprefix("und")
            low = _german_number(after) if after else 0
            return None if high is None or low is None else high * size + low
    if "und" in word:
        ones, tens = word.split("und", 1)
        ones_value, tens_value = DE_SMALL.get(ones), DE_SMALL.get(tens)
        if ones_value is not None and ones_value < 10 and tens_value is not None and tens_value % 10 == 0:
            return ones_value + tens_value
    return None


def word_numbers(text: str) -> list[float]:
    """Numbers said as words, in order: 'two hundred and fifteen', 'zweihundert', 'eineinhalb'."""
    found: list[float] = []
    current: float | None = None
    for word in tokens(text) + ["."]:
        if word in HALF:
            found.append(HALF[word])
            continue
        if word in EN_SMALL and not (word == "a" and current is None):
            current = (current or 0) + EN_SMALL[word]
            continue
        if word in ("hundred", "thousand", "hundert", "tausend"):
            current = (current or 1) * (1000 if word in ("thousand", "tausend") else 100)
            continue
        if word in ("and", "und") and current is not None:
            continue
        german = _german_number(word)
        if german is not None:
            if current is not None and current >= 100 and german < 100:
                current += german  # 'zweihundert fünfzehn'
            else:
                if current is not None:
                    found.append(current)
                current = german
            continue
        if current is not None:
            found.append(current)
            current = None
    return found


def spoken_counts(text: str) -> list[int]:
    """Whole numbers in order, from digits or else from number words ('none', 'zwanzig')."""
    digits = [int(value) for value in numbers_in(text) if float(value).is_integer()]
    if digits:
        return digits
    return [int(value) for value in word_numbers(text) if float(value).is_integer()]


def number_was_said(value: float, text: str) -> bool:
    """True only when this value is in the text, as digits or as number words."""
    said = numbers_in(text) + word_numbers(text)
    return any(abs(number - value) < 1e-9 for number in said)
