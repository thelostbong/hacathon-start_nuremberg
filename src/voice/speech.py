"""Spoken answers in English and German: short, rounded, numbers only from the tools."""
from datetime import date, timedelta

WEEKDAY_NAMES = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "de": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
}
MONTH_NAMES = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
           "Oktober", "November", "Dezember"],
}
GERMAN_INGREDIENTS = {
    "flour 00": "Mehl", "fresh yeast": "Hefe", "salt": "Salz", "tomato sauce": "Tomatensauce",
    "olive oil": "Olivenöl", "mozzarella": "Mozzarella", "basil": "Basilikum", "salami": "Salami",
    "spicy salami": "scharfe Salami", "cooked ham": "Kochschinken", "mushrooms": "Champignons",
    "gorgonzola": "Gorgonzola", "parmesan": "Parmesan", "provolone": "Provolone",
    "bell pepper": "Paprika", "zucchini": "Zucchini", "red onion": "rote Zwiebeln",
    "tuna": "Thunfisch", "garlic": "Knoblauch", "helles beer": "Helles", "wheat beer": "Weißbier",
    "house wine": "Hauswein", "cola bottle": "Cola", "apple juice": "Apfelsaft",
    "sparkling water": "Mineralwasser",
}
ENGLISH_INGREDIENTS = {"flour 00": "flour", "cola bottle": "cola"}
REASONS = {
    "holiday": {"en": "it is a public holiday", "de": "es ist ein Feiertag"},
    "event": {"en": "there is an event", "de": "es gibt eine Veranstaltung"},
    "hot": {"en": "it will be very hot", "de": "es wird sehr heiß"},
    "cold": {"en": "it will be very cold", "de": "es wird sehr kalt"},
    "rain": {"en": "heavy rain is expected", "de": "starker Regen ist angesagt"},
    "many_bookings": {"en": "there are more bookings than the model has seen",
                      "de": "es gibt mehr Buchungen, als das Modell kennt"},
    "old_history": {"en": "the recent guest numbers are missing",
                    "de": "die letzten Gästezahlen fehlen"},
}
SHIFTS = {"lunch": {"en": "lunch", "de": "Mittag"}, "dinner": {"en": "dinner", "de": "Abend"}}

TEXT = {
    "repeat": {"en": "Sorry, I didn't understand that. Could you say it again?",
               "de": "Entschuldigung, das habe ich nicht verstanden. Kannst du das wiederholen?"},
    "out_of_scope": {"en": "Sorry, I can only help with planning the restaurant: guests, prep, stock and orders.",
                     "de": "Tut mir leid, ich helfe nur bei der Planung: Gäste, Vorbereitung, Lager und Bestellungen."},
    "help": {"en": "I can tell you the guest forecast, the prep list and what is running low, "
                   "and note deliveries and tonight's numbers. What do you need?",
             "de": "Ich sage dir die Gästeprognose, die Vorbereitung und was knapp wird, "
                   "und notiere Lieferungen und die Zahlen vom Abend. Was brauchst du?"},
    "ok": {"en": "Okay.", "de": "Okay."},
    "thanks": {"en": "You're welcome! Anything else for the restaurant?",
               "de": "Gern geschehen! Brauchst du noch etwas fürs Restaurant?"},
    "goodbye": {"en": "Goodbye, have a good service!", "de": "Tschüss, einen guten Service!"},
    "how_are_you": {"en": "I'm ready to help. Shall we plan today?",
                    "de": "Mir geht's gut, ich bin bereit. Sollen wir den Tag planen?"},
    "staff_unavailable": {"en": "I can't plan staff yet, because the staffing rules have not been agreed.",
                          "de": "Den Personalplan kann ich noch nicht machen, die Regeln dafür sind noch nicht abgestimmt."},
    "order_unavailable": {"en": "I can't draft orders yet, because the ordering rules have not been agreed.",
                          "de": "Bestellungen kann ich noch nicht vorbereiten, die Bestellregeln sind noch nicht abgestimmt."},
    "assumed_guests": {"en": "I took that number as guests.", "de": "Ich habe die Zahl als Gäste genommen."},
    "assumed_dinner": {"en": "I assumed dinner.", "de": "Ich bin vom Abend ausgegangen."},
    "offer_kitchen": {"en": "Do you want the details for the kitchen?",
                      "de": "Willst du die Details für die Küche?"},
    "offer_order": {"en": "Should I draft an order?", "de": "Soll ich eine Bestellung vorbereiten?"},
    "stock_ok": {"en": "You have enough pizza ingredients for that.",
                 "de": "Die Pizzazutaten reichen dafür."},
    "nothing_to_order": {"en": "Nothing needs to be ordered right now.", "de": "Im Moment muss nichts bestellt werden."},
    "send_question": {"en": "Shall I send it?", "de": "Soll ich sie abschicken?"},
    "sent": {"en": "Done. The order is approved and saved in the outbox.",
             "de": "Erledigt. Die Bestellung ist freigegeben und liegt im Postausgang."},
    "not_sent": {"en": "Okay, I did not send the order.", "de": "Okay, ich habe die Bestellung nicht abgeschickt."},
    "past_day": {"en": "I can only forecast today and the coming days.",
                 "de": "Ich kann nur für heute und die nächsten Tage planen."},
    "too_far": {"en": "I can only plan up to a week ahead.", "de": "Ich kann nur bis zu einer Woche im Voraus planen."},
    "no_model": {"en": "The forecast model is not trained yet.", "de": "Das Prognosemodell ist noch nicht trainiert."},
    "error": {"en": "Sorry, something went wrong in the planner. Please try again.",
              "de": "Entschuldigung, im Planer ist etwas schiefgegangen. Bitte versuch es noch einmal."},
    "llm_down": {"en": "I can't reach the language model right now. Please check that Ollama is running.",
                 "de": "Ich erreiche das Sprachmodell gerade nicht. Bitte prüf, ob Ollama läuft."},
    "nothing_to_log": {"en": "I didn't catch the numbers. Please tell me the guests or what you used.",
                       "de": "Ich habe keine Zahlen verstanden. Sag mir bitte die Gäste oder den Verbrauch."},
    "future_actuals": {"en": "I can only log days that are over.",
                       "de": "Ich kann nur Tage eintragen, die schon vorbei sind."},
}


