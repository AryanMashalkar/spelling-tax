"""Offline analysis of bench/results.json (no model calls). Writes analysis.json and disagreements.json.
Token counts come from bench/token_counts.json if present (see --fetch-tokens URL)."""
import math
import collections, json, pathlib, re, statistics, sys, time, urllib.request

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import app, rules

LABELS = ("match", "borderline", "likely_reject")
SCRIPTS = {"Tamil": (0xB80, 0xBFF), "Devanagari": (0x900, 0x97F), "Telugu": (0xC00, 0xC7F), "Gujarati": (0xA80, 0xAFF), "Bengali": (0x980, 0x9FF)}
MODELS = ("qwen_v6", "irys", "claude", "chatgpt", "gemini", "qwen_base")

def stats(rows):
    """95% Wilson interval per model, and two-sided exact McNemar on the pairs where exactly one of two models is right."""
    right = {}
    for r in rows:
        right.setdefault(r["model"], {})[r["id"]] = r["status"] == "OK" and r["prediction"] == r["gold"]
    def wilson(k, n, z=1.959963984540054):
        mid, half, d = k / n + z * z / (2 * n), z * math.sqrt(k / n * (1 - k / n) / n + z * z / (4 * n * n)), 1 + z * z / n
        return [round(100 * (mid - half) / d, 1), round(100 * (mid + half) / d, 1)]
    def mcnemar(a, b):
        x = sum(right[a][i] and not right[b][i] for i in right[a]); y = sum(right[b][i] and not right[a][i] for i in right[a])
        p = min(1.0, 2 * sum(math.comb(x + y, i) for i in range(min(x, y) + 1)) / 2 ** (x + y))
        return {"only_first_right": x, "only_second_right": y, "p": round(p, 5)}
    return {"wilson95": {m: wilson(sum(v.values()), len(v)) for m, v in right.items()},
            "mcnemar": {f"{a} vs {b}": mcnemar(a, b) for a in ("qwen_v6", "irys") for b in ("claude", "chatgpt", "gemini")}}


def script(a, b):
    return next((n for n, (lo, hi) in SCRIPTS.items() if any(lo <= ord(c) <= hi for c in a + b)), "Latin only")

def score(pairs):
    """pairs: [(gold, prediction)]"""
    n = len(pairs)
    fa = sum(p == "match" and g != "match" for g, p in pairs)
    hfr = sum(p == "likely_reject" and g == "match" for g, p in pairs)
    return {"n": n, "correct": sum(g == p for g, p in pairs), "accuracy": round(100 * sum(g == p for g, p in pairs) / n, 1) if n else None,
            "false_accepts": fa, "hard_false_rejects": hfr, "hard_errors": fa + hfr,
            "borderline_pct": round(100 * sum(p == "borderline" for _, p in pairs) / n, 1) if n else None}

def gate(a, b, prediction):
    out = rules.compare(a, b)
    return app.merge(out, (prediction, out["code"]) if prediction in LABELS else None)["result"]

def fetch_tokens(url, pairs):
    got = []
    for a, b, _ in pairs:
        if script(a, b) == "Latin only": continue
        req = urllib.request.Request(url + "/api/tokens", json.dumps({"name_a": a, "name_b": b}).encode(), {"Content-Type": "application/json"})
        while True:
            try:
                got.append({"a": a, "b": b, "counts": json.load(urllib.request.urlopen(req, timeout=90))["counts"]}); break
            except urllib.error.HTTPError as e:
                if e.code != 429: raise
                time.sleep(15)
    (HERE / "token_counts.json").write_text(json.dumps(got, ensure_ascii=False))

