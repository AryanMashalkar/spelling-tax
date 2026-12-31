"""Deterministic name comparison. Heuristics and a hand-kept variant list; rules tuned on training splits only."""
import re, unicodedata

VARIANTS = """abdool abdul|lakshmi laxmi|dial dayal|agarwal aggarwal agrawal|aiyar iyer ayyar|feroz firoz|anita anitha|ashok asok|banerjee banerji|basu bose bos|bhat bhatt
|chaudhary choudhary chowdhury|chopra chopraa|debashish debasish|deepak dipak|dhivya divya|dube dubey|dutt dutta datta datt|emran imran
|ganesh ganesha|gaurav gourav|goel goyal|gouda gowda|harpreet harprit|kapoor kapur|karthik kartik|kaur kour|kavita kavitha
|kiran kiren|krishna krishnaa|kureshi qureshi|meenakshi minakshi|mishra misra|mohamed mohammad mohammed mohd md|mukherjee mukherji
|murali muraly|naik nayak|neelesh nilesh|paatil patil|pande pandey|pawar powar|pillai pillay|pooja puja|preeti priti|priya priyaa
|rathore rathour|saksena saxena|sandeep sandip sundeep|setty shetty|shaikh sheikh|shalinee shalini|shobha sobha|shrinivas sreenivas srinivas
|shrivastava srivastava|shweta swetha|subramaniam subramanyam|swathi swati|thakoor thakur|varma verma|venkatesh venkatesha
|vijai vijay|yousuf yusuf"""
TITLES = set("mr mrs ms miss mx shri shree smt sri sh kum km dr prof late श्री श्रीमती सुश्री श्रीमान डा डाॅ डॉ स्व कुमारी".split())
RELATION = re.compile(r"\s([sdwc])\s*/\s*o\b(.*)$", re.I)
# Titles that can also be a name or initials.
AMBIGUOUS = {**dict.fromkeys("sh shri shree sri श्री".split(), "shri"), "km": "kumari", "kum": "kumari", "late": "late"}

# Devanagari transliteration. Other Indic blocks share its ISCII layout, so they are shifted onto it.
CONS = dict(zip("कखगघङचछजझञटठडढणतथदधनऩपफबभमयरऱलळऴवशषसह",
    "k kh g gh n ch chh j jh n t th d dh n t th d dh n n p ph b bh m y r r l l l v sh sh s h".split()))
CONS.update({"\u095b": "z", "\u095e": "f"})
VOWELS = dict(zip("अआइईउऊऋएऐओऔऑऍऎऒ", "a a i i u u ri e ai o au o e e o".split()))
SIGNS = dict(zip("ािीुूृेैोौॉॅॆॊ", "a i i u u ri e ai o au o e e o".split()))
VIRAMA, NUKTA = "\u094d", "\u093c"
# English letter names written in Devanagari or (shifted) Tamil: initials.
LETTERS = {w: l for l, ws in zip("abcdefghijklmnoprstuvy", "ए,बी,सी,डी,ई,एफ एफ़,जी जि,एच,आई,जे,के,एल,एम,एन ऎन,ओ,पी पि,आर,एस,टी,यू,वी वि,वाई".split(",")) for w in ws.split()}

def to_deva(s):
    s = s.replace("\u0a70", "\u0a02")  # Gurmukhi tippi is a nasal, like bindi; it has no ISCII twin
    return "".join(chr(0x900 + (ord(c) - 0x900) % 0x80) if 0x980 <= ord(c) < 0xD80 else c for c in s)

def romanize(t):
    out, pending, conjunct = [], False, False
    for i, c in enumerate(t):
        if c in CONS:
            if pending: out.append("a")
            conjunct = i > 0 and t[i - 1] == VIRAMA
            out.append(CONS[c]); pending = True
        elif c in SIGNS: out.append(SIGNS[c]); pending = False
        elif c == VIRAMA: pending = False
        elif c in VOWELS or c in "ंँः":
            if pending: out.append("a"); pending = False
            nasal = "ng" if t[i + 1:i + 2] == "ह" else "n"  # सिंह is written 'Singh'
            out.append(VOWELS.get(c, "h" if c == "ः" else nasal))
    if pending and conjunct: out.append("a")  # कृष्ण -> krishna; राम -> ram
    return "".join(out)

