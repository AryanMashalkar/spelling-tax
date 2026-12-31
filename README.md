---
title: The Spelling Tax
emoji: 🔤
colorFrom: indigo
colorTo: red
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# The Spelling Tax (backend)

**Informational only. Never enter real ID numbers. Not a PAN, Aadhaar or EPFO decision.** Checked names are not logged or stored; only pairs you choose to flag are saved.


**Live:** https://spelling-tax.onrender.com (free instance, rules only; it sleeps when idle, so the first load can take about a minute).
## Run
`python3 app.py` then open http://localhost:8000 (no installs needed; `pip install -r requirements.txt` adds token counts).

## Benchmark
`git clone https://github.com/AryanMashalkar/kyc-name-match-judge ../aryanmashalkar/kyc-name-match-judge` (or set `KYC_REPO`), then `python3 bench/run_benchmark.py`. Models without credentials are written as PENDING. See `.env.example`, and `--help` for importing answers from web-only tools. Results go to `bench/results.json` and `.csv`.

![Benchmark chart](bench/benchmark_chart.png)

100 held-out pairs (60 from the v6 blind test, 40 document-format). "False accept" is a `match` on a pair that is not one; "hard false reject" is `likely_reject` on a true match.

| Model | Accuracy | False accepts (of 54) | Hard false rejects |
|---|---|---|---|
| Qwen3.5-4B v6 (this project) | 98.0% | 2 (3.7%) | 0 |
| Irys, web, Thorough mode | 98.0% | 1 (1.9%) | 1 |
| Rules only (what the free deploy runs) | 90.0% | 0 | 9 |
| ChatGPT, web | 89.0% | 3 (5.6%) | 1 |
| Rules + v6 (only when v6 is connected) | 88.0% | 0 | 0 |
| Gemini, web, model "Auto" | 84.0% | 14 (25.9%) | 2 |
| Base Qwen3.5-4B (Q8, CPU) | 25.0% | 0 | 1 |
| Claude | PENDING | PENDING | PENDING |

Read with care:
- The pairs are mostly synthetic and follow the labelling policy v6 was trained on. The other models were not trained on it. A 1 or 2 pair difference means nothing at this size.
- Web tools were run by hand in free chats, 20 to 50 pairs per prompt (ChatGPT 20, Irys and Gemini 50). Only the decision field was saved, and the exact prompt wording was not.
- Base Qwen got v6's short prompt. 67 of its 100 replies used a label that is not allowed (mostly `SCRIPT_VARIANT` as the decision), counted as wrong.
- In the hybrid gate, 12 disagreements go to `borderline`.

