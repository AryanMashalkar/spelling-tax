# The Spelling Tax: can AI tell whether two Indian names are the same person?

Track 1 report by Aryan Mashalkar. Live demo: https://spelling-tax.onrender.com · Code and raw results: https://github.com/AryanMashalkar/spelling-tax · Pull request to Irys: https://github.com/dl1683/irys-stateful-swarms/pull/77

**Problem.** PAN, Aadhaar and EPF records often spell one name differently (Laxmi Devi, Lakshmi Devi, लक्ष्मी देवी). A mismatch can stall a claim. Treating two different people as one is worse.

**Headline findings** (100 held-out pairs)

- Irys and my fine-tuned Qwen3.5-4B (v6) tied at 98% accuracy. Irys had 1 false accept, v6 had 2. Claude scored 97%. At this size none of these is shown to be better.
- A rules gate removed every false accept for v6, Irys, Claude, ChatGPT and Gemini, and cut their hard errors. The price was accuracy: more pairs went to a human.
- Only Rules + v6 had zero hard errors. The same base model without fine-tuning scored 25%, with 67 of 100 replies using a label that is not allowed.

| System | Accuracy | False accepts (of 54) | Hard false rejects (of 46) |
|---|---|---|---|
| v6 | 98% | 2 | 0 |
| Irys (web) | 98% | 1 | 1 |
| Claude | 97% | 2 | 1 |
| Rules only (live fallback) | 90% | 0 | 9 |
| ChatGPT (web) | 89% | 3 | 1 |
| Rules + v6 | 88% | 0 | 0 |
| Gemini (web) | 84% | 14 | 2 |
| Base Qwen3.5-4B (67/100 disallowed labels) | 25% | 0 | 1 |

![](bench/chart.png)

<!--pagebreak-->

## Method and data

- 100 pairs: 60 from the v6 project's blind test and 40 written like document formats. 46 should match, 43 should be rejected, 11 are borderline. 37 are Latin only and 63 cross script.
- The pairs are mostly synthetic and follow the labelling policy v6 was trained on. This favours v6.
- A false accept is `match` on a pair that is not one. A hard false reject is `likely_reject` on a true match. Hard errors are the two added together. Deferred means `borderline`.
- v6 and base Qwen ran locally (Q8, CPU) and their full prompts and replies are saved.
- ChatGPT (20 pairs per prompt), Irys and Gemini (50) were run by hand in free web chats. Only decisions were saved, not reasons or the exact prompt wording. Gemini's model was set to "Auto".
- Claude (Sonnet 5.6) ran in two fresh sub-agents given only the names, 50 pairs each, no tools and no correct answers. The prompts are in `bench/claude_prompt_*.txt`.
- Each system ran once.
- 95% Wilson intervals for accuracy (%): v6 and Irys 93.0–99.4, Claude 91.5–99.0, Rules only 82.6–94.5, ChatGPT 81.4–93.7, Rules + v6 80.2–93.0, Gemini 75.6–89.9, base Qwen 17.5–34.3. Paired exact McNemar: neither v6 nor Irys differs detectably from Claude (p = 1.0); against ChatGPT p = 0.012 (v6) and 0.004 (Irys), against Gemini p = 0.0001 for both. These are uncorrected: v6 against ChatGPT would not survive a correction for six comparisons.

## The rules gate on every model

The site never lets a model turn a rules non-match into `match`; disagreement becomes `borderline`. I applied the same gate offline to every model's saved decisions.

![](bench/gate_ablation.png)

| Model | Alone: accuracy, hard errors, deferred | With gate: accuracy, hard errors, deferred |
|---|---|---|
| v6 | 98%, 2, 11% | 88%, 0, 23% |
| Irys | 98%, 2, 11% | 89%, 1, 21% |
| Claude | 97%, 3, 11% | 88%, 1, 22% |
| ChatGPT | 89%, 4, 18% | 81%, 1, 29% |
| Gemini | 84%, 16, 11% | 75%, 2, 34% |
| Base Qwen | 25%, 1, 3% | 83%, 8, 8% |

Read this carefully. Zero false accepts after the gate is guaranteed by its design, because the rules made no false accept on this set. The finding is the size of the trade: 8 to 10 points of accuracy for models that were already strong. It does not remove hard false rejects. Base Qwen's gated numbers mostly reflect the rules filling in for replies it could not use.

