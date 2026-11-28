"""Score the voice agent on the spoken test set in data/voice_tests/questions.json.

    python -m src.voice.test_set make-audio   # synthetic speech (Piper), quiet and with kitchen noise
    python -m src.voice.test_set run          # typed text, synthetic audio and any recordings

Recordings by the team go to data/voice_tests/recorded/<id>_quiet.wav and <id>_noisy.wav
(any format faster-whisper reads). Results are written to docs/voice_test_results.md.
Only the tool choice is scored here (agent.decide); no tool is run and nothing is logged as stock.
"""
import argparse
import io
import json
import statistics
import time
import wave
from datetime import date
from pathlib import Path

import numpy as np

from src.config import DATA_DIR, RANDOM_SEED, ROOT
from src.data_loader import load_master
from src.voice import language
from src.voice.agent import LOG_DIR, Agent, ConversationLog
from src.voice.feedback import to_stock_unit
from src.voice.llm import make_llm

TEST_DIR = DATA_DIR / "voice_tests"
QUESTIONS = TEST_DIR / "questions.json"
SYNTHETIC_DIR = TEST_DIR / "synthetic"
RECORDED_DIR = TEST_DIR / "recorded"
RESULTS = ROOT / "docs" / "voice_test_results.md"
NOISE_SNR_DB = 5.0
AUDIO_SUFFIXES = (".wav", ".webm", ".ogg", ".m4a", ".mp3", ".flac")


