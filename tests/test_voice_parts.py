"""Day words, language rules, spoken templates, stock feedback and the voice test set."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from src.data_loader import load_master
from src.voice import language, speech
from src.voice.agent import TOOL_NAMES, Decision
from src.voice.dates import resolve_days
from src.voice.feedback import Feedback, ingredient_name, to_stock_unit
from src.voice.test_set import compare, load_questions, word_error_rate
from src.voice.tools import Forecast

WEDNESDAY = date(2026, 11, 25)


class DatesTest(unittest.TestCase):
    def days(self, phrase, today=WEDNESDAY):
        return resolve_days(phrase, today)

    def test_relative_days(self):
        self.assertEqual(self.days("today"), [WEDNESDAY])
        self.assertEqual(self.days("heute Abend"), [WEDNESDAY])
        self.assertEqual(self.days("tomorrow"), [WEDNESDAY + timedelta(1)])
        self.assertEqual(self.days("morgen"), [WEDNESDAY + timedelta(1)])
        self.assertEqual(self.days("übermorgen"), [WEDNESDAY + timedelta(2)])
        self.assertEqual(self.days("gestern"), [WEDNESDAY - timedelta(1)])
        self.assertEqual(self.days(None), [WEDNESDAY])

    def test_greeting_is_not_tomorrow(self):
        self.assertEqual(self.days("Guten Morgen, was ist der Plan?"), [])

    def test_weekdays(self):
        self.assertEqual(self.days("Saturday"), [date(2026, 11, 28)])
        self.assertEqual(self.days("am Samstag"), [date(2026, 11, 28)])
        self.assertEqual(self.days("Wednesday"), [WEDNESDAY])
        self.assertEqual(self.days("next Wednesday"), [WEDNESDAY + timedelta(7)])

    def test_weekend_and_week(self):
        self.assertEqual(self.days("this weekend"), [date(2026, 11, 28), date(2026, 11, 29)])
        self.assertEqual(self.days("Wochenende", today=date(2026, 11, 29)), [date(2026, 11, 29)])
        self.assertEqual(len(self.days("the next 7 days")), 7)
        self.assertEqual(self.days("die nächsten sieben Tage")[0], WEDNESDAY)

    def test_named_and_iso_dates(self):
        self.assertEqual(self.days("5. Dezember"), [date(2026, 12, 5)])
        self.assertEqual(self.days("December 5th"), [date(2026, 12, 5)])
        self.assertEqual(self.days("2026-12-01"), [date(2026, 12, 1)])
        self.assertEqual(self.days("banana"), [])


class LanguageTest(unittest.TestCase):
    def test_detects_german_and_english(self):
        self.assertEqual(language.detect_language("Was ist der Plan für heute?"), "de")
        self.assertEqual(language.detect_language("What's the plan for today?"), "en")
        self.assertEqual(language.detect_language("200", fallback="de"), "de")

    def test_yes_and_no(self):
        self.assertTrue(language.is_yes("Yes, send it."))
        self.assertTrue(language.is_yes("Ja, schick sie ab"))
        self.assertFalse(language.is_yes("No, don't send it"))
        self.assertTrue(language.is_no("Nein, lieber nicht"))
        self.assertFalse(language.is_yes("What about Saturday?"))

    def test_guests_or_bookings(self):
        self.assertEqual(language.booked_unit("200 reservations"), "unclear")
        self.assertEqual(language.booked_unit("200 Reservierungen"), "unclear")
        self.assertEqual(language.booked_unit("200 guests"), "guests")
        self.assertEqual(language.booked_unit("200 Gäste reserviert"), "guests")
        self.assertEqual(language.booked_unit("30 Tische reserviert"), "bookings")
        self.assertIsNone(language.booked_unit("what's the plan"))

    def test_number_words(self):
        self.assertEqual(language.word_numbers("two hundred and fifteen guests"), [215])
        self.assertEqual(language.word_numbers("zweihundertfünfzehn Gäste"), [215])
        self.assertEqual(language.word_numbers("zwei hundert"), [200])
        self.assertEqual(language.word_numbers("fünfundzwanzig"), [25])
        self.assertEqual(language.word_numbers("eineinhalb Kilo"), [1.5])
        self.assertEqual(language.spoken_counts("80 and 60"), [80, 60])
        self.assertEqual(language.spoken_counts("keine"), [0])

    def test_number_was_said(self):
        self.assertTrue(language.number_was_said(200, "I have 200 guests"))
        self.assertTrue(language.number_was_said(20, "zwanzig Kilo Mozzarella"))
        self.assertTrue(language.number_was_said(1, "25 Kilo Mehl und ein Kilo Hefe"))
        self.assertFalse(language.number_was_said(200, "yes"))
        self.assertFalse(language.number_was_said(210, "I have 200 guests"))


class SpeechTest(unittest.TestCase):
    def test_quantities_are_rounded_for_speech(self):
        self.assertEqual(speech.quantity(1500, "g", "en"), "1.5 kilos")
        self.assertEqual(speech.quantity(1500, "g", "de"), "1,5 Kilo")
        self.assertEqual(speech.quantity(12340, "g", "en"), "12 kilos")
        self.assertEqual(speech.quantity(204, "g", "en"), "200 grams")
        self.assertEqual(speech.quantity(3, "g", "en"), "10 grams")
        self.assertEqual(speech.quantity(24000, "ml", "de"), "24 Liter")
        self.assertEqual(speech.quantity(48, "pcs", "en"), "48 pieces")

    def test_forecast_sentence_has_the_range(self):
        fc = Forecast(date(2026, 11, 28), 100, 215, 195, 235, ["holiday"])
        self.assertEqual(speech.forecast(fc, WEDNESDAY, "en"),
                         "I expect about 215 guests on Saturday, between 195 and 235.")
        self.assertEqual(speech.forecast(fc, WEDNESDAY, "de"),
                         "Ich erwarte am Samstag etwa 215 Gäste, zwischen 195 und 235.")
        self.assertIn("public holiday", speech.uncertainty(fc, "en"))
        self.assertIn("235", speech.uncertainty(fc, "en"))

    def test_lists(self):
        self.assertEqual(speech.join(["a", "b", "c"], "en"), "a, b and c")
        self.assertEqual(speech.join(["a", "b"], "de"), "a und b")


class FeedbackTest(unittest.TestCase):
    def test_spoken_ingredient_names(self):
        self.assertEqual(ingredient_name("Mozzarella"), "mozzarella")
        self.assertEqual(ingredient_name("Basilikum"), "basil")
        self.assertEqual(ingredient_name("scharfe Salami"), "spicy salami")
        self.assertEqual(ingredient_name("fresh basil leaves"), "basil")
        self.assertIsNone(ingredient_name("truffles"))

    def test_units(self):
        self.assertEqual(to_stock_unit(20, "kilos", "g"), 20000)
        self.assertEqual(to_stock_unit(2, "Liter", "ml"), 2000)
        self.assertEqual(to_stock_unit(48, None, "pcs"), 48)
        self.assertIsNone(to_stock_unit(5, "kg", "pcs"))

    def test_stock_is_master_plus_logged_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            feedback = Feedback(Path(folder))
            start = feedback.stock()["mozzarella"][0]
            feedback.change_stock("mozzarella", 20000, "g", "delivery", WEDNESDAY)
            feedback.record_actuals(WEDNESDAY, 180, [("mozzarella", 15000, "g")])
            self.assertEqual(feedback.stock()["mozzarella"], (start + 5000, "g"))
            self.assertTrue((Path(folder) / "actual_guests.csv").exists())
        master = load_master("inventory")
        self.assertEqual(float(master.set_index("ingredient").at["mozzarella", "current_stock"]), start)


class TestSetTest(unittest.TestCase):
    def test_questions_cover_both_languages_and_known_tools(self):
        _, items = load_questions()
        self.assertTrue(30 <= len(items) <= 50)
        self.assertEqual(len({item["id"] for item in items}), len(items))
        self.assertEqual({item["language"] for item in items}, {"en", "de"})
        stocked = set(load_master("inventory")["ingredient"])
        for item in items:
            self.assertIn(item["expect"]["tool"], TOOL_NAMES, item["id"])
            for line in item["expect"].get("items", []) + item["expect"].get("used", []):
                self.assertIn(line["ingredient"], stocked, item["id"])

    def test_compare(self):
        units = {"mozzarella": "g"}
        decision = Decision("record_delivery", items=[{"ingredient": "mozzarella", "quantity": 20, "unit": "kg"}])
        self.assertEqual(compare({"tool": "record_delivery", "items": [{"ingredient": "mozzarella", "amount": 20000}]},
                                 decision, units), [])
        self.assertTrue(compare({"tool": "plan_day"}, decision, units))

    def test_word_error_rate(self):
        self.assertEqual(word_error_rate("Wir haben zwanzig Kilo Mozzarella", "Wir haben 20 kg Mozzarella"), 0)
        self.assertAlmostEqual(word_error_rate("a b c d", "a x c"), 0.5)


if __name__ == "__main__":
    unittest.main()
