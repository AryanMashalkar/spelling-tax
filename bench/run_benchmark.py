"""Head-to-head on name pairs. Nothing is invented: a model without credentials is written as PENDING.

python bench/run_benchmark.py                          # all models, pairs from the held-out repo data
python bench/run_benchmark.py --models rules_only,qwen_v6
python bench/run_benchmark.py --data my_pairs.csv      # columns name_a,name_b,decision (SAME|NEEDS_PROOF|DIFFERENT)
python bench/run_benchmark.py --import irys=irys.csv   # web-only tools: columns id,reply (ids from --export-prompts)
Results of models not run this time are kept from the previous results.json.
"""
import argparse, csv, json, os, pathlib, random, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import app, model, rules

LABEL = {"SAME": "match", "NEEDS_PROOF": "borderline", "DIFFERENT": "likely_reject"}
REPO = os.environ.get("KYC_REPO", str(HERE.parent.parent / "aryanmashalkar" / "kyc-name-match-judge"))
HELD_OUT = [("data/v6/test_akblind.jsonl", 60), ("data/v5/test_docformat.jsonl", 40)]
MODELS = ["rules_only", "qwen_v6", "rules+v6", "qwen_base", "irys", "claude", "chatgpt"]
WORDS = "amber canal ledger monsoon pepper quartz saddle violin walnut zebra".split()

def load(path, seed=7):
    """-> [{id, name_a, name_b, gold, source}]"""
    if path:
        path = pathlib.Path(path)
        text = path.read_text(encoding="utf-8-sig")
        rows = [json.loads(x) for x in text.splitlines() if x.strip()] if path.suffix == ".jsonl" else list(csv.DictReader(text.splitlines()))
        picked = [(path.name, r) for r in rows]
    elif all((pathlib.Path(REPO) / f).exists() for f, _ in HELD_OUT):
        picked = []
        for f, n in HELD_OUT:
            rows = [json.loads(x) for x in (pathlib.Path(REPO) / f).read_text(encoding="utf-8").splitlines() if x.strip()]
            picked += [(f, r) for r in random.Random(seed).sample(rows, min(n, len(rows)))]
    else:
        print(f"held-out data not found under {REPO} (set KYC_REPO or --data); using bench/template.csv")
        return load(HERE / "template.csv")
    return [{"id": i, "name_a": r["name_a"], "name_b": r["name_b"], "gold": LABEL[r["decision"]], "source": src}
            for i, (src, r) in enumerate(picked, 1)]

def post(url, body, headers):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=float(os.environ.get("BENCH_TIMEOUT", "180"))) as r: return json.load(r)

def openai_style(url, name, key="", **extra):
    if not url.endswith("/chat/completions"):
        url = url.rstrip("/") + ("/chat/completions" if url.rstrip("/").endswith("/v1") else "/v1/chat/completions")
    def call(prompt):
        d = post(url, {"model": name, "messages": [{"role": "user", "content": prompt}], **extra},
                 {"Authorization": "Bearer " + key} if key else {})
        use = d.get("usage") or {}
        return d["choices"][0]["message"]["content"], use.get("prompt_tokens"), use.get("completion_tokens")
    return call

def claude(key, name):
    def call(prompt):
        d = post("https://api.anthropic.com/v1/messages", {"model": name, "max_tokens": 1024, "messages": [{"role": "user", "content": prompt}]},
                 {"x-api-key": key, "anthropic-version": "2023-06-01"})
        return "".join(x.get("text", "") for x in d["content"]), d["usage"]["input_tokens"], d["usage"]["output_tokens"]
    return call

def client(model_name):
    """-> (call, exact model id) or None when the credentials are not set."""
    env = os.environ.get
    local = {"temperature": 0, "max_tokens": 64, "chat_template_kwargs": {"enable_thinking": False}}
    if model_name == "qwen_v6" and (url := env("V6_URL") or model.endpoint()):
        name = env("MODEL_NAME", "kyc-judge")
        return openai_style(url, name, env("HF_TOKEN", ""), **local), env("MODEL_LABEL", "Qwen3.5-4B v6")
    if model_name == "qwen_base" and (url := env("BASE_URL")):
        name = env("BASE_MODEL", "Qwen/Qwen3.5-4B")
        return openai_style(url, name, env("HF_TOKEN", ""), **local), name
    if model_name == "irys" and (url := env("IRYS_URL")) and (key := env("IRYS_API_KEY")):
        name = env("IRYS_MODEL", "irys")
        return openai_style(url, name, key), name
    if model_name == "claude" and (key := env("ANTHROPIC_API_KEY")):
        name = env("CLAUDE_MODEL", "claude-sonnet-5-6")
        return claude(key, name), name
    if model_name == "chatgpt" and (key := env("OPENAI_API_KEY")) and (name := env("OPENAI_MODEL")):
        return openai_style("https://api.openai.com/v1", name, key), name
    return None

def row(case, name, **kw):
    return {**case, "model": name, "status": "OK", "prediction": None, "prompt": None, "output": None,
            "input_tokens": None, "output_tokens": None, "latency_ms": None, **kw}

def verdict(reply):
    got = model.parse(reply or "")
    if got: return got[0]
    try:  # accept a valid decision even if the reason code is off
        import re
        return model.DECISIONS[json.loads(re.search(r"\{.*?\}", reply.split("</think>")[-1], re.S).group())["decision"]]
    except Exception:
        return "unparsed"

