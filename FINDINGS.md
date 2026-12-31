**Status before release:** the listed items were fixed, except two left as they are: `மோகன்`/`Mogan` still matches (item 4, genuinely ambiguous) and `मदन लाल`/`Madna Lal` still rejects (item 8, arguable).

# Verifier findings (ranked)

Run from this folder. `C A B` means: `python3 -B -c "import rules,sys;o=rules.compare(*sys.argv[1:]);print(o['result'],o['code'])" "A" "B"`

## High: different people judged `match`
1. A different father or husband is stripped and called a match. `C "Ram Singh s/o Mohan" "Ram Singh s/o Sohan"` -> match HONORIFIC (also `w/o Ram` / `w/o Shyam`). Should be at most borderline.
2. Initials that look like titles (KM, SH, SM) are deleted. `C "KM Nair" "SH Nair"` -> match; `C "KM Asha" "Asha"` -> match. `Sri Devi`/`Devi`, `Shree Ram`/`Ram`, `Late Kumar`/`Kumar` also match; `Kum Kum Sharma`/`Sharma` -> match.
3. The model can turn a rules `borderline` into `match` (only `likely_reject` is guarded). With a fake MODEL_URL replying `{"decision":"SAME","reason":"EXACT"}`, `Asha Nair`/`Asha Menon` -> match, "names are identical", with differences listing Nair/Menon. Spec: unsure => borderline.
4. Tamil skeleton merges distinct names. `C "ராஜா" "Rasa"` -> match; also `ஜெயா`/`Seya`, `மோகன்`/`Mogan`.
5. `sh`->`s` is applied to all names. `C "Amit Shah" "Amit Sah"` -> match (also `Harsh`/`Hars`, `Usha`/`Usa`). Borderline is safer, at least for surnames.

## Medium: wrong rejects
6. Devanagari/Tamil spelled-out initials are rejected. `C "ए. कुमार" "A Kumar"` -> likely_reject INITIAL_CONFLICT; also `आर के शर्मा`/`R K Sharma`, `एस नायर`/`S Nair`, `ஆர் குமார்`/`R Kumar`.
7. `C "ज्ञान प्रकाश" "Gyan Prakash"` -> likely_reject (ज्ञ romanizes as "jn"; "gy"/"gya" is the usual Hindi spelling).
8. Schwa/cluster spellings are hard rejects rather than borderline: `C "मदन लाल" "Madna Lal"` (arguably different). `C "Sandeep" "Sundeep"` -> likely_reject (a common variant).

## Medium: model path
9. MODEL_TIMEOUT is per socket read, not total. A server trickling a byte every 0.5 s with MODEL_TIMEOUT=2 held the request 6 s; it can hold it indefinitely. Repro: fake endpoint that sends spaces in a loop.
10. Model `reason` is not validated. Reply `{"decision":"SAME"}` -> `code:"None"`; any free text (may echo names) is returned as `code`; `SAME` + `GIVEN_NAME_MISMATCH` -> match with reason "The given name differs." Whitelist codes per decision, else fall back to rules.

## Low
11. `rules.py` docstring says variants were "mined from the training splits only", but `lakshmi laxmi dayal ayyar firoz bos datta datt mohd md` do not occur as words in any train file. Removing them changes no test-file macro-F1 (checked in aggregate, no rows read), so no sign of test tuning; fix the wording.
12. Accent folding is reported as a title difference: `C "José Silva" "Jose Silva"` -> match HONORIFIC.
13. Junk is accepted as a name: `C "123" "456"`, `C "!!a" "@@@"`, emoji -> a verdict instead of 400, though the error text says "with letters".
14. Unsupported methods and bad request lines get the stdlib HTML error page (not JSON, no CORS, echoes the request line). `curl -X PUT localhost:8000/api/check`.
15. `RATE` is per socket IP and there is no cap on threads; a slow body is only cut after 10 s idle. README covers the proxy case only.

## Checked OK
- `python3 -m unittest`: 8 pass. eval.py test numbers match the README table exactly; FA% 0.0 on all test files; train 98.9-100.
- macro-F1 and FA% (non-match predicted match) are computed correctly. The README table omits test_orig, reflexive and sym_reversed (none lower than what is shown).
- Model prompt equals the training prompt byte for byte (also space/app.py); user-turn format and thinking-off match.
- Bad JSON, deep nesting, 3 MB body (413), negative length (411), endpoint 500/garbage/null (rules fallback): all handled.
- 500 concurrent checks all 200 and counted; rate limit gave exactly 30 of 100; X-Forwarded-For does not bypass it.
- Server output contained only the startup line: no names logged.
- Not tested: a real GGUF endpoint.