def greeting(hour: int, lang: str) -> str:
    """A greeting for the time of day, then what the assistant can do."""
    if lang == "de":
        hello = "Guten Morgen" if hour < 11 else "Guten Tag" if hour < 18 else "Guten Abend"
        return f"{hello}! Ich kann die Gästeprognose, die Vorbereitung und das Lager prüfen. Was brauchst du?"
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    return f"{hello}! I can give you the guest forecast, the prep list and a stock check. What do you need?"


def say(key: str, lang: str) -> str:
    return TEXT[key][lang]


def join(items: list[str], lang: str) -> str:
    word = " and " if lang == "en" else " und "
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + word + items[-1]


def day_name(day: date, today: date, lang: str) -> str:
    if day == today:
        return "today" if lang == "en" else "heute"
    if day == today + timedelta(1):
        return "tomorrow" if lang == "en" else "morgen"
    if day == today - timedelta(1):
        return "yesterday" if lang == "en" else "gestern"
    weekday = WEEKDAY_NAMES[lang][day.weekday()]
    if 0 < (day - today).days < 7:
        return f"on {weekday}" if lang == "en" else f"am {weekday}"
    month = MONTH_NAMES[lang][day.month - 1]
    return f"on {weekday}, {day.day} {month}" if lang == "en" else f"am {weekday}, {day.day}. {month}"


def day_label(day: date, today: date, lang: str) -> str:
    """A day name without 'on' or 'am', for lists and questions."""
    name = day_name(day, today, lang)
    return name.split(" ", 1)[1] if name.startswith(("on ", "am ")) else name


def ingredient(name: str, lang: str) -> str:
    return GERMAN_INGREDIENTS.get(name, name) if lang == "de" else ENGLISH_INGREDIENTS.get(name, name)


def amount_of(value: float, unit: str, name: str, lang: str) -> str:
    """'20 kilos of mozzarella', '20 Kilo Mozzarella'."""
    return f"{quantity(value, unit, lang)}{' of' if lang == 'en' else ''} {ingredient(name, lang)}"


def _decimal(value: float, lang: str) -> str:
    text = f"{value:.1f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if lang == "de" else text