def tokens(name, stripped=None):
    """-> list of (shown, latin, script) without honorifics; script is '' for Latin."""
    s = unicodedata.normalize("NFC", name)
    s = RELATION.sub("", s)
    out = []
    words = [w for w in re.split(r"[\s.,]+", s.lower()) if w]
    if len(words) > 2 and words[0] == "kumari": s = s.lstrip(" .,")[6:]  # title, as in "Kumari Sneha Pandey"
    for raw in re.split(r"[\s.,\-_/()'’\"]+", s):
        if not raw: continue
        d = to_deva(raw).replace("\u091c" + NUKTA, "\u095b").replace("\u092b" + NUKTA, "\u095e").replace(NUKTA, "")
        if d.lower() in TITLES and not out:
            if stripped is not None and d.lower() in AMBIGUOUS: stripped.append(AMBIGUOUS[d.lower()])
            continue
        if any("\u0900" <= c <= "\u097f" for c in d):
            block = next((ord(c) >> 7 for c in raw if "\u0900" <= c < "\u0d80"), 0)
            script = "ta" if block == 0xb80 >> 7 else f"in{block}"
            bare = d.rstrip(VIRAMA)
            letter = LETTERS.get(bare) or LETTERS.get(bare.replace("ऎ", "ए"))
            lat = letter or romanize(d.replace("ज्ञ", "ग्य"))  # ज्ञ is usually written 'gy'
        else:
            script, lat = "", unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode().lower()
            if re.search("[a-z]", lat):  # OCR noise
                if re.match("1[aeou]", lat): lat = "l" + lat[1:]
                lat = lat.translate(str.maketrans("05", "os"))  # a '1' (i or l) is resolved in same()
            lat = re.sub("[^a-z1]", "", lat) or raw.lower()  # keep unknown scripts comparable
        if lat: out.append((raw, lat, script))
    return out

def key(w):
    for a, b in (("w", "v"), ("aa", "a"), ("ee", "i"), ("oo", "u"), ("th", "t"), ("sh", "s"), ("x", "ks")):
        w = w.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", w)

GROUP, GROUP_LIST = {}, VARIANTS.replace("\n", "").split("|")
for i, group in enumerate(GROUP_LIST):
    for w in group.split():
        GROUP[key(w)] = i

def loose(w, tamil):
    """Cross-script skeleton: ignores inner 'a', v/b, nasal spelling (and Tamil's missing consonants)."""
    w = key(w.replace("chh", "C").replace("ch", "C")).replace("qu", "k").replace("c", "k")
    for a, b in (("ph", "f"), ("f", "p"), ("z", "j"), ("q", "k"), ("y", "i"), ("aia", "ai"), ("ii", "i"), ("ai", "e"), ("b", "v")):
        w = w.replace(a, b)
    w = re.sub(r"au|ov(?=[^aeiou])|(av|ao)(?=a?$)", "o", re.sub(r"on$", "n", re.sub(r"er(?=$|[^aeiou])", "r", w)))
    w = re.sub(r"m(?=[^aeiou])" if tamil else r"m(?=[pv])", "n", w)
    if tamil: w = key(w.translate(str.maketrans("gdvc", "ktps")).replace("h", ""))
    return re.sub(r"(.)\1+", r"\1", w[:1] + re.sub("a(?!$)", "", w[1:]))

def near(w):
    """Looser Latin skeleton (y/i, au/ou, dh/d...). Only ever softens to borderline, never makes a match."""
    w = key(w)
    for a, b in (("ph", "f"), ("bh", "b"), ("dh", "d"), ("kh", "k"), ("gh", "g"), ("jh", "j"), ("ck", "k"), ("q", "k"),
                 ("z", "j"), ("y", "i"), ("ou", "au"), ("ei", "ai")):
        w = w.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"(?<=[aeiou])h$", "", w))

def forms(t):
    """Spellings to try across scripts."""
    w = t[1]
    if t[2]:  # a conjunct's inherent 'a' may or may not be written; 'ava' is often written 'av'
        return {w, w.replace("ngh", "nh")} | ({w[:-1]} if re.search(r"(.)\1a$|[^aeiou]{3}a$", w) else set()) | ({w + "a"} if w.endswith("av") else set())
    k = key(w)
    return {w}.union(*(g.split() for g in GROUP_LIST if k in map(key, g.split())))

