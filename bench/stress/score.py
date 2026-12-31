"""python3 bench/stress/score.py                 -> scores this project's rules check on case.txt
python3 bench/stress/score.py reply.json [...]  -> also scores saved model replies (the JSON asked for in prompt.txt)"""
import itertools, json, pathlib, re, sys

here = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent.parent))
import matter

truth = json.loads((here / "truth.json").read_text(encoding="utf-8"))
norm = lambda s: " ".join(s.split()).casefold().removeprefix("shri ")  # a title is not part of the name
pairs = lambda group: {frozenset(p) for p in itertools.combinations(sorted({norm(n) for n in group}), 2)}

def score(groups, warned, namesake):
    same = set().union(*(pairs(g) for g in truth["same"]))
    different = set().union(*(pairs(g) for g in truth["different"]))
    merged = set().union(*(pairs(g) for g in groups)) if groups else set()
    warned = set().union(*(pairs(g) for g in warned)) if warned else set()
    return {"same_person_pairs_linked": f"{len(same & merged)}/{len(same)}",
            "look_alikes_wrongly_merged": f"{len(different & merged)}/{len(different)}",
            "look_alikes_warned": f"{len(different & warned)}/{len(different)}",
            "other_pairs_linked": len(merged - same - different),
            "namesake_caught": norm(truth["namesake"]) in map(norm, namesake)}

def ours():
    matter.MAX_NAMES = 500
    docs = re.split(r"^===== .* =====$", (here / "case.txt").read_text(encoding="utf-8"), flags=re.M)[1:]
    r = matter.audit([(f"Document {i + 1}", t) for i, t in enumerate(docs)])
    link = lambda k: [[p["a"], p["b"]] for p in r[k]]
    return score(link("false_splits"), link("merge_risks"), []), r

if __name__ == "__main__":
    result, raw = ours()
    print("rules matter audit", json.dumps(result), "| names found", len(raw["names"]), "| needs proof", len(raw["needs_proof"]))
    for f in sys.argv[1:]:
        text = pathlib.Path(f).read_text(encoding="utf-8")
        d = json.loads(text[text.index("{"):text.rindex("}") + 1])
        print(pathlib.Path(f).stem, json.dumps(score(d.get("same_person_groups", []), d.get("do_not_merge", []), d.get("one_spelling_two_people", []))))