def load_questions(path: Path = QUESTIONS) -> tuple[date, list[dict]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return date.fromisoformat(data["today"]), data["items"]


# Comparing a decision with the expected tool call

def _amounts(items: list[dict], units: dict[str, str]) -> list[tuple]:
    result = []
    for item in items:
        name = item["ingredient"]
        amount = None
        if name in units and item["quantity"] is not None:
            amount = to_stock_unit(item["quantity"], item["unit"], units[name])
        result.append((name, None if amount is None else round(amount, 3)))
    return sorted(result, key=str)


def compare(expect: dict, decision, units: dict[str, str]) -> list[str]:
    """What differs between the expected call and the decision. Empty means it matches."""
    got = decision.summary()
    problems = []
    if decision.tool != expect["tool"]:
        return [f"tool {decision.tool}, expected {expect['tool']}"]
    for key in ("days", "booked", "unit", "guests", "shift"):
        if key in expect and got[key] != expect[key]:
            problems.append(f"{key} {got[key]}, expected {expect[key]}")
    for key in ("items", "used"):
        if key in expect:
            wanted = sorted(((line["ingredient"], float(line["amount"])) for line in expect[key]), key=str)
            found = _amounts(getattr(decision, key), units)
            if found != wanted:
                problems.append(f"{key} {found}, expected {wanted}")
    if "ingredients" in expect and sorted(decision.ingredients) != sorted(expect["ingredients"]):
        problems.append(f"ingredients {decision.ingredients}, expected {expect['ingredients']}")
    return problems


def _normal_words(text: str) -> list[str]:
    words = []
    for word in language.tokens(text):
        if word in ("kg", "kilos", "kilogramm"):
            word = "kilo"
        elif word not in ("a", "ein", "eine", "einen", "no"):
            value = language.word_numbers(word)
            if len(value) == 1 and float(value[0]).is_integer():
                word = str(int(value[0]))
        words.append(word)
    return words


def word_error_rate(reference: str, heard: str) -> float:
    ref, hyp = _normal_words(reference), _normal_words(heard)
    row = list(range(len(hyp) + 1))
    for i, ref_word in enumerate(ref, 1):
        previous, row[0] = row[0], i
        for j, hyp_word in enumerate(hyp, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (ref_word != hyp_word))
    return row[-1] / max(len(ref), 1)


# Synthetic audio

def _kitchen_noise(length: int, rate: int, rng: np.random.Generator) -> np.ndarray:
    """Extractor-fan rumble, mains hum and random clatter. Made up, not a recording."""
    rumble = np.cumsum(rng.normal(size=length))
    rumble -= np.convolve(rumble, np.ones(2000) / 2000, mode="same")  # keep it from drifting
    rumble /= np.abs(rumble).max() + 1e-9
    t = np.arange(length) / rate
    hum = 0.3 * np.sin(2 * np.pi * 50 * t) + 0.15 * np.sin(2 * np.pi * 100 * t)
    clatter = np.zeros(length)
    for start in rng.integers(0, max(length - rate // 5, 1), size=max(1, int(3 * length / rate))):
        burst = rng.normal(size=rate // 5) * np.exp(-np.linspace(0, 8, rate // 5))
        clatter[start:start + burst.size] += burst[: length - start]
    noise = rumble + hum + 0.8 * clatter
    return noise / (np.sqrt(np.mean(noise ** 2)) + 1e-9)


def _read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as handle:
        rate = handle.getframerate()
        samples = np.frombuffer(handle.readframes(handle.getnframes()), dtype=np.int16).astype(np.float64)
    return samples, rate


def _write_wav(path: Path, samples: np.ndarray, rate: int) -> None:
    peak = np.abs(samples).max()
    if peak > 32767:
        samples = samples * (32767 / peak)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.astype(np.int16).tobytes())


def make_audio(directory: Path = SYNTHETIC_DIR) -> int:
    from src.voice.tts import TextToSpeech

    _, items = load_questions()
    tts = TextToSpeech()
    rng = np.random.default_rng(RANDOM_SEED)
    directory.mkdir(parents=True, exist_ok=True)
    for item in items:
        speech, rate = _read_wav(tts.synthesize(item["text"], item["language"])["wav"])
        pad = np.zeros(rate // 2)
        speech = np.concatenate([pad, speech, pad])
        _write_wav(directory / f"{item['id']}_quiet.wav", speech, rate)
        speech_rms = np.sqrt(np.mean(speech ** 2))
        noise = _kitchen_noise(speech.size, rate, rng) * speech_rms / (10 ** (NOISE_SNR_DB / 20))
        _write_wav(directory / f"{item['id']}_noisy.wav", speech + noise, rate)
    return len(items)


# Running

def _audio_files(directory: Path, item_id: str, condition: str) -> Path | None:
    for suffix in AUDIO_SUFFIXES:
        path = directory / f"{item_id}_{condition}{suffix}"
        if path.exists():
            return path
    return None


def run(write: bool = True) -> dict:
    today, items = load_questions()
    llm = make_llm()
    llm.warm_up()
    units = {row.ingredient: row.unit for row in load_master("inventory").itertuples()}
    log = ConversationLog(LOG_DIR.parent / "voice_tests")
    stt = None
    sources = [("text", None, None)]
    for label, directory in (("synthetic", SYNTHETIC_DIR), ("recorded", RECORDED_DIR)):
        for condition in ("quiet", "noisy"):
            sources.append((f"{label} {condition}", directory, condition))
    results = {}
    for name, directory, condition in sources:
        rows = []
        for item in items:
            heard, stt_seconds, hint = item["text"], None, None
            if directory is not None:
                path = _audio_files(directory, item["id"], condition)
                if path is None:
                    continue
                if stt is None:
                    from src.voice.stt import SpeechToText
                    stt = SpeechToText()
                result = stt.transcribe(path)
                heard, stt_seconds, hint = result["text"], result["seconds"], result["language"]
            agent = Agent(llm=llm, today=lambda: today, log=log)
            if "context" in item:
                agent.previous = (item["context"]["tool"], [date.fromisoformat(d) for d in item["context"]["days"]])
            agent.language = language.detect_language(heard, fallback=hint or "en")
            start = time.perf_counter()
            decision = agent.decide(heard)
            seconds = time.perf_counter() - start
            problems = compare(item["expect"], decision, units)
            rows.append({
                "id": item["id"], "language": item["language"], "heard": heard, "problems": problems,
                "decide_seconds": seconds, "stt_seconds": stt_seconds,
                "wer": None if directory is None else word_error_rate(item["text"], heard),
            })
        if rows:
            results[name] = rows
            passed = sum(not row["problems"] for row in rows)
            print(f"{name}: {passed}/{len(rows)} tool calls right")
    if write:
        RESULTS.write_text(report(results, llm.model, stt), encoding="utf-8")
        print(f"Wrote {RESULTS.relative_to(ROOT)}")
    return results


def _share(rows: list[dict]) -> str:
    if not rows:
        return "-"
    passed = sum(not row["problems"] for row in rows)
    return f"{passed}/{len(rows)} ({passed / len(rows):.0%})"


def _median(values: list) -> str:
    values = [value for value in values if value is not None]
    return f"{statistics.median(values):.2f} s" if values else "-"


def report(results: dict, model: str, stt) -> str:
    lines = [
        "# Voice agent test results",
        "",
        f"Run on {date.today().isoformat()} with `{model}`"
        + (f" and faster-whisper on the {stt.device}." if stt else "."),
        "Written by `python -m src.voice.test_set run`. The questions are in `data/voice_tests/questions.json`.",
        "",
        "Only the tool choice and its arguments are scored. The forecast itself is not part of this test.",
        "",
        "**Synthetic audio** is the question read by a Piper voice; the noisy version adds made-up",
        "kitchen noise at 5 dB SNR. It is not a replacement for real recordings of the team.",
        "Rows for recorded audio appear once files are in `data/voice_tests/recorded/`.",
        "",
        "| Input | All | English | German | Word error rate | Speech to text | Agent decision |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, rows in results.items():
        wer = [row["wer"] for row in rows if row["wer"] is not None]
        lines.append(
            f"| {name} | {_share(rows)} | {_share([r for r in rows if r['language'] == 'en'])} | "
            f"{_share([r for r in rows if r['language'] == 'de'])} | "
            f"{f'{statistics.mean(wer):.0%}' if wer else '-'} | {_median([r['stt_seconds'] for r in rows])} | "
            f"{_median([r['decide_seconds'] for r in rows])} |"
        )
    lines += ["", "Times are medians per question. The first question of a run also loads models.", ""]
    failures = [(name, row) for name, rows in results.items() for row in rows if row["problems"]]
    lines += ["## Wrong tool calls", ""]
    if not failures:
        lines.append("None.")
    else:
        lines += ["| Input | Question | Heard | Problem |", "| --- | --- | --- | --- |"]
        for name, row in failures:
            heard = row["heard"].replace("|", "/")
            lines.append(f"| {name} | {row['id']} | {heard} | {'; '.join(row['problems']).replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["make-audio", "run"])
    args = parser.parse_args()
    if args.command == "make-audio":
        print(f"Wrote {make_audio()} questions, quiet and noisy, to {SYNTHETIC_DIR.relative_to(ROOT)}")
    else:
        run()


if __name__ == "__main__":
    main()