def quantity(value: float, unit: str, lang: str) -> str:
    """Rounded for speech: '200 grams', '1.5 kilos', '12 kilos', '24 litres', '48 pieces'."""
    if unit in ("g", "ml"):
        big = {"g": ("kilos", "Kilo"), "ml": ("litres", "Liter")}[unit]
        small = {"g": ("grams", "Gramm"), "ml": ("millilitres", "Milliliter")}[unit]
        if value >= 1000:
            amount = value / 1000
            number = _decimal(amount, lang) if amount < 10 else str(round(amount))
            return f"{number} {big[0] if lang == 'en' else big[1]}"
        number = max(10, round(value / 10) * 10)
        return f"{number} {small[0] if lang == 'en' else small[1]}"
    pieces = "pieces" if lang == "en" else "Stück"
    return f"{round(value)} {pieces}"


def forecast(fc, today: date, lang: str) -> str:
    day = day_name(fc.day, today, lang)
    if lang == "en":
        return f"I expect about {fc.guests} guests {day}, between {fc.low} and {fc.high}."
    return f"Ich erwarte {day} etwa {fc.guests} Gäste, zwischen {fc.low} und {fc.high}."


def forecast_short(fc, today: date, lang: str) -> str:
    day = day_label(fc.day, today, lang)
    day = day[0].upper() + day[1:]
    if lang == "en":
        return f"{day} about {fc.guests}, between {fc.low} and {fc.high}."
    return f"{day} etwa {fc.guests}, zwischen {fc.low} und {fc.high}."


def uncertainty(fc, lang: str) -> str:
    """Empty when nothing makes this day unusually uncertain."""
    if not fc.reasons:
        return ""
    reasons = join([REASONS[code][lang] for code in fc.reasons], lang)
    if lang == "en":
        return f"This is less certain because {reasons}, so be ready for up to {fc.high}."
    return f"Das ist unsicherer, weil {reasons}. Sei auf bis zu {fc.high} vorbereitet."


def dough(prep: dict[str, int], lang: str) -> str:
    total = sum(prep.values())
    if lang == "en":
        return f"Prepare about {total} dough balls."
    return f"Bereite etwa {total} Teigkugeln vor."


def period(days: list[date], today: date, lang: str) -> str:
    """'For the weekend:', 'Until Friday:'."""
    if len(days) == 1:
        label = day_label(days[0], today, lang)
        return f"For {label}:" if lang == "en" else f"Für {label}:"
    if len(days) <= 2 and all(day.weekday() >= 5 for day in days):
        return "For the weekend:" if lang == "en" else "Fürs Wochenende:"
    label = day_label(days[-1], today, lang)
    return f"Until {label}:" if lang == "en" else f"Bis {label}:"


def stock_summary(check: dict[str, list[dict]], lang: str, limit: int = 3) -> str:
    short = [ingredient(line["ingredient"], lang) for line in check["short"]]
    tight = [ingredient(line["ingredient"], lang) for line in check["tight"]]
    if not short and not tight:
        return say("stock_ok", lang)
    parts = []
    if short:
        more = len(short) - limit
        names = join(short[:limit] + ([f"{more} more" if lang == "en" else f"{more} weitere"] if more > 0 else []), lang)
        parts.append(f"Not enough {names}." if lang == "en" else f"Nicht genug {names}.")
    if tight:
        room = max(limit - len(short), 1)
        more = len(tight) - room
        names = join(tight[:room] + ([f"{more} more" if lang == "en" else f"{more} weitere"] if more > 0 else []), lang)
        parts.append(f"{names[0].upper() + names[1:]} could run low on a busy day."
                     if lang == "en" else f"{names[0].upper() + names[1:]} könnte bei viel Betrieb knapp werden.")
    return " ".join(parts)


def stock_lines(check: dict[str, list[dict]], lang: str) -> list[str]:
    """One line per item for the screen: need (and upper need) against stock."""
    lines = []
    for status in ("short", "tight"):
        for line in check[status]:
            name = ingredient(line["ingredient"], lang)
            need = quantity(line["need"], line["unit"], lang)
            high = quantity(line["need_high"], line["unit"], lang)
            have = quantity(line["stock"], line["unit"], lang)
            lines.append(f"{name}: need {need} (up to {high}), have {have}" if lang == "en"
                         else f"{name}: Bedarf {need} (bis {high}), vorhanden {have}")
    return lines


def ask_unit(number: int, lang: str) -> str:
    if lang == "en":
        return f"Do you mean {number} guests or {number} bookings?"
    return f"Meinst du {number} Gäste oder {number} Buchungen?"


