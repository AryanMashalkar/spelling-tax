"""Matter Audit: find party names in several documents and say which are one person split across spellings,
which need proof, and which two look alike but must not be merged. Rules only; nothing is stored."""
import difflib, re, unicodedata

import rules

MAX_DOCS, MAX_CHARS, MAX_NAMES = 10, 20_000, 60
TITLE = r"(?:Shri|Smt\.?|Sri|Mr\.?|Mrs\.?|Ms\.?|Dr\.?|श्रीमती|श्री)"
ROLE = (r"(?:Name|Party|Nominee|Witness|Deponent|Seller|Buyer|Purchaser|Vendor|Applicant|Claimant|Member|Owner|Heir|"
        r"Petitioner|Respondent|Borrower|Guarantor|Tenant|Landlord|नाम)[ \t]*:")
WORD = r"(?:[A-Z]\.|[A-Z][A-Za-z'’]*|[\u0900-\u0963\u0971-\u0d7f]+)"
NAME = rf"{WORD}(?:(?:(?<=\.)[ \t]*|[ \t]+){WORD}){{0,3}}"
# a name is only picked up after a title or a role label, so unlabelled names in running text are missed
MENTION = re.compile(rf"(?<![A-Za-z\u0900-\u0d7f])(?:(?:{ROLE})[ \t]*(?:{TITLE}[ \t]+)?|{TITLE}[ \t]+)({NAME})")

def extract(documents):
    """-> [{"name", "seen": [{"doc", "line"}]}] in order of first appearance."""
    found = {}
    for doc, text in documents:
        for line in unicodedata.normalize("NFC", text).splitlines():
            for m in MENTION.finditer(line):
                name = " ".join(m[1].split())
                name = re.sub(r"([^\W\d_]{2,})\.$", r"\1", name)
                entry = found.setdefault(name.casefold(), {"name": name, "seen": []})
                hit = {"doc": doc, "line": line.strip()[:200]}
                if hit not in entry["seen"]: entry["seen"].append(hit)
    return list(found.values())

def confusable(a, b):
    """Same shape, one part apart, and that part is a clashing initial or looks alike (Amit / Sumit)."""
    x, y = ([t[1] for t in rules.tokens(n)] for n in (a, b))
    if len(x) != len(y) or len(x) < 2: return False
    apart = [(p, q) for p, q in zip(x, y) if p != q]
    if len(apart) != 1: return False
    p, q = apart[0]
    return len(p) == 1 or len(q) == 1 or difflib.SequenceMatcher(None, p, q).ratio() >= 0.5

def shares_word(a, b):
    """At least one full word in common (not just an initial)."""
    return any(len(t[1]) > 1 and len(u[1]) > 1 and rules.same(t, u) for t in rules.tokens(a) for u in rules.tokens(b))

def audit(documents):
    """documents: [(label, text)]."""
    names = extract(documents)
    out = {"names": names[:MAX_NAMES], "truncated": len(names) > MAX_NAMES, "false_splits": [], "needs_proof": [], "merge_risks": []}
    for i, a in enumerate(out["names"]):
        for b in out["names"][i + 1:]:
            try: r = rules.compare(a["name"], b["name"])
            except ValueError: continue
            group = {"match": "false_splits", "borderline": "needs_proof"}.get(r["result"])
            if r["code"] == "SURNAME_MISMATCH" and not shares_word(a["name"], b["name"]): group = None  # only an initial links them
            if not group and confusable(a["name"], b["name"]): group = "merge_risks"
            if group: out[group].append({"a": a["name"], "b": b["name"], "reason": r["reasons"][0] if r["reasons"] else ""})
    return out