def main():
    d = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    pairs = d["pairs"]
    if "--fetch-tokens" in sys.argv: return fetch_tokens(sys.argv[-1].rstrip("/"), pairs)
    by = collections.defaultdict(dict)
    for r in d["rows"]:
        if r["status"] == "OK": by[r["model"]][(r["name_a"], r["name_b"])] = r
    key = [(a, b) for a, b, _ in pairs]
    gold = {(a, b): g for a, b, g in pairs}
    pred = {m: {k: r["prediction"] for k, r in rows.items()} for m, rows in by.items()}
    models = [m for m in MODELS if len(pred.get(m, {})) == len(pairs)]
    out = {"pairs": len(pairs), "gold": dict(collections.Counter(gold.values())),
           "scores": {m: score([(gold[k], pred[m][k]) for k in key]) for m in ["rules_only", "rules+v6", *models]}}
    gated = {m: {k: gate(*k, pred[m][k]) for k in key} for m in models}
    if "qwen_v6" in gated: assert gated["qwen_v6"] == pred["rules+v6"], "gate differs from the site's hybrid"
    out["gate"] = {m: {"before": out["scores"][m], "after": score([(gold[k], gated[m][k]) for k in key])} for m in models}
    fast = [k for k in key if pred["rules_only"][k] == "match"]
    out["fast_path"] = {"rules_match_pairs": len(fast), "of": len(pairs), "gold_match_among_them": sum(gold[k] == "match" for k in fast),
                        "agreement": {m: sum(pred[m][k] == "match" for k in fast) for m in models}}
    mix = collections.defaultdict(list)
    for k in key: mix[script(*k)].append(k)
    out["per_script"] = {s: {"pairs": len(ks), "models": {m: score([(gold[k], pred[m][k]) for k in ks]) for m in ["rules_only", "rules+v6", *models]}}
                         for s, ks in mix.items()}
    if "qwen_base" in models:
        raw = {k: re.search(r'"decision"\s*:\s*"(\w+)"', by["qwen_base"][k]["output"] or "") for k in key}
        raw = {k: m.group(1) if m else None for k, m in raw.items()}
        valid = [k for k in key if raw[k] in ("SAME", "NEEDS_PROOF", "DIFFERENT")]
        mapped = {k: {"SAME": "match", "NEEDS_PROOF": "borderline", "DIFFERENT": "likely_reject"}.get(raw[k]) or rules.RESULT.get(raw[k], "unparsed") for k in key}
        out["qwen_base"] = {"strict": out["scores"]["qwen_base"], "valid_label_replies": len(valid),
                            "valid_only": score([(gold[k], pred["qwen_base"][k]) for k in valid]),
                            "decision_field_values": dict(collections.Counter(map(str, raw.values()))),
                            "ablation_reason_codes_mapped_to_parent": score([(gold[k], mapped[k]) for k in key]),
                            "two_random_tokens": "stopped at 22 of 100; partial outputs were not saved, so there is no score"}
    counts = HERE / "token_counts.json"
    if counts.exists():
        ratios = collections.defaultdict(list)
        for row in json.loads(counts.read_text()):
            first_indic = any(ord(c) >= 0x900 for c in row["a"])
            for c in row["counts"]:
                hi, lo = (c["a"], c["b"]) if first_indic else (c["b"], c["a"])
                ratios[(c["tokenizer"], script(row["a"], row["b"]))].append(hi / lo)
        out["tokenizer_tax"] = {}
        for (tok, s), v in sorted(ratios.items()):
            out["tokenizer_tax"].setdefault(tok, {})[s] = {"pairs": len(v), "mean": round(statistics.mean(v), 2), "median": round(statistics.median(v), 2), "max": round(max(v), 2)}
    # Failure and disagreement gallery
    wrong = lambda m, k: pred[m][k] != gold[k]
    def card(k, why):
        return {"name_a": k[0], "name_b": k[1], "gold": gold[k], "why": why,
                "verdicts": {m: pred[m][k] for m in ["irys", "qwen_v6", "rules_only", "rules+v6", "claude", "chatgpt", "gemini", "qwen_base"] if m in pred}}
    picked = {}
    for m, name in (("irys", "Irys"), ("qwen_v6", "v6")):
        for k in key:
            if wrong(m, k) and "borderline" not in (gold[k], pred[m][k]):
                picked[k] = picked.get(k, f"{name} {'false accept' if pred[m][k] == 'match' else 'hard false reject'}")
    others = [m for m in ("gemini", "chatgpt") if m in pred]
    both = [k for k in key if not wrong("irys", k) and not wrong("qwen_v6", k) and any(wrong(m, k) for m in others)]
    sharp = lambda k: (sum(wrong(m, k) and pred[m][k] == "match" for m in others), sum(wrong(m, k) for m in others), sum(wrong(m, k) for m in models))
    both.sort(key=sharp, reverse=True)
    for k in both:
        if len(picked) >= 14: break
        picked[k] = "Irys and v6 right; " + " and ".join(x for x in ("Gemini" if wrong("gemini", k) else "", "ChatGPT" if wrong("chatgpt", k) else "") if x) + " wrong"
    cards = [card(k, why) for k, why in picked.items()]
    (HERE / "disagreements.json").write_text(json.dumps(cards, ensure_ascii=False, indent=1))
    out["stats"] = stats(json.loads((HERE / "results.json").read_text(encoding="utf-8"))["rows"])
    (HERE / "analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({"gate": {m: [(v[x]["accuracy"], v[x]["false_accepts"], v[x]["hard_false_rejects"], v[x]["borderline_pct"]) for x in ("before", "after")] for m, v in out["gate"].items()},
                      "rules": out["scores"]["rules_only"], "fast": out["fast_path"],
                      "per_script_acc": {s: {m: x["accuracy"] for m, x in v["models"].items()} for s, v in out["per_script"].items()},
                      "base": {k: (v if not isinstance(v, dict) else v.get("accuracy", v)) for k, v in out.get("qwen_base", {}).items()}}))
    for c in cards: print(c["name_a"], "|", c["name_b"], c["gold"], c["why"])

if __name__ == "__main__":
    main()