def bookings_as_guests(bookings: int, guests: int, lang: str) -> str:
    if lang == "en":
        return f"{bookings} bookings is about {guests} guests at the usual party size."
    return f"{bookings} Buchungen sind bei der üblichen Gruppengröße etwa {guests} Gäste."


def ask_bookings(days: list[date], today: date, lang: str) -> str:
    names = join([day_label(day, today, lang) for day in days], lang)
    if len(days) == 1:
        if lang == "en":
            return f"How many guests are booked for {names} so far?"
        return f"Wie viele Gäste sind für {names} schon gebucht?"
    if lang == "en":
        return f"How many guests are booked so far for {names}? Say the numbers in that order."
    return f"Wie viele Gäste sind schon gebucht für {names}? Sag die Zahlen in dieser Reihenfolge."


def too_many(limit: int, lang: str) -> str:
    if lang == "en":
        return f"That is more than the {limit} guests the restaurant can serve in a day. Please check the number."
    return f"Das sind mehr als die {limit} Gäste, die das Restaurant am Tag bedienen kann. Bitte prüf die Zahl."


def staff(plan: dict[str, int], shift: str, lang: str) -> str:
    name = SHIFTS[shift][lang]
    if lang == "en":
        return (f"For {name} you need {plan['service']} people in service, {plan['kitchen']} in the kitchen "
                f"and {plan['bar']} at the bar.")
    return (f"Für den {name} brauchst du {plan['service']} Leute im Service, {plan['kitchen']} in der Küche "
            f"und {plan['bar']} an der Bar.")


def kitchen(prep: dict[str, int], needs: dict[str, tuple[float, str]], lang: str, top: int = 3) -> str:
    pizzas = sorted(prep.items(), key=lambda item: -item[1])[:top]
    pizza_text = join([f"{count} {name}" for name, count in pizzas], lang)
    main = [name for name in ("mozzarella", "tomato sauce") if name in needs]
    need_text = join([amount_of(needs[name][0], needs[name][1], name, lang) for name in main], lang)
    if lang == "en":
        return f"Top pizzas: {pizza_text}. Prep {need_text}. The full list is on the screen."
    return f"Am meisten: {pizza_text}. Bereite {need_text} vor. Die ganze Liste steht auf dem Bildschirm."


def order_readback(orders: list[dict], today: date, lang: str) -> str:
    parts = []
    for order in orders:
        items = join([amount_of(line["quantity"], line["unit"], line["ingredient"], lang)
                      for line in order["lines"]], lang)
        day = day_name(order["delivery"], today, lang)
        if lang == "en":
            parts.append(f"I'll order {items} from {order['supplier']}, delivered {day}.")
        else:
            parts.append(f"Ich bestelle {items} bei {order['supplier']}, Lieferung {day}.")
    return " ".join(parts) + " " + say("send_question", lang)


def delivery(name: str, amount: float, unit: str, stock: float, lang: str) -> str:
    what = amount_of(amount, unit, name, lang)
    now = quantity(stock, unit, lang)
    if lang == "en":
        return f"Noted: {what} received. You now have about {now}."
    return f"Notiert: {what} geliefert. Jetzt sind etwa {now} da."


def actuals(day: date, today: date, guests: int | None, used: list[tuple[str, float, str]], lang: str) -> str:
    parts = []
    if guests is not None:
        parts.append(f"{guests} guests" if lang == "en" else f"{guests} Gäste")
    parts += [amount_of(amount, unit, name, lang) + (" used" if lang == "en" else " verbraucht")
              for name, amount, unit in used]
    label = day_label(day, today, lang)
    if lang == "en":
        return f"Logged for {label}: {join(parts, lang)}. It is saved for retraining the forecast."
    return f"Eingetragen für {label}: {join(parts, lang)}. Das wird fürs Nachtrainieren gespeichert."


def unknown_ingredient(spoken: str, lang: str) -> str:
    if lang == "en":
        return f"I don't know the ingredient {spoken}. Could you say it again?"
    return f"Die Zutat {spoken} kenne ich nicht. Kannst du das wiederholen?"


def unit_mismatch(name: str, lang: str) -> str:
    if lang == "en":
        return f"I didn't get the amount for {ingredient(name, lang)}. Please say it in kilos, litres or pieces."
    return f"Die Menge für {ingredient(name, lang)} habe ich nicht verstanden. Bitte in Kilo, Liter oder Stück."