def same(a, b):
    """-> 'exact' | 'variant' | 'script' | 'sibilant' (only unlisted sh/s apart) | 'near' | None"""
    if a[1] == b[1] and a[2] == b[2] and (not a[2] or a[0] == b[0]): return "exact"
    x, y = a[1], b[1]
    if "1" in x + y: x, y = (w.replace("l", "i").replace("1", "i") for w in (x, y))
    ka, kb = key(x), key(y)
    cross = a[2] != b[2]
    if ka == kb or (ka in GROUP and GROUP.get(ka) == GROUP.get(kb)):
        if ka not in GROUP and x.count("sh") != y.count("sh"): return "sibilant"
        return "script" if cross else "variant"
    if a[2] or b[2]:
        tamil = "ta" in (a[2], b[2])
        if {loose(w, tamil) for w in forms(a)} & {loose(w, tamil) for w in forms(b)}: return "sibilant" if x.count("sh") != y.count("sh") else "script"
    if len(x) > 2 and len(y) > 2 and not gender_pair(a, b):
        if {near(w) for w in forms(a)} & {near(w) for w in forms(b)}: return "near"
    return None

def gender_pair(a, b):
    a, b = sorted((key(a[1]), key(b[1])), key=len)
    return len(a) > 2 and (b in (a + "i", a + "a") or (a[:-1] == b[:-1] and {a[-1], b[-1]} == {"a", "i"}))

TEXT = {
    "EXACT": "The names are identical apart from case and punctuation.",
    "HONORIFIC": "Only a title or relation note (such as Mr, Smt or S/o) differs.",
    "REORDERED": "The same name parts appear in a different order.",
    "SPELLING_VARIANT": "The difference is a common spelling or spacing variant.",
    "SCRIPT_VARIANT": "The names appear to be the same name written in different scripts.",
    "INITIALS": "One name uses an initial where the other has a full word. An initial cannot prove the full name.",
    "MISSING_PART": "One name has a part that the other does not.",
    "SURNAME_MISMATCH": "The given name matches but the surname differs.",
    "GIVEN_NAME_MISMATCH": "The given name differs.",
    "MIDDLE_NAME_MISMATCH": "The middle name differs.",
    "INITIAL_CONFLICT": "An initial does not match the corresponding full name part.",
    "INITIAL_ORDER": "The same initials appear in a different order, which can mean a different person.",
    "GENDER_SUFFIX": "Two parts differ by an ending that often marks a different person (for example Kumar / Kumari).",
    "SOUND": "The names differ by 's' versus 'sh', which can be a spelling habit or a different name.",
    "NEAR_SPELLING": "The spellings are close (for example y / i or dh / d) but not proven to be the same name.",
    "RELATION_MISMATCH": "The relation notes (such as S/o or W/o) name different relatives or relations.",
    "AMBIGUOUS_TITLE": "A leading word treated as a title could also be part of the name or initials.",
}
RESULT = {r: "match" for r in "EXACT HONORIFIC REORDERED SPELLING_VARIANT SCRIPT_VARIANT".split()}
RESULT.update({r: "borderline" for r in "INITIALS MISSING_PART SURNAME_MISMATCH INITIAL_ORDER SOUND NEAR_SPELLING RELATION_MISMATCH AMBIGUOUS_TITLE".split()})
RESULT.update({r: "likely_reject" for r in "GIVEN_NAME_MISMATCH MIDDLE_NAME_MISMATCH INITIAL_CONFLICT GENDER_SUFFIX".split()})

def first(t, other):
    c = t[1][0]
    return c.translate(str.maketrans("zfwbqc", "jpvvkk")) if t[2] != other[2] else c

def answer(reason, diffs=()):
    return {"result": RESULT[reason], "code": reason, "reasons": [TEXT[reason]],
            "differences": [{"a": a, "b": b, "note": n} for a, b, n in diffs]}

def initial(t):  # a single Latin or Indic letter, or a spelled-out Indic letter name
    return len(t[0]) == 1 or bool(t[2]) and len(t[1]) == 1

def relation(name):
    m = RELATION.search(unicodedata.normalize("NFC", name))
    return (m[1].lower(), m[2].strip(" .:,-").casefold()) if m else None

