"""The voice agent: understands the question, calls the planner tools, answers in short sentences.

The language model only picks a tool and copies the manager's words (day words, numbers,
ingredients) into its arguments. This module checks those words against what was said,
turns day words into dates, asks when something is unclear, keeps the conversation context,
and builds the answer from src/voice/speech.py. Orders are only saved after a spoken yes to the
read-back. Every turn, tool call and answer is logged to logs/voice/.

Try it in the terminal: python -m src.voice.agent
"""
import json
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from src import config
from src.voice import language, speech
from src.voice.dates import resolve_days
from src.voice.feedback import ingredient_name, to_stock_unit
from src.voice.llm import LLMError, make_llm
from src.voice.tools import PlannerTools, Unavailable

LOG_DIR = config.ROOT / "logs" / "voice"
MAX_DAYS_AHEAD = 7
FORECAST_TOOLS = ("plan_day", "forecast_guests", "kitchen_prep", "staff_plan")
PLANNING_TOOLS = FORECAST_TOOLS + ("check_stock",)
PAST_WORDS = {"had", "hatten", "waren", "war", "were", "came", "kamen", "served", "hat", "hatte"}
# Word beginnings that show a planning request. A planning tool without a day, a number or one of
# these is a mishearing or mumbling, so the agent asks again.
TOPIC_STEMS = (
    "plan", "forecast", "prognose", "guest", "gäst", "gast", "expect", "erwart", "prep", "vorbereit",
    "kitchen", "küche", "staff", "personal", "service", "bar", "server", "dough", "teig", "stock",
    "lager", "enough", "genug", "reich", "need", "brauch", "booking", "buchung", "reserv", "people",
    "leute", "pizza", "ingredient", "zutat", "busy", "much", "viel", "many", "ready", "bereit",
)

_DAY = {"type": "string", "description": "The day words exactly as the manager said them, e.g. 'today', "
        "'Saturday', 'morgen', 'this weekend'. Leave out when no day was said."}
_BOOKED = {"type": "integer", "description": "The number of guests, bookings or reservations the manager "
           "said are booked. Copy it exactly. Leave out when not said."}
_ITEMS = {"type": "array", "items": {"type": "object", "properties": {
    "ingredient": {"type": "string", "description": "As said, e.g. 'mozzarella', 'Basilikum'"},
    "quantity": {"type": "number", "description": "The number as said"},
    "unit": {"type": "string", "description": "The unit as said: kg, g, l, ml or pieces"},
}, "required": ["ingredient", "quantity"]}}


def _tool(name: str, description: str, properties: dict | None = None) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties or {}}}}


TOOLS = [
    _tool("plan_day", "The plan for one day: expected guests, staff, dough and what is running low. "
          "For 'what is the plan', 'was ist der Plan', 'what should be the plan'.",
          {"day": _DAY, "booked": _BOOKED, "local_event": {"type": "boolean", "description": "True only if "
           "the manager mentions an event, match or festival"}}),
    _tool("forecast_guests", "Only how many guests to expect, for one or more days.",
          {"day": _DAY, "booked": _BOOKED}),
    _tool("kitchen_prep", "The prep list for the kitchen: pizzas, dough balls, mozzarella.",
          {"day": _DAY, "booked": _BOOKED}),
    _tool("staff_plan", "How many people are needed in service, kitchen and bar.",
          {"day": _DAY, "booked": _BOOKED, "shift": {"type": "string", "enum": ["lunch", "dinner"]}}),
    _tool("check_stock", "Whether the stock is enough for a period, e.g. 'do we have enough for the "
          "weekend', 'reicht das Lager bis Sonntag'.",
          {"day": _DAY, "bookings": {"type": "array", "description": "Booked numbers the manager said per day",
           "items": {"type": "object", "properties": {"day": _DAY, "booked": _BOOKED}}}}),
    _tool("order_supplies", "The manager wants to order ingredients from a supplier.",
          {"ingredients": {"type": "array", "items": {"type": "string"},
                           "description": "Ingredients named, if any"}}),
    _tool("record_delivery", "A delivery has arrived, e.g. 'we received 20 kilos of mozzarella'.",
          {"items": _ITEMS}),
    _tool("record_actuals", "After service: the real number of guests and the ingredients used, e.g. "
          "'tonight we had 180 guests and used 15 kilos of mozzarella'.",
          {"day": _DAY, "guests": {"type": "integer", "description": "Guests who came, as said"},
           "used": _ITEMS}),
    _tool("help", "The manager asks what you can do."),
    _tool("small_talk", "A greeting, thanks, goodbye or 'how are you', with no request. Not for restaurant questions.",
          {"kind": {"type": "string", "enum": ["greeting", "thanks", "goodbye", "how_are_you"]}}),
    _tool("out_of_scope", "Anything that is not restaurant planning: tax, law, news, weather chat, recipes."),
    _tool("not_understood", "The words are unclear, cut off or make no sense."),
]
TOOL_NAMES = {tool["function"]["name"] for tool in TOOLS}