## Model and deploy
The v6 weights are not in this repo (see [AryanM121 on Hugging Face](https://huggingface.co/AryanM121/kyc-name-match-judge-qwen3.5-4b-v6-GGUF)). Point `MODEL_URL` or `HF_ENDPOINT` at a server running them; otherwise the site runs rules-only and says so. The live site is a Render free web service built from `Dockerfile`.

To run v6 locally: `pip install llama-cpp-python jinja2`, then `python bench/serve_gguf.py v6.gguf` and set `MODEL_URL=http://127.0.0.1:8081`.

## Routes
`GET /`, `/api/health`, `/api/stats`, `/bench/results.json`; `POST /api/check`, `/api/tokens`, `/api/flag`.

## Demo, codes and examples

Open `http://127.0.0.1:8000/` for a phone-friendly demo page (no external assets). `code` values are stable:
**match**: `EXACT`, `HONORIFIC`, `REORDERED`, `SPELLING_VARIANT`, `SCRIPT_VARIANT`; **borderline**: `INITIALS`, `INITIAL_ORDER`, `MISSING_PART`, `SURNAME_MISMATCH`, `SOUND`, `NEAR_SPELLING`, `RELATION_MISMATCH`, `AMBIGUOUS_TITLE`; **likely_reject**: `GIVEN_NAME_MISMATCH`, `MIDDLE_NAME_MISMATCH`, `INITIAL_CONFLICT`, `GENDER_SUFFIX`.
Errors are `{"error","code"}` with `BAD_INPUT`, `LENGTH_REQUIRED`, `TOO_LARGE`, `RATE_LIMITED`, `NOT_FOUND` or `UNSUPPORTED`.

`Asha Nair` / `NAIR ASHA`

```json
{"result": "match", "code": "REORDERED", "reasons": ["The same name parts appear in a different order."], "differences": [], "source": "rules", "disclaimer": "An estimate only, not an official PAN, Aadhaar or EPFO decision."}
```

`Aryan Nair` / `Arian Nair`

```json
{"result": "borderline", "code": "NEAR_SPELLING", "reasons": ["The spellings are close (for example y / i or dh / d) but not proven to be the same name."], "differences": [{"a": "Aryan", "b": "Arian", "note": "near spelling"}], "source": "rules", "disclaimer": "An estimate only, not an official PAN, Aadhaar or EPFO decision."}
```

`{"name_a":"Asha"}` gives status 400:

```json
{"error": "send JSON with name_a and name_b, each 1-100 characters with letters", "code": "BAD_INPUT"}
```

## Privacy

Checked names are not logged or stored; flagged pairs are saved in `DATA_DIR`. With `MODEL_URL` set, both names are sent to that endpoint, so run one you control
(and check its own logging).

## Optional model

Set `MODEL_URL` to an OpenAI-compatible server (llama.cpp with `--jinja`) serving the v6 GGUF. On timeout or bad
output (including an unknown reason code) the rules answer. `source` says who decided: `rules`, `model`, or `model+rules` (the model said match, the
rules did not, so the answer is `borderline`).

The model, data and weights are not copied here:
[repo](https://github.com/AryanMashalkar/kyc-name-match-judge) ·
[model](https://huggingface.co/AryanM121/kyc-name-match-judge-qwen3.5-4b-v6) ·
[GGUF](https://huggingface.co/AryanM121/kyc-name-match-judge-qwen3.5-4b-v6-GGUF) ·
[dataset](https://huggingface.co/datasets/AryanM121/indian-kyc-name-pairs-v6)

## Rules-only scores

F1 is the three-class macro-F1 over the labels present; F1-2 is match vs not-match, where `borderline` counts as not-match (a
borderline answer on a true match still counts against it); bl% is the share answered borderline. `eval.py` also prints
recall per class. Rules were tuned on the training files only. The data is synthetic or curated, so real documents will differ.

| Held-out file | F1 | FA% | F1-2 | acc | bl% |
|---|---|---|---|---|---|
| test | 93.4 | 0.0 | 92.8 | 93.0 | 34.1 |
| test_v2 | 91.0 | 0.0 | 90.4 | 90.5 | 36.4 |
| cross-script | 83.2 | 0.0 | 85.3 | 83.6 | 38.2 |
| OOD India | 89.9 | 0.0 | 91.2 | 90.0 | 35.3 |
| document formats | 93.7 | 0.0 | 92.8 | 93.9 | 37.2 |
| real spellings (230) | 59.5 | 0.0 | 89.1 | 88.7 | 2.2 |
| Aksharantar blind (200) | 56.6 | 0.0 | 84.7 | 85.0 | 0.5 |

On a file with no `borderline` rows, even one such answer adds a zero-score class to F1 (likely why the last two rows are low).
Near spellings (y/i, au/ou, dh/d and similar) and unlisted `s`/`sh` differences return `borderline`, never `match`.

## Known gaps

- A leading Shri / Sri on one side only is `borderline` (it can be part of a name), so true title-only pairs lose `match`.
- Spelling variants outside the built-in list and near-spelling rules are usually rejected (see the real-spellings row).
- Transliteration is approximate, mainly Devanagari; other Indic scripts are mapped onto it; no Urdu script.
- The v6 model path is benchmarked on 100 pairs on CPU only (`bench/results.json`); not on a hosted endpoint.
- The check count persists across restarts when the Upstash env vars are set; otherwise it lives in `DATA_DIR`, which some hosts wipe.

## Front end
`demo.html` is served at `/`. It embeds a subset of Rozha One (SIL Open Font License 1.1, Indian Type Foundry).