def same_relative(x, y):
    if x[0] != y[0]: return False
    try: return x[1] == y[1] or compare(x[1], y[1])["result"] == "match"
    except ValueError: return False

def compare(name_a, name_b):
    sa, sb = [], []
    A, B = tokens(name_a, sa), tokens(name_b, sb)
    if not all(any(c.isalpha() for t in T for c in t[0]) for T in (A, B)):
        raise ValueError("each name needs at least one letter")
    out = match_parts(name_a, name_b, A, B)
    if out["result"] != "match": return out
    x, y = relation(name_a), relation(name_b)
    if x and y and not same_relative(x, y): return answer("RELATION_MISMATCH", [(x[1], y[1], "relation")])
    sa, sb = set(sa), set(sb)
    if sa != sb and ("shri" in sa ^ sb or sa and sb or min(len(A), len(B)) == 1): return answer("AMBIGUOUS_TITLE")
    return out

def match_parts(name_a, name_b, A, B):
    left, right, pairs = dict(enumerate(A)), dict(enumerate(B)), []
    for i, a in list(left.items()):  # exact first, then variants
        for want in (("exact",), ("variant", "script", "sibilant"), ("near",)):
            j = next((j for j, b in right.items() if same(a, b) in want), None)
            if j is not None:
                pairs.append((i, j, same(a, right[j]))); del left[i], right[j]; break
    full = len(pairs)
    diffs = [(A[i][0], B[j][0], "script" if k == "script" else "near spelling" if k == "near" else "spelling") for i, j, k in pairs if k != "exact"]
    if left or right:  # spacing: joined forms agree
        ja, jb = "".join(t[1] for t in A), "".join(t[1] for t in B)
        if len(A) != len(B) and key(ja) == key(jb):
            return answer("SPELLING_VARIANT" if ja.count("sh") == jb.count("sh") else "SOUND", [(name_a, name_b, "spacing")])
        if len(A) != len(B) and near(ja) == near(jb): return answer("NEAR_SPELLING", [(name_a, name_b, "spacing")])
    used = False
    for mine, other, flip in ((left, right, False), (right, left, True)):
        for i, t in list(mine.items()):
            if not initial(t): continue
            j = next((j for j, u in other.items() if first(u, t) == first(t, u)), None)
            if j is None: continue
            u = other.pop(j); del mine[i]; used = True
            diffs.append((u[0], t[0], "initial") if flip else (t[0], u[0], "initial"))
    diffs += [(t[0], "", "only in first name") for t in left.values()] + [("", t[0], "only in second name") for t in right.values()]
    if left and right:
        if any(gender_pair(a, b) for a in left.values() for b in right.values()):
            return answer("GENDER_SUFFIX", diffs)
        if any(map(initial, [*left.values(), *right.values()])):
            return answer("INITIAL_CONFLICT", diffs)
        if len(left) == len(right) == 1 and (full or used):
            (i,), (j,) = left, right
            ends = (i == len(A) - 1 or i == 0 and j == len(B) - 1) and (j == len(B) - 1 or j == 0 and i == len(A) - 1)
            if ends and i + j: return answer("SURNAME_MISMATCH", diffs)
            if i and j: return answer("MIDDLE_NAME_MISMATCH", diffs)
        return answer("GIVEN_NAME_MISMATCH", diffs)
    if left or right:
        if not full: return answer("GIVEN_NAME_MISMATCH", diffs)
        return answer("MISSING_PART", diffs)
    if used: return answer("INITIALS", diffs)
    order = [j for i, j, _ in sorted(pairs) if initial(A[i])]
    if order != sorted(order): return answer("INITIAL_ORDER", diffs)
    kinds = {k for _, _, k in pairs}
    if "sibilant" in kinds: return answer("SOUND", diffs)
    if "near" in kinds: return answer("NEAR_SPELLING", diffs)
    if any(i != j for i, j, _ in pairs): return answer("REORDERED", diffs)
    if "script" in kinds: return answer("SCRIPT_VARIANT", diffs)
    if "variant" in kinds: return answer("SPELLING_VARIANT", diffs)
    bare = lambda s: re.sub(r"[\W_]+", "", re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", s))).casefold()
    return answer("EXACT" if bare(name_a) == bare(name_b) else "HONORIFIC")