SYSTEM_PROMPT = """You route a pizza restaurant manager's spoken request (English or German) to exactly one tool.
Always call exactly one tool. Never answer with text.
Copy day words, numbers and ingredient names exactly as the manager said them. Never calculate dates or numbers.
A short follow-up like 'and for Saturday?' or 'und am Sonntag?' repeats the previous request for the new day: call
the same tool again.
Each message starts with a context line in brackets; the manager's words follow it."""


@dataclass
class Decision:
    tool: str
    raw: dict = field(default_factory=dict)
    days: list[date] = field(default_factory=list)
    day_said: bool = False
    day_in_text: bool = False  # the manager's own words name the day, not only the model's copy
    booked: int | None = None
    unit: str | None = None  # guests, bookings, unclear or None
    bookings: dict[date, int] = field(default_factory=dict)
    items: list[dict] = field(default_factory=list)
    used: list[dict] = field(default_factory=list)
    guests: int | None = None
    shift: str | None = None
    local_event: bool = False
    ingredients: list[str] = field(default_factory=list)
    kind: str | None = None

    def summary(self) -> dict:
        return {
            "tool": self.tool, "days": [day.isoformat() for day in self.days], "booked": self.booked,
            "unit": self.unit, "bookings": {day.isoformat(): n for day, n in self.bookings.items()},
            "items": self.items, "used": self.used, "guests": self.guests, "shift": self.shift,
            "local_event": self.local_event, "ingredients": self.ingredients,
        }


@dataclass
class Reply:
    text: str
    language: str
    tool: str | None = None
    display: list[str] = field(default_factory=list)  # shown on screen, not spoken
    awaiting: str | None = None


class ConversationLog:
    def __init__(self, directory: Path = LOG_DIR, session: str | None = None):
        self.directory = Path(directory)
        self.session = session or uuid.uuid4().hex[:8]

    def write(self, event: str, **data) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now()
        line = {"at": stamp.isoformat(timespec="milliseconds"), "session": self.session, "event": event, **data}
        with (self.directory / f"{stamp:%Y-%m-%d}.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")


class _LoggedTools:
    """Logs every tool call with its arguments and result or error."""

    def __init__(self, tools, log: ConversationLog):
        self._tools = tools
        self._log = log

    def __getattr__(self, name):
        target = getattr(self._tools, name)
        if not callable(target):
            return target

        def call(*args, **kwargs):
            try:
                result = target(*args, **kwargs)
            except Exception as error:
                self._log.write("tool_error", tool=name, args=args, kwargs=kwargs, error=repr(error))
                raise
            self._log.write("tool_call", tool=name, args=args, kwargs=kwargs, result=result)
            return result

        return call


def _number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _shift(raw: dict, text: str) -> str | None:
    words = " " + " ".join(language.tokens(text)) + " "
    if any(f" {word} " in words for word in ("lunch", "midday", "noon", "mittag", "mittags", "mittagessen")):
        return "lunch"
    if any(f" {word} " in words for word in ("dinner", "evening", "tonight", "abend", "abends", "abendessen")):
        return "dinner"
    return raw.get("shift") if raw.get("shift") in ("lunch", "dinner") else None