def run(name, cases, two_random):
    if name.startswith("rules_only"):
        out = []
        for c in cases:
            start = time.perf_counter()
            try: said = rules.compare(c["name_a"], c["name_b"])["result"]
            except ValueError: said = "borderline"
            out.append(row(c, name, prediction=said, latency_ms=round((time.perf_counter() - start) * 1000, 2)))
        return out, "rules.py"
    found = client(name.split("+2rand")[0])
    if not found: return [row(c, name, status="PENDING") for c in cases], None
    call, exact, out, rng, fails = *found, [], random.Random(11), 0
    for c in cases:
        prompt = model.prompt(c["name_a"], c["name_b"])
        if two_random: prompt = " ".join(rng.sample(WORDS, 2)) + "\n" + prompt
        start = time.perf_counter()
        try:
            if fails >= 3: raise OSError("skipped after 3 failures")
            reply, tin, tout = call(prompt)
            out.append(row(c, name, prompt=prompt, output=reply, prediction=verdict(reply), input_tokens=tin,
                           output_tokens=tout, latency_ms=round((time.perf_counter() - start) * 1000)))
            fails = 0
        except Exception as e:
            fails += 1
            out.append(row(c, name, prompt=prompt, status="ERROR", output=type(e).__name__))
        print(f"\r{name} {c['id']}/{len(cases)}", end="", file=sys.stderr, flush=True)
    return out, exact

def imported(name, path, cases):
    replies = {int(r["id"]): r["reply"] for r in csv.DictReader(pathlib.Path(path).read_text(encoding="utf-8-sig").splitlines()) if r["reply"].strip()}
    return [row(c, name, prompt=model.prompt(c["name_a"], c["name_b"]), output=replies[c["id"]], prediction=verdict(replies[c["id"]]))
            if c["id"] in replies else row(c, name, status="PENDING") for c in cases]

def hybrid(cases, v6_rows):
    """The website's answer: the v6 reply merged with the rules, from the same replies."""
    out = []
    for c, r in zip(cases, v6_rows):
        if r["status"] != "OK": out.append(row(c, "rules+v6", status=r["status"])); continue
        try: said = app.merge(rules.compare(c["name_a"], c["name_b"]), model.parse(r["output"] or ""))["result"]
        except ValueError: said = "borderline"
        out.append(row(c, "rules+v6", prediction=said))
    return out

def summarise(name, rows, exact):
    ok = [r for r in rows if r["status"] == "OK"]
    other = [r for r in ok if r["gold"] != "match"]
    times = [r["latency_ms"] for r in ok if r["latency_ms"] is not None]
    pct = lambda hits, of: round(100 * hits / len(of), 1) if of else None
    status = "OK" if len(ok) == len(rows) else "PARTIAL" if ok else rows[0]["status"]
    return {"model": name, "exact_model": exact, "status": status, "n": len(ok),
            "accuracy": pct(sum(r["prediction"] == r["gold"] for r in ok), ok),
            "false_accept": pct(sum(r["prediction"] == "match" for r in other), other),
            "avg_ms": round(sum(times) / len(times), 1) if times else None}

LABELS = {"claude": "Claude Sonnet 5.6, fresh sub-agent given names only, 50 pairs per prompt, decision only",
          "chatgpt": "ChatGPT web, 20 pairs per prompt, decision only", "irys": "Irys web (Thorough), 50 pairs per prompt, decision only",
          "gemini": "Gemini web (model Auto), 50 pairs per prompt, decision only"}

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--data")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", default=str(HERE))
    ap.add_argument("--two-random-tokens", action="store_true", help="prepend two random words to qwen_base (text-level proxy only)")
    ap.add_argument("--import", dest="imports", action="append", default=[], metavar="MODEL=FILE")
    ap.add_argument("--export-prompts", metavar="FILE")
    args = ap.parse_args(argv)
    cases = load(args.data)[:args.limit]
    if args.export_prompts:
        with open(args.export_prompts, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([["id", "prompt"], *([c["id"], model.prompt(c["name_a"], c["name_b"])] for c in cases)])
        return
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    try: old = json.loads((out / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): old = {"pairs": [], "summary": [], "rows": []}
    pairs = [[c["name_a"], c["name_b"], c["gold"]] for c in cases]
    if old["pairs"] != pairs: old = {"summary": [], "rows": []}  # different pairs: old results are not comparable
    rows = {s["model"]: [r for r in old["rows"] if r["model"] == s["model"]] for s in old["summary"]}
    exact = {s["model"]: s["exact_model"] for s in old["summary"]}
    imports = dict(x.split("=", 1) for x in args.imports)
    wanted = [] if imports and args.models == ",".join(MODELS) else args.models.split(",")
    for name in wanted:
        if name == "rules+v6": continue
        if name == "qwen_base" and args.two_random_tokens: name += "+2rand"
        got, who = run(name, cases, name.endswith("+2rand"))
        if got[0]["status"] != "PENDING" or name not in rows: rows[name], exact[name] = got, who
    for name, path in imports.items():
        rows[name], exact[name] = imported(name, path, cases), LABELS.get(name, "manual import")
    if "qwen_v6" in rows: rows["rules+v6"], exact["rules+v6"] = hybrid(cases, rows["qwen_v6"]), "rules.py + qwen_v6"
    summary = [summarise(n, r, exact.get(n)) for n, r in rows.items()]
    flat = [r for group in rows.values() for r in group]
    (out / "results.json").write_text(json.dumps({"pairs": pairs, "summary": summary, "rows": flat}, ensure_ascii=False), encoding="utf-8")
    with open(out / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=flat[0].keys()); w.writeheader(); w.writerows(flat)
    print(file=sys.stderr)
    for s in summary: print(f"{s['model']:14}{s['status']:8} n={s['n']:<4} acc={s['accuracy']} false_accept={s['false_accept']} avg_ms={s['avg_ms']}")

if __name__ == "__main__":
    main()
