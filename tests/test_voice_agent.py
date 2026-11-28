"""The voice agent's conversation rules, with a scripted language model and fake planner tools."""
import json
import re
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from src.voice.agent import Agent, ConversationLog
from src.voice.llm import LLMError
from src.voice.tools import Forecast, Unavailable

TODAY = date(2026, 11, 25)  # a Wednesday
SATURDAY = date(2026, 11, 28)
SUNDAY = date(2026, 11, 29)


class ScriptedLLM:
    """Returns the scripted (tool, arguments) pairs in order."""

    model = "scripted"

    def __init__(self, *calls):
        self.calls = list(calls)
        self.messages = []

    def choose_tool(self, messages, tools):
        self.messages.append(messages)
        if not self.calls:
            raise AssertionError("The agent asked the language model more often than scripted.")
        call = self.calls.pop(0)
        if isinstance(call, Exception):
            raise call
        return call


class FakeTools:
    guests_per_booking = 3.4

    def __init__(self, ordering=False):
        self.ordering = ordering
        self.forecast_calls = []
        self.deliveries = []
        self.actuals = []
        self.saved = []

    def forecast(self, day, booked, today, local_event=False):
        self.forecast_calls.append((day, booked))
        return Forecast(day, booked, guests=booked + 15, low=booked - 5, high=booked + 35, reasons=[])

    def prep_list(self, guests):
        return {"Margherita": 61, "Salami": 40}

    def ingredient_needs(self, guests):
        return {"mozzarella": (8200.0, "g"), "tomato sauce": (7100.0, "g")}

    def check_stock(self, forecasts):
        line = {"ingredient": "mozzarella", "need": 13000.0, "need_high": 14000.0, "stock": 12000.0, "unit": "g"}
        return {"short": [line], "tight": []}

    def stock(self):
        return {"mozzarella": (12000.0, "g"), "basil": (200.0, "g"), "cola bottle": (120.0, "pcs")}

    def staffing_available(self):
        return False

    def staff_plan(self, forecast, shift):
        raise Unavailable("staffing")

    def ordering_available(self):
        return self.ordering

    def draft_orders(self, prep_by_day):
        if not self.ordering:
            raise Unavailable("ordering")
        return {"Demo Dairy and Deli": [{"ingredient": "mozzarella", "quantity": 20000.0, "unit": "g"}]}

    def supplier(self, name):
        return {"email": "orders@dairy-deli.example", "lead_time_days": 2}

    def draft_email(self, supplier, lines):
        return f"Order for {supplier}: {lines}"

    def save_approved(self, supplier, email, body, approval):
        self.saved.append((supplier, email, body, approval))
        return Path("outbox") / "order.eml"

    def record_delivery(self, ingredient, quantity, unit, day):
        self.deliveries.append((ingredient, quantity, unit, day))
        return 12000.0 + quantity

    def record_actuals(self, day, guests, used):
        self.actuals.append((day, guests, used))


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.log = ConversationLog(Path(self.folder.name))
        self.tools = FakeTools()

    def agent(self, *calls, tools=None):
        self.llm = ScriptedLLM(*calls)
        return Agent(llm=self.llm, tools=tools or self.tools, today=lambda: TODAY, log=self.log)

    def test_asks_guests_or_bookings_once_then_plans(self):
        agent = self.agent(("plan_day", {"day": "today", "booked": 200}))
        first = agent.reply("I have 200 reservations today. What should be the plan?")
        self.assertEqual(first.text, "Do you mean 200 guests or 200 bookings?")
        second = agent.reply("200 guests.")
        self.assertIn("I expect about 215 guests today, between 195 and 235.", second.text)
        self.assertIn("Prepare about 101 dough balls.", second.text)
        self.assertEqual(self.tools.forecast_calls, [(TODAY, 200)])
        self.assertEqual(len(self.llm.messages), 1, "the answer to our question needs no model call")

    def test_no_answer_to_the_unit_question_assumes_guests_and_says_so(self):
        agent = self.agent(("plan_day", {"booked": 120}))
        agent.reply("We have 120 reservations, what's the plan?")
        reply = agent.reply("hmm, just go on")
        self.assertTrue(reply.text.startswith("I took that number as guests."))
        self.assertEqual(self.tools.forecast_calls, [(TODAY, 120)])

    def test_the_answer_about_reservations_is_remembered(self):
        agent = self.agent(("forecast_guests", {"booked": 50}), ("forecast_guests", {"day": "Saturday", "booked": 30}))
        agent.reply("50 reservations today, how many guests?")
        agent.reply("bookings")
        reply = agent.reply("And Saturday, 30 reservations?")
        self.assertNotIn("Do you mean", reply.text)
        self.assertEqual(self.tools.forecast_calls[-1], (SATURDAY, round(30 * 3.4)))

    def test_bookings_become_guests_at_the_usual_party_size(self):
        agent = self.agent(("forecast_guests", {"day": "today", "booked": 40}))
        reply = agent.reply("We have 40 bookings today. How many guests?")
        self.assertIn("40 bookings is about 136 guests at the usual party size.", reply.text)
        self.assertEqual(self.tools.forecast_calls, [(TODAY, 136)])

    def test_a_number_that_was_not_said_is_not_used(self):
        agent = self.agent(("plan_day", {"day": "today", "booked": 200}))
        reply = agent.reply("What's the plan for today?")
        self.assertEqual(reply.text, "How many guests are booked for today so far?")
        self.assertEqual(self.tools.forecast_calls, [])
        agent.reply("ninety")
        self.assertEqual(self.tools.forecast_calls, [(TODAY, 90)])

    def test_follow_up_keeps_the_question_and_asks_for_the_new_day(self):
        agent = self.agent(("forecast_guests", {"day": "today", "booked": 80}), ("not_understood", {}))
        agent.reply("80 guests booked today, how many will come?")
        reply = agent.reply("And for Saturday?")
        self.assertEqual(reply.tool, "forecast_guests")
        self.assertEqual(reply.text, "How many guests are booked for Saturday so far?")
        reply = agent.reply("60")
        self.assertIn("on Saturday", reply.text)
        self.assertEqual(self.tools.forecast_calls[-1], (SATURDAY, 60))

    def test_weekend_stock_check_asks_for_each_day_in_order(self):
        agent = self.agent(("check_stock", {"day": "weekend"}))
        reply = agent.reply("Do we have enough for the weekend?")
        self.assertIn("Saturday and Sunday", reply.text)
        reply = agent.reply("80 and 60")
        self.assertEqual(self.tools.forecast_calls, [(SATURDAY, 80), (SUNDAY, 60)])
        self.assertTrue(reply.text.startswith("For the weekend: Not enough mozzarella."))
        self.assertIsNone(reply.awaiting, "no order offer while ordering is not available")

    def test_one_missing_day_of_several_is_filled_without_asking_again(self):
        agent = self.agent(("forecast_guests", {"day": "weekend"}))
        agent.booked[SATURDAY] = 80
        self.assertEqual(agent.reply("How many guests this weekend?").text,
                         "How many guests are booked for Sunday so far?")
        reply = agent.reply("50")
        self.assertEqual(self.tools.forecast_calls, [(SATURDAY, 80), (SUNDAY, 50)])
        self.assertIsNone(reply.awaiting)

    def test_german_question_gets_a_german_answer(self):
        agent = self.agent(("plan_day", {"day": "morgen", "booked": 90}))
        reply = agent.reply("Was ist der Plan für morgen? Wir haben 90 Gäste gebucht.")
        self.assertEqual(reply.language, "de")
        self.assertIn("Ich erwarte morgen etwa 105 Gäste, zwischen 85 und 125.", reply.text)
        self.assertEqual(self.tools.forecast_calls, [(TODAY + timedelta(1), 90)])

    def test_plan_offers_kitchen_details(self):
        agent = self.agent(("plan_day", {"booked": 100}))
        reply = agent.reply("100 guests today, what's the plan?")
        self.assertTrue(reply.text.endswith("Do you want the details for the kitchen?"))
        self.assertIn("I can't plan staff yet, because the staffing rules have not been agreed.", reply.display)
        details = agent.reply("yes please")
        self.assertIn("Top pizzas: 61 Margherita and 40 Salami.", details.text)
        self.assertIn("8.2 kilos of mozzarella", details.text)

    def test_every_spoken_number_comes_from_the_tools(self):
        agent = self.agent(("plan_day", {"day": "today", "booked": 200}))
        reply = agent.reply("200 guests booked today, what's the plan?")
        from_tools = {"200", "215", "195", "235", "101", "8.2", "7.1", "13", "14", "12"}
        self.assertTrue(set(re.findall(r"\d+(?:\.\d+)?", reply.text)) <= from_tools, reply.text)

    def test_days_beyond_a_week_and_past_days_are_refused(self):
        agent = self.agent(("forecast_guests", {"day": "December 20", "booked": 50}),
                           ("forecast_guests", {"day": "yesterday", "booked": 50}))
        self.assertEqual(agent.reply("50 guests on December 20?").text, "I can only plan up to a week ahead.")
        self.assertEqual(agent.reply("50 guests yesterday?").text, "I can only forecast today and the coming days.")
        self.assertEqual(self.tools.forecast_calls, [])

    def test_staffing_and_ordering_say_they_are_not_available_yet(self):
        agent = self.agent(("staff_plan", {"day": "today"}), ("order_supplies", {"ingredients": ["mozzarella"]}))
        self.assertIn("staffing rules have not been agreed", agent.reply("How many people in the kitchen tonight?").text)
        self.assertIn("ordering rules have not been agreed", agent.reply("Order mozzarella").text)
        self.assertEqual(self.tools.forecast_calls, [])

    def test_order_is_saved_only_after_yes_to_the_read_back(self):
        tools = FakeTools(ordering=True)
        agent = self.agent(("order_supplies", {"ingredients": ["mozzarella"]}), tools=tools)
        for offset in range(7):
            agent.booked[TODAY + timedelta(offset)] = 100
        reply = agent.reply("Order mozzarella please.")
        self.assertEqual(reply.text, "I'll order 20 kilos of mozzarella from Demo Dairy and Deli, "
                                     "delivered on Friday. Shall I send it?")
        self.assertEqual(tools.saved, [])
        reply = agent.reply("Yes, send it.")
        self.assertEqual(reply.text, "Done. The order is approved and saved in the outbox.")
        self.assertEqual(len(tools.saved), 1)
        self.assertEqual(tools.saved[0][3], "Yes, send it.")

    def test_no_or_another_question_does_not_send(self):
        tools = FakeTools(ordering=True)
        agent = self.agent(("order_supplies", {}), ("order_supplies", {}), ("help", {}), tools=tools)
        for offset in range(7):
            agent.booked[TODAY + timedelta(offset)] = 100
        agent.reply("Order what we need.")
        self.assertEqual(agent.reply("No, don't send it.").text, "Okay, I did not send the order.")
        agent.reply("Order what we need.")
        self.assertTrue(agent.reply("What can you do?").text.startswith("Okay, I did not send the order."))
        self.assertEqual(tools.saved, [])
        self.assertIsNone(agent.pending)

    def test_delivery_is_converted_to_the_stock_unit(self):
        agent = self.agent(("record_delivery", {"items": [{"ingredient": "Mozzarella", "quantity": 20, "unit": "kilos"}]}))
        reply = agent.reply("We received 20 kilos of mozzarella.")
        self.assertEqual(self.tools.deliveries, [("mozzarella", 20000.0, "g", TODAY)])
        self.assertEqual(reply.text, "Noted: 20 kilos of mozzarella received. You now have about 32 kilos.")

    def test_delivery_with_an_unknown_ingredient_or_unit_is_not_logged(self):
        agent = self.agent(("record_delivery", {"items": [{"ingredient": "truffles", "quantity": 2, "unit": "kg"}]}),
                           ("record_delivery", {"items": [{"ingredient": "cola", "quantity": 5, "unit": "kg"}]}))
        self.assertIn("I don't know the ingredient truffles", agent.reply("We got 2 kg of truffles").text)
        self.assertIn("I didn't get the amount for cola", agent.reply("We got 5 kg of cola").text)
        self.assertEqual(self.tools.deliveries, [])

    def test_actuals_after_service_are_logged(self):
        agent = self.agent(("record_actuals", {"day": "tonight", "guests": 180, "used": [
            {"ingredient": "mozzarella", "quantity": 15, "unit": "kilos"}]}))
        reply = agent.reply("Tonight we had 180 guests and used 15 kilos of mozzarella.")
        self.assertEqual(self.tools.actuals, [(TODAY, 180, [("mozzarella", 15000.0, "g")])])
        self.assertIn("180 guests and 15 kilos of mozzarella used", reply.text)

    def test_a_past_tense_guest_count_is_logged_not_forecast(self):
        agent = self.agent(("forecast_guests", {"day": "yesterday", "booked": 142}))
        reply = agent.reply("Yesterday we had 142 guests.")
        self.assertEqual(self.tools.actuals, [(TODAY - timedelta(1), 142, [])])
        self.assertEqual(reply.tool, "record_actuals")
        self.assertEqual(self.tools.forecast_calls, [])

    def test_mumbling_with_a_planning_tool_is_not_understood(self):
        agent = self.agent(("forecast_guests", {}), ("forecast_guests", {}))
        self.assertIn("Could you say it again?", agent.reply("Hey, also, Tasting Star!").text)
        self.assertIn("How many guests are booked", agent.reply("How many guests today?").text)

    def test_actuals_for_a_future_day_are_refused(self):
        agent = self.agent(("record_actuals", {"day": "tomorrow", "guests": 180}))
        self.assertEqual(agent.reply("Tomorrow we had 180 guests").text, "I can only log days that are over.")
        self.assertEqual(self.tools.actuals, [])

    def test_out_of_scope_and_unclear(self):
        agent = self.agent(("out_of_scope", {}), (None, {}), ("made_up_tool", {}))
        self.assertIn("I can only help with planning", agent.reply("How much tax do I pay?").text)
        self.assertIn("Could you say it again?", agent.reply("Mmh").text)
        self.assertIn("Could you say it again?", agent.reply("Blah").text)

    def test_small_talk_gets_a_friendly_answer_in_the_same_language(self):
        agent = self.agent(("small_talk", {"kind": "thanks"}), ("small_talk", {"kind": "goodbye"}),
                           ("small_talk", {"kind": "greeting"}))
        self.assertEqual(agent.reply("Thanks a lot!").text, "You're welcome! Anything else for the restaurant?")
        self.assertEqual(agent.reply("Tschüss, bis morgen").text, "Tschüss, einen guten Service!")
        self.assertIn("I can give you the guest forecast", agent.reply("Hello there").text)
        self.assertEqual(self.tools.forecast_calls, [])

    def test_language_model_down(self):
        agent = self.agent(LLMError("connection refused"))
        reply = agent.reply("What's the plan for today?")
        self.assertIn("Ollama is running", reply.text)

    def test_old_answers_are_not_sent_to_the_model(self):
        agent = self.agent(("forecast_guests", {"booked": 200}), ("help", {}))
        agent.reply("200 guests today?")
        agent.reply("hello")
        last = self.llm.messages[-1]
        self.assertEqual([message["role"] for message in last], ["system", "user"])
        self.assertNotIn("215", last[1]["content"])

    def test_every_turn_and_tool_call_is_logged(self):
        agent = self.agent(("forecast_guests", {"day": "today", "booked": 200}))
        agent.reply("200 guests today, how many will come?")
        lines = [json.loads(line) for path in Path(self.folder.name).glob("*.jsonl")
                 for line in path.read_text(encoding="utf-8").splitlines()]
        events = [line["event"] for line in lines]
        for event in ("session_start", "user", "decision", "tool_call", "answer"):
            self.assertIn(event, events)
        call = next(line for line in lines if line["event"] == "tool_call")
        self.assertEqual(call["tool"], "forecast")


if __name__ == "__main__":
    unittest.main()
