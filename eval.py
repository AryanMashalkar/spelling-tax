"""Scores per file. Prints scores only, never rows.
F1 (3-class macro over labels present), FA%, F1-2 (match vs not-match macro, borderline counts as not-match),
acc (exact 3-class), rec-* (recall per gold class), bl% (share answered borderline).
python eval.py [repo_dir]           held-out test files
python eval.py [repo_dir] --train   training files (the only ones used for tuning)
Uses the rules; --model also uses MODEL_URL."""
import json, pathlib, sys
import app, rules

LABEL = {"SAME": "match", "NEEDS_PROOF": "borderline", "DIFFERENT": "likely_reject"}

def macro(gold, pred, labels):
    f1 = []
    for lab in labels:
        tp = sum(g == lab == p for g, p in zip(gold, pred))
        wrong = sum((g == lab) != (p == lab) for g, p in zip(gold, pred))
        if tp or wrong: f1.append(2 * tp / (2 * tp + wrong))
    return 100 * sum(f1) / len(f1)

def score(gold, pred):
    pct = lambda hit: 100 * sum(hit) / len(hit) if hit else None
    two = [[x == "match" for x in xs] for xs in (gold, pred)]
    recall = [pct([p == g for g, p in zip(gold, pred) if g == lab]) for lab in LABEL.values()]
    return [macro(gold, pred, LABEL.values()), pct([p == "match" for g, p in zip(gold, pred) if g != "match"]) or 0.0,
            macro(*two, (True, False)), pct([g == p for g, p in zip(gold, pred)]), *recall,
            pct([p == "borderline" for p in pred])]

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    data = pathlib.Path(args[0] if args else "../aryanmashalkar/kyc-name-match-judge") / "data"
    run = app.check if "--model" in sys.argv else rules.compare
    kind = "train" if "--train" in sys.argv else "test"
    files = sorted(f for f in data.rglob("*.jsonl")
                   if (kind in f.name or kind == "test" and "blind" in f.name) and "upload" not in f.name)
    if not files: sys.exit(f"no {kind} files under {data}")
    print(f"{'file':30}{'n':>6}" + "".join(f"{h:>9}" for h in "F1 FA% F1-2 acc rec-same rec-bl rec-diff bl%".split()))
    for f in files:
        gold, pred = [], []
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            gold.append(LABEL[r["decision"]])
            try: pred.append(run(r["name_a"], r["name_b"])["result"])
            except ValueError: pred.append("borderline")
        cells = "".join(f"{'-':>9}" if v is None else f"{v:9.1f}" for v in score(gold, pred))
        print(f"{str(f.relative_to(data)):30}{len(gold):6}{cells}")
