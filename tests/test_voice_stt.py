"""Empty-transcript handling in speech to text, with a fake recogniser (no model download)."""
import io
import unittest
import wave
from types import SimpleNamespace

import numpy as np

from src.voice.stt import SpeechToText


def wav_bytes(samples: np.ndarray, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes((samples * 32767).astype(np.int16).tobytes())
    return buffer.getvalue()


class FakeModel:
    """Hears words only without the voice filter, like a quiet microphone the filter drops."""

    def __init__(self, hears_with_filter: bool):
        self.hears_with_filter = hears_with_filter
        self.calls = []

    def transcribe(self, samples, language=None, vad_filter=True, **kwargs):
        self.calls.append({"vad": vad_filter, "peak": float(np.abs(samples).max())})
        heard = (not vad_filter) or self.hears_with_filter
        segments = [SimpleNamespace(text=" What is the plan? ")] if heard else []
        return iter(segments), SimpleNamespace(language="en", all_language_probs=[("en", 1.0)])


def recogniser(model: FakeModel) -> SpeechToText:
    stt = SpeechToText.__new__(SpeechToText)
    stt.model, stt.device = model, "fake"
    return stt


def tone(seconds: float, level: float) -> np.ndarray:
    t = np.arange(int(16000 * seconds)) / 16000
    return level * np.sin(2 * np.pi * 220 * t)


class SpeechToTextTest(unittest.TestCase):
    def test_a_tap_on_the_button_is_too_short(self):
        model = FakeModel(True)
        result = recogniser(model).transcribe(wav_bytes(tone(0.1, 0.5)))
        self.assertEqual((result["text"], result["reason"]), ("", "too_short"))
        self.assertEqual(model.calls, [])

    def test_a_muted_microphone_is_silent(self):
        model = FakeModel(True)
        result = recogniser(model).transcribe(wav_bytes(np.zeros(16000)))
        self.assertEqual(result["reason"], "silent")
        self.assertEqual(model.calls, [])

    def test_normal_speech_needs_one_pass(self):
        model = FakeModel(True)
        result = recogniser(model).transcribe(wav_bytes(tone(1.0, 0.5)))
        self.assertEqual((result["text"], result["reason"]), ("What is the plan?", ""))
        self.assertEqual(len(model.calls), 1)

    def test_a_quiet_recording_dropped_by_the_filter_is_retried_louder(self):
        model = FakeModel(False)
        result = recogniser(model).transcribe(wav_bytes(tone(1.0, 0.02)))
        self.assertEqual(result["text"], "What is the plan?")
        self.assertEqual([call["vad"] for call in model.calls], [True, False])
        self.assertGreater(model.calls[1]["peak"], 0.5)

    def test_nothing_recognised_says_no_speech(self):
        class Deaf(FakeModel):
            def transcribe(self, samples, language=None, vad_filter=True, **kwargs):
                return iter([]), SimpleNamespace(language="en", all_language_probs=[])

        result = recogniser(Deaf(False)).transcribe(wav_bytes(tone(1.0, 0.3)))
        self.assertEqual((result["text"], result["reason"]), ("", "no_speech"))


if __name__ == "__main__":
    unittest.main()