**Fast path.** The rules said `match` on 36 pairs, all truly matches. v6, Irys, Claude and ChatGPT agreed on all 36 and Gemini on 35, so skipping the model there would save 36% of model calls on this set.

## By script

![](bench/per_script_heatmap.png)

Groups are small, so read single cells with caution. Rules are weakest on Telugu (75%) and Bengali (80%).

## Tokenizer tax

The same name costs more tokens in an Indic script than in Latin. Counts are from the real tokenizers on the 63 cross-script pairs.

![](bench/tokenizer_tax.png)

With cl100k_base the mean ratio runs from 2.1x (Devanagari) to 4.5x (Telugu). With the newer o200k_base and Qwen3.5 tokenizers it is 1.1x to 1.7x. This measures cost and length, not accuracy; I did not test whether it causes errors.

## Failures and disagreements

| Pair | Truth | What happened |
|---|---|---|
| Srinivasa / ஸ்ரீநிவாசன் | reject | Irys false accept |
| ટૂંકા / Tuka | match | Irys hard false reject |
| Karime / করিম | reject | v6 false accept |
| Susmita / সুমিতা | reject | v6 false accept |
| Geethi / गीथ | reject | Irys and v6 right; ChatGPT and Gemini wrong |
| Umangi / ઉમંગ | reject | Irys and v6 right; ChatGPT and Gemini wrong |
| धनी / Dhan | reject | Irys and v6 right; ChatGPT and Gemini wrong |
| मीता / Meetu | reject | Irys and v6 right; Gemini wrong |
| Bala / பாலு | reject | Irys and v6 right; Gemini wrong |

All verdicts for 14 such pairs are in `bench/disagreements.json` and on the live site.

## Base Qwen: format or reasoning?

- Strict score: 25%. It put a reason code such as `SCRIPT_VARIANT` in the decision field in 67 of 100 replies.
- On the 33 replies with a valid label it was right 75.8% of the time. These are not a random sample.
- Ablation, not a benchmark score: mapping each reason code to its parent decision gives 61%.
- So part of the gap is format and a large part is judgment. A run with two random tokens added was stopped at 22 of 100 and has no score.

> **Long-file stress test (one run each).** An invented case file of 24 documents (22,000 words) with planted name traps. **Irys did clearly better than this project's Matter Audit.**
> Irys: 10 of 10 same-person spelling pairs linked, 0 of 6 look-alike pairs wrongly merged, 6 of 6 warned, and it caught two different men both written "Rajesh Patel".
> Matter Audit (rules only): 6 of 10, 0 of 6, 3 of 6, and it missed the two men, because it reads only names after a title or role label.
> Limits: this project wrote the file and the answer key. 97.1% of it is filler with no names, so names are easier to spot than in real files. Variants share no ID numbers. Irys was run by hand; titles such as "Shri" are ignored in scoring. Matter Audit was called directly, as the file exceeds the site's 20,000-character limit. Files and scorer: `bench/stress/`.

## Contribution to Irys: a name check for Blackboard MCP

The Blackboard stores names as free text and does not compare them. The pull request adds `entity_resolution`, a read-only tool that is off unless `BLACKBOARD_ENTITY_RESOLUTION=1`. It reads names from records, compares them with plain rules across Indic scripts, and reports likely same-person pairs, pairs that need proof and pairs easy to mix up. It never edits the board. On four synthetic documents it flags three spellings of Laxmi Devi as likely one person and keeps Amit / Sumit Sharma and R. / S. Kumar apart. It has 30 new tests; the existing suites pass. This is a test on synthetic data, not an accuracy claim.

## Privacy and limits

- Checked names are not stored; only pairs a user chooses to flag are saved. Never enter real ID numbers.
- Model weights are not in the repository.
- The live site runs Rules + v6 while a small free-credit CPU server lasts, and falls back to rules only (90%, no false accepts, 9 hard false rejects). The benchmark scores were not re-measured on that server.
- The check counter on the free host can reset and may include my own test checks.
- 100 mostly synthetic pairs cannot show how this behaves on real documents.
- Known misses: மோகன் / Mogan still matches, and मदन लाल / Madna Lal is still rejected.
- An estimate only, not a PAN, Aadhaar or EPFO decision.
