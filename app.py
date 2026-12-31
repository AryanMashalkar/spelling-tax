"""The Spelling Tax API. Names are never logged or stored."""
import json, os, pathlib, socket, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import matter, model, rules, store, tokens

MAX_BODY, MAX_NAME = 4096, 100
MAX_BATCH, MAX_BATCH_BODY = 100, 65536
RATE, WINDOW = int(os.environ.get("RATE_LIMIT", "30")), 60
DISCLAIMER = "An estimate only, not an official PAN, Aadhaar or EPFO decision."
lock, hits = threading.Lock(), {}
batch_pairs = 0  # counted apart from single checks; resets on restart
ENGINE = os.environ.get("MODEL_LABEL", "Qwen3.5-4B v6") + " + Rules"
BENCH = pathlib.Path(__file__).with_name("bench") / "results.json"
PAGE = pathlib.Path(__file__).with_name("demo.html").read_bytes()
CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; font-src data:; img-src data:"

def allow(ip, now):
    with lock:
        if len(hits) > 10000:
            for k in [k for k, v in hits.items() if now - v[-1] >= WINDOW]: del hits[k]
        q = [t for t in hits.get(ip, []) if now - t < WINDOW]
        if len(q) >= RATE:
            hits[ip] = q
            return False
        hits[ip] = q + [now]
        return True

def merge(out, said):
    """Fold the model's (result, code) into the rules answer. The model never upgrades to match."""
    if said:
        result, code = said
        if result == "match" and out["result"] != "match":  # unsure
            out.update(result="borderline", source="model+rules",
                       reasons=["The model and the rules disagree, so this needs a human check.", *out["reasons"]])
        else:
            out.update(result=result, source="model", code=code, reasons=[rules.TEXT[code]])
    return out

def check(a, b):
    out = rules.compare(a, b)
    out["source"] = "rules"
    # Optional: a rules match needs no model call. Off by default, because the model could still reject it.
    fast = os.environ.get("FAST_PATH") == "1" and out["result"] == "match" and bool(model.endpoint())
    if not fast: merge(out, model.ask(a, b))
    out["engine"] = "Rules fast-path (v6 on hold)" if fast else "Rules-only" if out["source"] == "rules" else ENGINE
    out["disclaimer"] = DISCLAIMER
    return out