def normalise(tool: str | None, raw: dict, text: str, today: date) -> Decision:
    """Check the model's arguments against what was said and turn them into dates and numbers."""
    if tool not in TOOL_NAMES:
        return Decision("not_understood", raw)
    decision = Decision(tool, raw)
    # Day words in the utterance itself win; the model's copy is the fallback.
    said_days = resolve_days(text, today) if text.strip() else []
    model_days = resolve_days(raw.get("day"), today) if raw.get("day") else []
    decision.days = said_days or model_days
    decision.day_said = bool(decision.days)
    decision.day_in_text = bool(said_days)

    booked = _number(raw.get("booked"))
    if booked is not None and booked.is_integer() and booked >= 0 and language.number_was_said(booked, text):
        decision.booked = int(booked)
        decision.unit = language.booked_unit(text, decision.booked) or "guests"
    for entry in raw.get("bookings") or []:
        if not isinstance(entry, dict):
            continue
        days = resolve_days(entry.get("day"), today) if entry.get("day") else []
        value = _number(entry.get("booked"))
        if len(days) == 1 and value is not None and value.is_integer() and language.number_was_said(value, text):
            decision.bookings[days[0]] = int(value)
    decision.items = _items(raw.get("items"), text)
    decision.used = _items(raw.get("used"), text)
    guests = _number(raw.get("guests"))
    if guests is not None and guests.is_integer() and guests >= 0 and language.number_was_said(guests, text):
        decision.guests = int(guests)
    decision.shift = _shift(raw, text)
    decision.local_event = raw.get("local_event") is True
    kinds = ("greeting", "thanks", "goodbye", "how_are_you")
    decision.kind = raw.get("kind") if raw.get("kind") in kinds else None
    decision.ingredients = [name for name in (ingredient_name(item) for item in raw.get("ingredients") or [])
                            if name]
    return decision


def _items(raw_items, text: str) -> list[dict]:
    items = []
    for entry in raw_items or []:
        if not isinstance(entry, dict):
            continue
        value = _number(entry.get("quantity"))
        items.append({
            "spoken": str(entry.get("ingredient", "")),
            "ingredient": ingredient_name(entry.get("ingredient", "")),
            "quantity": value if value is not None and value > 0 and language.number_was_said(value, text) else None,
            "unit": entry.get("unit"),
        })
    return items


