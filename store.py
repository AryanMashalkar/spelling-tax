"""Check counter and flagged pairs. The counter starts at 0 and is never seeded."""
import json, os, pathlib, re, threading, time, unicodedata, urllib.request

KEY, MAX_FLAGS = "spelling_tax_checks", 1_000_000  # bytes
lock = threading.Lock()

def data_dir():
    d = pathlib.Path(os.environ.get("DATA_DIR") or pathlib.Path(__file__).with_name("var"))
    d.mkdir(parents=True, exist_ok=True)
    return d

def upstash(command):
    """-> Upstash result, or None when unset or unreachable."""
    url, token = os.environ.get("UPSTASH_REDIS_REST_URL"), os.environ.get("UPSTASH_REDIS_REST_TOKEN")
    if not url or not token: return None
    try:
        req = urllib.request.Request(f"{url.rstrip('/')}/{command}/{KEY}", headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=3) as r: return int(json.load(r)["result"] or 0)
    except Exception:
        return None

def local():
    try: return int((data_dir() / "count.json").read_text())
    except (OSError, ValueError): return 0

def bump():
    if upstash("incr") is not None: return
    with lock:
        try:
            tmp = data_dir() / "count.tmp"
            tmp.write_text(str(local() + 1))
            tmp.replace(data_dir() / "count.json")
        except OSError:  # a read-only disk must not break a check
            pass

def count():
    n = upstash("get")
    return local() if n is None else n

def looks_like_id(text):
    """6+ digits (any script, separators ignored) or a PAN shape."""
    text = unicodedata.normalize("NFKC", text)
    joined = re.sub(r"(?<=\d)[\s\-./_,]+(?=\d)", "", text)
    return bool(re.search(r"\d{6}", joined) or re.search(r"[A-Za-z]{5}\W?\d{4}\W?[A-Za-z]", text))

def flag(a, b, note):
    path = data_dir() / "flags.jsonl"
    with lock:
        if path.exists() and path.stat().st_size > MAX_FLAGS: return False
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"day": time.strftime("%Y-%m-%d"), "name_a": a, "name_b": b, "note": note}, ensure_ascii=False) + "\n")
    return True
