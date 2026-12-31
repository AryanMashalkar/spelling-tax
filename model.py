"""Optional OpenAI-compatible endpoint (llama.cpp / Ollama) serving the v6 GGUF."""
import json, os, re, threading, time, urllib.request

import rules

POLICY = """You verify names for Indian KYC. Compare the two names and reply with JSON only: {"decision": D, "reason": R}.
SAME: EXACT (identical ignoring case/punctuation), HONORIFIC (only a title differs), REORDERED (same parts, new order), SPELLING_VARIANT (accepted alternate spelling), SCRIPT_VARIANT (same name in another script).
NEEDS_PROOF: INITIALS (a part is only an initial that matches), MISSING_PART (a part is absent), SURNAME_MISMATCH (given name matches, surname differs).
DIFFERENT: GIVEN_NAME_MISMATCH, MIDDLE_NAME_MISMATCH, INITIAL_CONFLICT (an initial does not match the full part)."""
DECISIONS = {"SAME": "match", "NEEDS_PROOF": "borderline", "DIFFERENT": "likely_reject"}

def endpoint():
    """MODEL_URL (llama.cpp / Ollama) or HF_ENDPOINT (+ HF_TOKEN). Empty = rules only."""
    return (os.environ.get("MODEL_URL") or os.environ.get("HF_ENDPOINT") or "").rstrip("/")

def chat(url, content, model, token="", limit=10, max_tokens=64, extra=None):
    """-> raw reply text from an OpenAI-compatible server, or None. Total time is bounded by limit."""
    if not url.endswith("/chat/completions"):
        url += "/chat/completions" if url.endswith("/v1") else "/v1/chat/completions"
    body = {"model": model, "messages": [{"role": "user", "content": content}], "temperature": 0,
            "max_tokens": max_tokens, **(extra or {})}
    head = {"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})}
    got = []
    def fetch():  # a socket timeout is per read, so the total is bounded here
        end = time.monotonic() + limit
        try:
            with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), head), timeout=limit) as r:
                raw = b""
                while time.monotonic() < end and len(raw) < 65536:
                    chunk = r.read1(4096)
                    if not chunk: break
                    raw += chunk
            got.append(json.loads(raw)["choices"][0]["message"]["content"])
        except Exception:  # never log: the error could echo names
            pass
    t = threading.Thread(target=fetch, daemon=True)
    t.start()
    t.join(limit)
    return got[0] if got and isinstance(got[0], str) else None

def prompt(a, b): return f"{POLICY}\n\nName A: {a}\nName B: {b}"

def parse(text):
    """-> (result, reason code) or None if the reply is not a consistent verdict."""
    try:
        out = json.loads(re.search(r"\{.*?\}", text.split("</think>")[-1], re.S).group())
        result = DECISIONS[out["decision"]]
        return (result, out["reason"]) if rules.RESULT[out["reason"]] == result else None
    except Exception:
        return None

def ask(a, b):
    """-> (result, reason code) or None on any failure, so the caller falls back to rules."""
    url = endpoint()
    if not url: return None
    text = chat(url, prompt(a, b), os.environ.get("MODEL_NAME", "kyc-judge"), os.environ.get("HF_TOKEN", ""),
                float(os.environ.get("MODEL_TIMEOUT", "25")), extra={"chat_template_kwargs": {"enable_thinking": False}})
    return parse(text) if text else None
