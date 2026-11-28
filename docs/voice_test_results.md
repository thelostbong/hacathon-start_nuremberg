# Voice agent test results

Run on 2026-11-28 with `claude-haiku-5-5` and faster-whisper on the cuda.
Written by `python -m src.voice.test_set run`. The questions are in `data/voice_tests/questions.json`.

Only the tool choice and its arguments are scored. The forecast itself is not part of this test.

**Synthetic audio** is the question read by a Piper voice; the noisy version adds made-up
kitchen noise at 5 dB SNR. It is not a replacement for real recordings of the team.
Rows for recorded audio appear once files are in `data/voice_tests/recorded/`.

| Input | All | English | German | Word error rate | Speech to text | Agent decision |
| --- | --- | --- | --- | --- | --- | --- |
| text | 40/40 (100%) | 20/20 (100%) | 20/20 (100%) | - | - | 1.06 s |
| synthetic quiet | 39/40 (98%) | 20/20 (100%) | 19/20 (95%) | 5% | 0.67 s | 1.00 s |
| synthetic noisy | 36/40 (90%) | 19/20 (95%) | 17/20 (85%) | 5% | 0.69 s | 0.97 s |

Times are medians per question. The first question of a run also loads models.

## Wrong tool calls

| Input | Question | Heard | Problem |
| --- | --- | --- | --- |
| synthetic quiet | de13 | Wie viel Personal brauchen wir ans Anstagmittag? | days [], expected ['2026-11-28'] |
| synthetic noisy | en20 | Oh, the hen, what was it? | tool help, expected not_understood |
| synthetic noisy | de09 | Die Lieferung ist da, 25 kg Mil und 1 kg Hefe. | items [('fresh yeast', 1000.0), (None, None)], expected [('flour 00', 25000.0), ('fresh yeast', 1000.0)] |
| synthetic noisy | de13 | Wie viel Personal brauchen wir am Sonntagmittag? | days ['2026-11-29'], expected ['2026-11-28'] |
| synthetic noisy | de20 | Hey also, Resting Star! | tool help, expected not_understood |