class Agent:
    def __init__(self, llm=None, tools=None, today=None, log: ConversationLog | None = None):
        self.log = log or ConversationLog()
        self.llm = llm or make_llm()
        self.tools = _LoggedTools(tools or PlannerTools(), self.log)
        self._today = today or date.today
        self.language = "en"
        self.pending: dict | None = None
        self.booked: dict[date, int] = {}  # guests booked per day, as told in this conversation
        self.reservation_means: str | None = None  # what 'reservations' meant last time
        self.previous: tuple[str, list[date]] | None = None
        self.log.write("session_start", model=getattr(self.llm, "model", None))

    @property
    def today(self) -> date:
        return self._today()

    # Turns

    def reply(self, text: str, language_hint: str | None = None) -> Reply:
        text = (text or "").strip()
        lang = language.detect_language(text, fallback=language_hint or self.language)
        self.language = lang
        self.log.write("user", text=text, language=lang, hint=language_hint)
        try:
            reply = self._turn(text, lang)
        except LLMError as error:
            self.log.write("error", error=str(error))
            reply = Reply(speech.say("llm_down", lang), lang)
        except Exception as error:  # the manager hears a short message; the log keeps the details
            self.log.write("error", error=repr(error))
            self.pending = None
            reply = Reply(speech.say("error", lang), lang)
        reply.awaiting = self.pending["kind"] if self.pending else None
        self.log.write("answer", text=reply.text, display=reply.display, tool=reply.tool, awaiting=reply.awaiting)
        return reply

    def _turn(self, text: str, lang: str) -> Reply:
        if not text:
            return Reply(speech.say("repeat", lang), lang)
        if self.pending:
            pending, self.pending = self.pending, None
            reply = self._resume(pending, text, lang)
            if reply is not None:
                return reply
        return self._run(self.decide(text), lang)

    def decide(self, text: str) -> Decision:
        """Ask the language model for a tool and check its arguments. No tool is run."""
        # The system prompt and tools never change, so Ollama can reuse its prompt cache. Earlier
        # answers are not sent: their numbers must not be copied into a new tool call.
        context = f"Today is {speech.WEEKDAY_NAMES['en'][self.today.weekday()]}, {self.today.isoformat()}."
        if self.previous:
            tool, days = self.previous
            context += f" The previous request was {tool} for {', '.join(day.isoformat() for day in days)}."
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"[{context}]\n{text}"}]
        tool, raw = self.llm.choose_tool(messages, TOOLS)
        self.log.write("llm", model=getattr(self.llm, "model", None))
        decision = normalise(tool, raw, text, self.today)
        self._fix_tool(decision, text)
        if self.previous and _is_follow_up(text):
            if decision.tool == "not_understood":
                decision.tool = self.previous[0]
            if decision.tool in FORECAST_TOOLS + ("check_stock",) and not decision.day_said:
                decision.days = self.previous[1]
        self.log.write("decision", model_tool=tool, model_args=raw, decision=decision.summary())
        return decision

    def _fix_tool(self, decision: Decision, text: str) -> None:
        """Two checks in code, because the model gets them wrong now and then."""
        words = set(language.tokens(text))
        if decision.tool in ("forecast_guests", "plan_day") and words & PAST_WORDS and decision.days                 and all(day <= self.today for day in decision.days):
            count = decision.guests if decision.guests is not None else decision.booked
            if count is not None:  # 'Yesterday we had 142 guests' reports a day that is over
                decision.tool, decision.guests, decision.booked = "record_actuals", count, None
        if decision.tool in PLANNING_TOOLS and not decision.day_in_text and decision.booked is None                 and not any(word.startswith(TOPIC_STEMS) for word in words):
            decision.tool = "not_understood"  # nothing about the restaurant was said

    def _resume(self, pending: dict, text: str, lang: str) -> Reply | None:
        """Answer to our own question. None means it was not an answer, so route it normally."""
        kind = pending["kind"]
        if kind == "unit":
            decision = pending["decision"]
            unit = language.booked_unit(text)
            notes = []
            if unit in ("guests", "bookings"):
                self.reservation_means = unit
            else:
                unit = "guests"
                notes.append(speech.say("assumed_guests", lang))
            decision.unit = unit
            return self._run(decision, lang, notes)
        if kind == "bookings":
            return self._resume_bookings(pending, text, lang)
        if kind == "send":
            if language.is_yes(text):
                return self._send(pending["orders"], text, lang)
            if language.is_no(text):
                return Reply(speech.say("not_sent", lang), lang, "order_supplies")
            reply = self._run(self.decide(text), lang)
            reply.text = speech.say("not_sent", lang) + " " + reply.text
            return reply
        if kind == "offer":
            if language.is_yes(text):
                return pending["action"](lang)
            if language.is_no(text):
                return Reply(speech.say("ok", lang), lang)
        return None

    def _resume_bookings(self, pending: dict, text: str, lang: str) -> Reply | None:
        decision, missing = pending["decision"], pending["missing"]
        counts = language.spoken_counts(text)
        if not counts:
            return None
        unit = language.booked_unit(text, counts[0])
        if (decision.days or missing) == missing and len(missing) == 1:
            # One day asked about: the answer may need the guests-or-bookings question.
            decision.booked = counts[0]
            decision.unit = unit or "guests"
            decision.days = missing
            return self._run(decision, lang)
        notes = []
        if unit == "unclear" and self.reservation_means is None:
            notes.append(speech.say("assumed_guests", lang))
        factor = self.tools.guests_per_booking if (unit == "bookings" or (
            unit == "unclear" and self.reservation_means == "bookings")) else 1
        for day, count in zip(missing, counts):
            self.booked[day] = round(count * factor)
        return self._run(decision, lang, notes)

    # Tools

    def _run(self, decision: Decision, lang: str, notes: list[str] | None = None) -> Reply:
        notes = list(notes or [])
        handler = getattr(self, f"_do_{decision.tool}", None)
        if handler is None:
            key = {"help": "help", "out_of_scope": "out_of_scope"}.get(decision.tool, "repeat")
            return Reply(speech.say(key, lang), lang, decision.tool)
        reply = handler(decision, lang, notes)
        asking = self.pending and self.pending["kind"] in ("unit", "bookings")
        if decision.tool in FORECAST_TOOLS + ("check_stock",) and decision.days and not asking:
            self.previous = (decision.tool, decision.days)
        return reply

    def _forecasts(self, decision: Decision, days: list[date], lang: str, notes: list[str]):
        """Forecasts for these days, or a Reply that asks or explains why not."""
        if not days:
            return Reply(speech.say("repeat", lang), lang, decision.tool)
        if any(day < self.today for day in days):
            return Reply(speech.say("past_day", lang), lang, decision.tool)
        if any((day - self.today).days > MAX_DAYS_AHEAD for day in days):
            return Reply(speech.say("too_far", lang), lang, decision.tool)
        if decision.booked is not None and len(days) == 1:
            unit = decision.unit
            if unit == "unclear":
                unit = self.reservation_means
                if unit is None:
                    self.pending = {"kind": "unit", "decision": decision}
                    return Reply(speech.ask_unit(decision.booked, lang), lang, decision.tool)
            guests = decision.booked
            if unit == "bookings":
                guests = round(decision.booked * self.tools.guests_per_booking)
                notes.append(speech.bookings_as_guests(decision.booked, guests, lang))
            self.booked[days[0]] = guests
            decision.booked = None  # now remembered for this day
        for day, count in decision.bookings.items():
            self.booked[day] = count
        missing = [day for day in days if day not in self.booked]
        if missing:
            self.pending = {"kind": "bookings", "decision": decision, "missing": missing}
            return Reply(" ".join(notes + [speech.ask_bookings(missing, self.today, lang)]), lang, decision.tool)
        forecasts = []
        for day in days:
            if self.booked[day] > config.MAX_GUESTS_PER_DAY:
                count = self.booked.pop(day)
                return Reply(_sentences(notes + [speech.too_many(config.MAX_GUESTS_PER_DAY, lang)]), lang,
                             decision.tool, [f"{speech.day_label(day, self.today, lang)}: {count}"])
            try:
                forecasts.append(self.tools.forecast(day, self.booked[day], self.today, decision.local_event))
            except FileNotFoundError:
                return Reply(speech.say("no_model", lang), lang, decision.tool)
        return forecasts

    def _do_small_talk(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        kind = decision.kind or "greeting"
        text = speech.greeting(datetime.now().hour, lang) if kind == "greeting" else speech.say(kind, lang)
        return Reply(text, lang, "small_talk")

    def _do_plan_day(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        days = decision.days or [self.today]
        if len(days) > 1:
            return self._do_forecast_guests(decision, lang, notes)
        forecasts = self._forecasts(decision, days, lang, notes)
        if isinstance(forecasts, Reply):
            return forecasts
        fc = forecasts[0]
        prep = self.tools.prep_list(fc.guests)
        check = self.tools.check_stock([fc])
        parts = notes + [speech.forecast(fc, self.today, lang), speech.uncertainty(fc, lang)]
        display = [f"{name}: {count}" for name, count in prep.items()] + speech.stock_lines(check, lang)
        if self.tools.staffing_available():
            parts.append(self._staff_sentence(fc, decision.shift, lang))
        else:  # on screen only, so the spoken plan stays short
            display.insert(0, speech.say("staff_unavailable", lang))
        parts += [speech.dough(prep, lang), speech.stock_summary(check, lang)]
        parts.append(self._offer_after_stock(check, lang) or self._offer_kitchen(fc, lang))
        return Reply(_sentences(parts), lang, "plan_day", display)

    def _do_forecast_guests(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        days = decision.days or [self.today]
        forecasts = self._forecasts(decision, days, lang, notes)
        if isinstance(forecasts, Reply):
            return forecasts
        if len(forecasts) == 1:
            parts = [speech.forecast(forecasts[0], self.today, lang), speech.uncertainty(forecasts[0], lang)]
        else:
            parts = [speech.forecast_short(fc, self.today, lang) for fc in forecasts]
            parts += [speech.uncertainty(fc, lang) for fc in forecasts if fc.reasons][:1]
        return Reply(_sentences(notes + parts), lang, "forecast_guests")

    def _do_kitchen_prep(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        forecasts = self._forecasts(decision, (decision.days or [self.today])[:1], lang, notes)
        if isinstance(forecasts, Reply):
            return forecasts
        return self._kitchen(forecasts[0], lang, notes)

    def _kitchen(self, fc, lang: str, notes: list[str] | None = None) -> Reply:
        prep = self.tools.prep_list(fc.guests)
        needs = self.tools.ingredient_needs(fc.guests)
        parts = list(notes or []) + [speech.dough(prep, lang), speech.kitchen(prep, needs, lang)]
        display = [f"{name}: {count}" for name, count in prep.items()]
        display += [f"{speech.ingredient(name, lang)}: {speech.quantity(amount, unit, lang)}"
                    for name, (amount, unit) in needs.items()]
        return Reply(_sentences(parts), lang, "kitchen_prep", display)

    def _do_staff_plan(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        if not self.tools.staffing_available():
            return Reply(speech.say("staff_unavailable", lang), lang, "staff_plan")
        forecasts = self._forecasts(decision, (decision.days or [self.today])[:1], lang, notes)
        if isinstance(forecasts, Reply):
            return forecasts
        return Reply(_sentences(notes + [self._staff_sentence(forecasts[0], decision.shift, lang)]), lang,
                     "staff_plan")

    def _staff_sentence(self, fc, shift: str | None, lang: str) -> str:
        try:
            plan = self.tools.staff_plan(fc, shift or "dinner")
        except Unavailable:
            return speech.say("staff_unavailable", lang)
        note = speech.say("assumed_dinner", lang) if shift is None else ""
        return _sentences([note, speech.staff(plan, shift or "dinner", lang)])

    def _do_check_stock(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        days = decision.days or [self.today + timedelta(offset) for offset in range(7)]
        forecasts = self._forecasts(decision, days, lang, notes)
        if isinstance(forecasts, Reply):
            return forecasts
        check = self.tools.check_stock(forecasts)
        parts = notes + [speech.period(days, self.today, lang), speech.stock_summary(check, lang), self._offer_after_stock(check, lang)]
        return Reply(_sentences(parts), lang, "check_stock", speech.stock_lines(check, lang))

    def _offer_after_stock(self, check: dict, lang: str) -> str:
        low = [line["ingredient"] for line in check["short"] + check["tight"]]
        if not low or not self.tools.ordering_available():
            return ""
        self.pending = {"kind": "offer", "action": lambda answer_lang: self._run(
            Decision("order_supplies", ingredients=low), answer_lang)}
        return speech.say("offer_order", lang)

    def _offer_kitchen(self, fc, lang: str) -> str:
        self.pending = {"kind": "offer", "action": lambda answer_lang: self._kitchen(fc, answer_lang)}
        return speech.say("offer_kitchen", lang)

    def _do_order_supplies(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        if not self.tools.ordering_available():
            return Reply(speech.say("order_unavailable", lang), lang, "order_supplies")
        days = [self.today + timedelta(offset) for offset in range(7)]
        forecasts = self._forecasts(decision, days, lang, notes)
        if isinstance(forecasts, Reply):
            return forecasts
        try:
            drafts = self.tools.draft_orders([self.tools.prep_list(fc.high) for fc in forecasts])
        except Unavailable:
            return Reply(speech.say("order_unavailable", lang), lang, "order_supplies")
        orders = []
        for supplier, lines in drafts.items():
            if decision.ingredients:
                lines = [line for line in lines if line["ingredient"] in decision.ingredients]
            if lines:
                info = self.tools.supplier(supplier)
                orders.append({"supplier": supplier, "lines": lines, "email": info["email"],
                               "delivery": self.today + timedelta(info["lead_time_days"])})
        if not orders:
            return Reply(speech.say("nothing_to_order", lang), lang, "order_supplies")
        self.pending = {"kind": "send", "orders": orders}
        display = [f"{order['supplier']}: " + ", ".join(
            speech.amount_of(line["quantity"], line["unit"], line["ingredient"], lang) for line in order["lines"])
            for order in orders]
        return Reply(_sentences(notes + [speech.order_readback(orders, self.today, lang)]), lang,
                     "order_supplies", display)

    def _send(self, orders: list[dict], approval: str, lang: str) -> Reply:
        paths = []
        for order in orders:
            body = self.tools.draft_email(order["supplier"], order["lines"])
            paths.append(str(self.tools.save_approved(order["supplier"], order["email"], body, approval)))
        return Reply(speech.say("sent", lang), lang, "order_supplies", paths)

    def _do_record_delivery(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        checked = self._check_items(decision.items, lang)
        if isinstance(checked, Reply):
            return checked
        parts = []
        for name, amount, unit in checked:
            stock = self.tools.record_delivery(name, amount, unit, self.today)
            parts.append(speech.delivery(name, amount, unit, stock, lang))
        return Reply(_sentences(notes + parts), lang, "record_delivery")

    def _do_record_actuals(self, decision: Decision, lang: str, notes: list[str]) -> Reply:
        day = decision.days[0] if decision.days else self.today
        if day > self.today:
            return Reply(speech.say("future_actuals", lang), lang, "record_actuals")
        used = self._check_items(decision.used, lang) if decision.used else []
        if isinstance(used, Reply):
            return used
        if decision.guests is None and not used:
            return Reply(speech.say("nothing_to_log", lang), lang, "record_actuals")
        self.tools.record_actuals(day, decision.guests, used)
        return Reply(_sentences(notes + [speech.actuals(day, self.today, decision.guests, used, lang)]), lang,
                     "record_actuals")

    def _check_items(self, items: list[dict], lang: str):
        """[(ingredient, amount in stock unit, stock unit)], or a Reply asking to repeat."""
        if not items:
            return Reply(speech.say("repeat", lang), lang)
        stock = self.tools.stock()
        checked = []
        for item in items:
            if item["ingredient"] is None:
                return Reply(speech.unknown_ingredient(item["spoken"], lang), lang)
            unit = stock[item["ingredient"]][1]
            amount = None if item["quantity"] is None else to_stock_unit(item["quantity"], item["unit"], unit)
            if amount is None:
                return Reply(speech.unit_mismatch(item["ingredient"], lang), lang)
            checked.append((item["ingredient"], amount, unit))
        return checked


def _sentences(parts: list[str]) -> str:
    return " ".join(part for part in parts if part)


def _is_follow_up(text: str) -> bool:
    """'And for Saturday?' style: short and starting with 'and' / 'und' / 'what about'."""
    words = language.tokens(text)
    return len(words) <= 6 and (words[:1] in (["and"], ["und"]) or words[:2] in (["what", "about"], ["wie", "ist"]))


def main() -> None:
    agent = Agent()
    print("Voice agent in text mode. Forecasts use synthetic demo data. Empty line to quit.")
    while True:
        text = input("> ").strip()
        if not text:
            break
        reply = agent.reply(text)
        print(reply.text)
        for line in reply.display:
            print("   ", line)


if __name__ == "__main__":
    main()