class Handler(BaseHTTPRequestHandler):
    timeout = 10
    server_version, sys_version = "SpellingTax", ""

    deadline = 35  # whole request, so a trickling client cannot hold a thread

    def handle(self):
        def cut():
            try: self.connection.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        timer = threading.Timer(self.deadline, cut)
        timer.daemon = True
        timer.start()
        try: super().handle()
        finally: timer.cancel()

    def send_error(self, code, message=None, explain=None):  # default page is HTML and echoes input
        if self.request_version == "HTTP/0.9": self.request_version = "HTTP/1.0"
        self.close_connection = True
        self.fail(code, "UNSUPPORTED", "unsupported request")

    def log_message(self, *args): pass

    def fail(self, status, code, text): self.reply(status, {"error": text, "code": code})

    def reply(self, status, data=None, page=None, raw=None):
        body = page or raw or (b"" if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8", "replace"))
        kind = "text/html" if page else "application/json"
        self.send_response(status)
        for k, v in (("Access-Control-Allow-Origin", os.environ.get("CORS_ORIGIN", "*")),
                     ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
                     ("Access-Control-Allow-Headers", "Content-Type"), ("Cache-Control", "no-store"),
                     ("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body)))):
            self.send_header(k, v)
        if page: self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(body)

    def client(self):
        """Behind a host proxy every request has the proxy's address; TRUST_PROXY=1 reads the hop it appended."""
        seen = self.headers.get("X-Forwarded-For", "") if os.environ.get("TRUST_PROXY") == "1" else ""
        return seen.split(",")[-1].strip() or self.client_address[0]

    def flag(self, a, b, note):
        if not isinstance(note, str) or len(note) > 200: raise ValueError
        if store.looks_like_id(f"{a} | {b} | {note}"):
            return {"error": "Remove ID numbers. Never enter real Aadhaar, PAN, UAN or account numbers.", "code": "ID_NUMBER"}
        if not store.flag(a, b, note.strip()):
            return {"error": "The flag box is full.", "code": "FULL"}
        return {"saved": True}

    def batch(self, pairs):
        """Rules only, nothing stored. Any ID-like pair rejects the whole batch; names are never echoed back in errors."""
        global batch_pairs
        if not isinstance(pairs, list) or not 0 < len(pairs) <= MAX_BATCH:
            return self.fail(400, "BAD_BATCH", f"send 1 to {MAX_BATCH} pairs")
        names = [[p["name_a"], p["name_b"]] for p in pairs]
        if not all(isinstance(n, str) and 0 < len(n.strip()) <= MAX_NAME for pair in names for n in pair): raise ValueError
        bad = [i + 1 for i, (a, b) in enumerate(names) if store.looks_like_id(f"{a} | {b}")]
        if bad: return self.fail(400, "ID_NUMBER", "Remove ID numbers. Rows: " + ", ".join(map(str, bad[:10])))
        results = [rules.compare(a.strip(), b.strip()) for a, b in names]
        with lock: batch_pairs += len(results)
        self.reply(200, {"engine": "Rules-only batch", "disclaimer": DISCLAIMER,
                         "results": [{"result": r["result"], "code": r["code"], "reason": r["reasons"][0] if r["reasons"] else ""} for r in results]})

    def matter(self, documents):
        """Rules only, no model call, nothing stored or counted."""
        if not isinstance(documents, list) or not 0 < len(documents) <= matter.MAX_DOCS:
            return self.fail(400, "BAD_MATTER", f"send 1 to {matter.MAX_DOCS} documents")
        texts = [d["text"] for d in documents]
        if not all(isinstance(t, str) and t.strip() for t in texts): raise ValueError
        if sum(map(len, texts)) > matter.MAX_CHARS: return self.fail(413, "TOO_LARGE", f"keep the documents under {matter.MAX_CHARS} characters together")
        bad = [i + 1 for i, t in enumerate(texts) if store.looks_like_id(t)]
        if bad: return self.fail(400, "ID_NUMBER", "Remove ID numbers. Documents: " + ", ".join(map(str, bad)))
        result = matter.audit([(f"Document {i + 1}", t) for i, t in enumerate(texts)])
        self.reply(200, {"engine": "Rules-only matter audit", "disclaimer": DISCLAIMER, **result})

    def do_OPTIONS(self): self.reply(204)

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path == "/": return self.reply(200, page=PAGE)
        if path == "/api/health":
            return self.reply(200, {"ok": True, "model_configured": bool(model.endpoint())})
        if path == "/api/stats":
            return self.reply(200, {"checks": store.count(), "batch_pairs_since_restart": batch_pairs})
        if path in ("/bench/results.json", "/bench/trace.json", "/bench/disagreements.json"):
            served = BENCH.with_name(path.rsplit("/", 1)[1])
            if served.is_file(): return self.reply(200, raw=served.read_bytes())
        self.fail(404, "NOT_FOUND", "not found")

    do_HEAD = do_GET

    def do_POST(self):
        path = self.path.partition("?")[0]
        if path not in ("/api/check", "/api/tokens", "/api/flag", "/api/batch", "/api/matter"): return self.fail(404, "NOT_FOUND", "not found")
        if not allow(self.client(), time.monotonic()):
            return self.fail(429, "RATE_LIMITED", "too many requests, try again in a minute")
        try:
            size = int(self.headers.get("Content-Length", ""))
            if size < 0: raise ValueError
        except ValueError:
            return self.fail(411, "LENGTH_REQUIRED", "Content-Length required")
        if size > (MAX_BATCH_BODY if path in ("/api/batch", "/api/matter") else MAX_BODY): return self.fail(413, "TOO_LARGE", "request too large")
        try:
            data = json.loads(self.rfile.read(size))
            if path == "/api/batch": return self.batch(data["pairs"])
            if path == "/api/matter": return self.matter(data["documents"])
            names = [data["name_a"], data["name_b"]]
            if not all(isinstance(n, str) and 0 < len(n.strip()) <= MAX_NAME for n in names): raise ValueError
            names = [n.strip() for n in names]
            if path == "/api/check": out = check(*names)
            elif path == "/api/tokens": out = tokens.compare(*names)
            else: out = self.flag(*names, data.get("note", ""))
        except (ValueError, KeyError, TypeError, RecursionError):
            return self.fail(400, "BAD_INPUT", f"send JSON with name_a and name_b, each 1-{MAX_NAME} characters with letters")
        if path == "/api/check": store.bump()
        self.reply(400 if "code" in out and "error" in out else 200, out)

class Server(ThreadingHTTPServer):
    slots = threading.BoundedSemaphore(64)  # caps request threads

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False): return self.shutdown_request(request)
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try: super().process_request_thread(request, client_address)
        finally: self.slots.release()

    def handle_error(self, request, client_address): pass  # tracebacks could contain names

if __name__ == "__main__":
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))
    print(f"listening on http://{host}:{port}")
    Server((host, port), Handler).serve_forever()
