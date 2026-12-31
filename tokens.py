"""Exact token counts from real tokenizers. No estimates: a tokenizer that cannot load is reported unavailable."""
import functools, os, re

QWEN = os.environ.get("QWEN_TOKENIZER", "Qwen/Qwen3.5-4B")

@functools.lru_cache(maxsize=1)
def counters():
    out = {}
    try:
        import tiktoken
        for name in ("o200k_base", "cl100k_base"):
            enc = tiktoken.get_encoding(name)
            out[name] = lambda s, e=enc: len(e.encode(s, disallowed_special=()))
    except Exception:
        pass
    try:
        from tokenizers import Tokenizer
        tok = Tokenizer.from_pretrained(QWEN)
        out["qwen3.5"] = lambda s: len(tok.encode(s, add_special_tokens=False).ids)
    except Exception:
        pass
    return out

def compare(a, b):
    """ratio = Devanagari tokens / Latin tokens when exactly one name is Devanagari, else None."""
    dev = [bool(re.search("[\u0900-\u0d7f]", x)) for x in (a, b)]
    rows = []
    for name, count in counters().items():
        na, nb = count(a), count(b)
        hi, lo = (na, nb) if dev[0] else (nb, na)
        rows.append({"tokenizer": name, "a": na, "b": nb, "ratio": round(hi / lo, 2) if dev[0] != dev[1] and lo else None})
    return {"available": bool(rows), "counts": rows}
