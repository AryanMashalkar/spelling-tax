import re
import json, os, socket, threading, time, unittest, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import tempfile
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
import app, eval, model, rules

# Made-up cases, not copied from any data file.
CASES = [("Asha Nair", "ASHA  NAIR.", "match"), ("Smt. Asha Nair", "Asha Nair", "match"),
         ("Nair Asha", "Asha Nair", "match"), ("Laxmi Verma", "Lakshmi Varma", "match"),
         ("Shobha Varma", "Sobha Verma", "match"), ("लक्ष्मी शर्मा", "Lakshmi Sharma", "match"),
         ("R. Sharma", "Ramesh Sharma", "borderline"), ("K Sharma", "Ramesh Sharma", "likely_reject"),
         ("Ramesh Sharma", "Rakesh Sharma", "likely_reject"), ("Asha Nair", "Asha Menon", "borderline"),
         ("Ravi Mohan Das", "Ravi Gopal Das", "likely_reject"), ("Kumar Das", "Kumari Das", "likely_reject"),
         ("Ravi Das", "Ravi Mohan Das", "borderline"), ("RAVIKUMAR", "Ravi Kumar", "match")]

class RulesTest(unittest.TestCase):
    def test_cases(self):
        for a, b, want in CASES:
            with self.subTest(a=a, b=b):
                self.assertEqual(rules.compare(a, b)["result"], want)
                self.assertEqual(rules.compare(b, a)["result"], want)

    def test_findings(self):
        want = {"borderline": [("Ram Singh s/o Mohan", "Ram Singh s/o Sohan"), ("Asha Devi w/o Ram", "Asha Devi w/o Shyam"),
                    ("KM Nair", "SH Nair"), ("KM Asha", "Asha"), ("Sri Devi", "Devi"), ("Shree Ram", "Ram"), ("Late Kumar", "Kumar"),
                    ("Kum Kum Sharma", "Sharma"), ("Amit Shah", "Amit Sah"), ("Harsh", "Hars"), ("Usha", "Usa"), ("AmitShah", "Amit Sah")],
                "match": [("Ram Singh s/o Mohan", "Ram Singh s/o Mohan"), ("Ram Singh s/o Mohan", "Ram Singh"),
                    ("ए. कुमार", "A Kumar"), ("आर के शर्मा", "R K Sharma"), ("एस नायर", "S Nair"), ("ஆர் குமார்", "R Kumar"),
                    ("ज्ञान प्रकाश", "Gyan Prakash"), ("Sandeep", "Sundeep")]}
        for result, pairs in want.items():
            for a, b in pairs:
                with self.subTest(a=a, b=b):
                    self.assertEqual(rules.compare(a, b)["result"], result)
                    self.assertEqual(rules.compare(b, a)["result"], result)
        for a, b in (("ராஜா", "Rasa"), ("ஜெயா", "Seya")):
            self.assertNotEqual(rules.compare(a, b)["result"], "match")
        self.assertEqual(rules.compare("José Silva", "Jose Silva")["code"], "EXACT")
        for junk in (("123", "456"), ("Asha", "@@@"), ("🙂", "Asha")):
            self.assertRaises(ValueError, rules.compare, *junk)

    def test_near_spellings_are_borderline(self):
        for a, b in (("Aryan Nair", "Arian Nair"), ("Siddharth Rao", "Sidart Rao"),
                     ("Kaushik Das", "Koushik Das"), ("Asha Chaudhari", "Asha Chaudhary"), ("Ravi Kumar", "Ravy Kumar")):
            for x, y in ((a, b), (b, a)):
                with self.subTest(a=x, b=y):
                    out = rules.compare(x, y)
                    self.assertNotEqual(out["result"], "match")
                    self.assertEqual((out["result"], out["code"]), ("borderline", "NEAR_SPELLING"))
        self.assertEqual(rules.compare("Kumar Das", "Kumari Das")["code"], "GENDER_SUFFIX")

    def test_nasals_before_h_and_gurmukhi_tippi(self):
        for a, b in (("राम सिंह", "Ram Singh"), ("सिंह", "Singh"), ("ਸਿੰਘ", "Singh"), ("ਰਾਮ ਸਿੰਘ", "Ram Singh"),
                     ("सिंह", "Sinh"), ("ਸਿੰਘ", "सिंह"), ("सिंघ", "Singh"), ("सिंहल", "Singhal"), ("ਪੰਕਜ", "Pankaj"), ("मुंबई", "Mumbai")):
            for x, y in ((a, b), (b, a)):
                with self.subTest(a=x, b=y):
                    self.assertEqual(rules.compare(x, y)["code"], "SCRIPT_VARIANT")

    def test_shri_and_initial_order_are_borderline(self):
        for a, b, code in (("Shri Kant Sharma", "Kant Sharma", "AMBIGUOUS_TITLE"), ("श्री कांत शर्मा", "Kant Sharma", "AMBIGUOUS_TITLE"),
                           ("A K Singh", "K A Singh", "INITIAL_ORDER"), ("ए के सिंह", "K A Singh", "INITIAL_ORDER")):
            for x, y in ((a, b), (b, a)):
                with self.subTest(a=x, b=y):
                    out = rules.compare(x, y)
                    self.assertEqual((out["result"], out["code"]), ("borderline", code))
        for a, b in (("A K Singh", "Singh A K"), ("A K Singh", "A.K. Singh"), ("Shri Kant Sharma", "Shri Kant Sharma")):
            self.assertEqual(rules.compare(a, b)["result"], "match")

    def test_codes_are_stable(self):
        self.assertEqual(sorted(rules.TEXT), sorted(rules.RESULT))
        self.assertEqual(" ".join(sorted(rules.TEXT)), "AMBIGUOUS_TITLE EXACT GENDER_SUFFIX GIVEN_NAME_MISMATCH "
            "HONORIFIC INITIALS INITIAL_CONFLICT INITIAL_ORDER MIDDLE_NAME_MISMATCH MISSING_PART NEAR_SPELLING RELATION_MISMATCH "
            "REORDERED SCRIPT_VARIANT SOUND SPELLING_VARIANT SURNAME_MISMATCH")

    def test_two_class_score(self):
        got = eval.score(["match", "match", "likely_reject"], ["match", "borderline", "likely_reject"])
        self.assertEqual([round(v or 0) for v in got], [56, 0, 67, 67, 50, 0, 100, 33])

    def test_no_letters(self):
        self.assertRaises(ValueError, rules.compare, "...", "Asha")

def serve(cls, handler):
    s = cls(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_port}"

OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

def call(url, data=None):
    try:
        with OPEN(urllib.request.Request(url, data), timeout=5) as r: return r.status, json.load(r), r.headers
    except urllib.error.HTTPError as e: return e.code, json.load(e), e.headers

class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.pop("MODEL_URL", None)
        cls.server, cls.url = serve(app.Server, app.Handler)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close()

    def setUp(self): app.hits.clear()

    def post(self, body):
        return call(self.url + "/api/check", body if isinstance(body, bytes) else json.dumps(body).encode())

    def test_check_and_stats(self):
        before = call(self.url + "/api/stats")[1]["checks"]
        status, out, headers = self.post({"name_a": "Asha Nair", "name_b": "asha nair"})
        self.assertEqual((status, out["result"], out["source"]), (200, "match", "rules"))
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(call(self.url + "/api/stats")[1]["checks"], before + 1)
        self.assertTrue(call(self.url + "/api/health")[1]["ok"])

    def test_demo_page(self):
        with urllib.request.urlopen(self.url + "/") as r:
            page, head = r.read().decode(), r.headers
        self.assertIn("text/html", head["Content-Type"])
        self.assertIn("default-src 'none'", head["Content-Security-Policy"])
        for want in ("Not official", "not logged or stored", "textContent"): self.assertIn(want, page)
        for bad in ("innerHTML", "http://", "src="): self.assertNotIn(bad, page)
        self.assertNotIn("https://", re.sub(r"<meta\s[^>]*>", "", page))  # link-preview tags only

    def test_head_and_query_string(self):
        for path in ("/", "/?x=1", "/api/health?x=1"):
            with OPEN(self.url + path, timeout=5) as r: body = r.read()
            with OPEN(urllib.request.Request(self.url + path, method="HEAD"), timeout=5) as r:
                self.assertEqual((r.status, r.headers["Content-Length"], r.read()), (200, str(len(body)), b""))
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=3) as s:
            s.sendall(b"HEAD /nope HTTP/1.0\r\n\r\n")
            raw = b"".join(iter(lambda: s.recv(1000), b""))
        self.assertTrue(raw.split()[1] == b"404" and raw.endswith(b"\r\n\r\n"))

    def test_bad_input(self):
        for body in (b"nope", [], {"name_a": "x"}, {"name_a": 1, "name_b": "x"}, {"name_a": "a" * 101, "name_b": "x"}):
            self.assertEqual(self.post(body)[0], 400)
        self.assertEqual(self.post(b"x" * 5000)[0], 413)

    def test_unsupported_method_is_json(self):
        try: OPEN(urllib.request.Request(self.url + "/api/check", method="PUT"), timeout=5)
        except urllib.error.HTTPError as e:
            self.assertEqual((e.code, json.load(e), e.headers["Access-Control-Allow-Origin"]), (501, {"error": "unsupported request", "code": "UNSUPPORTED"}, "*"))
        else: self.fail("PUT accepted")

    def test_slow_body_is_cut(self):
        self.addCleanup(setattr, app.Handler, "deadline", app.Handler.deadline)
        app.Handler.deadline = 0.3
        with socket.create_connection(("127.0.0.1", self.server.server_port), timeout=3) as s:
            s.sendall(b"POST /api/check HTTP/1.1\r\nContent-Length: 50\r\n\r\n{")
            while s.recv(1000): pass

    def test_thread_cap(self):
        server, url = serve(app.Server, app.Handler)  # own server: earlier threads can't free its slot
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        server.slots = threading.BoundedSemaphore(1)
        server.slots.acquire()
        self.assertRaises(OSError, call, url + "/api/health")

    def test_rate_limit(self):
        app.hits["127.0.0.1"] = [app.time.monotonic()] * app.RATE
        self.assertEqual(self.post({"name_a": "a", "name_b": "b"})[0], 429)

class ModelTest(unittest.TestCase):
    def fake(self, content):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200); self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {"content": content}}]}).encode())
        server, os.environ["MODEL_URL"] = serve(HTTPServer, H)
        self.addCleanup(os.environ.pop, "MODEL_URL", None)
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        os.environ["no_proxy"] = "127.0.0.1"

    def test_model_decides(self):
        self.fake('{"decision": "NEEDS_PROOF", "reason": "INITIALS"}')
        out = app.check("Asha Nair", "Asha Nair")
        self.assertEqual((out["result"], out["source"]), ("borderline", "model"))

    def test_disagreement_is_borderline(self):
        self.fake('{"decision": "SAME", "reason": "EXACT"}')
        self.assertEqual(app.check("Ramesh Das", "Rakesh Das")["result"], "borderline")

    def test_no_upgrade_from_borderline(self):
        self.fake('{"decision": "SAME", "reason": "EXACT"}')
        self.assertEqual(app.check("Asha Nair", "Asha Menon")["result"], "borderline")

    def test_near_spelling_stays_borderline(self):
        self.fake('{"decision": "SAME", "reason": "SPELLING_VARIANT"}')
        out = app.check("Aryan Nair", "Arian Nair")
        self.assertEqual((out["result"], out["code"], out["source"]), ("borderline", "NEAR_SPELLING", "model+rules"))

    def test_bad_reason_falls_back(self):
        for reply in ('{"decision": "SAME"}', '{"decision": "SAME", "reason": "Asha"}',
                      '{"decision": "SAME", "reason": "GIVEN_NAME_MISMATCH"}'):
            self.fake(reply)
            self.assertIsNone(model.ask("a", "b"))

    def test_total_timeout(self):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                self.send_response(200); self.end_headers()
                try:
                    for _ in range(30): self.wfile.write(b" "); self.wfile.flush(); time.sleep(0.1)
                except OSError: pass
        server, os.environ["MODEL_URL"] = serve(HTTPServer, H)
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        self.addCleanup(os.environ.pop, "MODEL_URL", None); self.addCleanup(os.environ.pop, "MODEL_TIMEOUT", None)
        os.environ["no_proxy"], os.environ["MODEL_TIMEOUT"] = "127.0.0.1", "0.5"
        start = time.monotonic()
        self.assertIsNone(model.ask("a", "b"))
        self.assertLess(time.monotonic() - start, 1.5)

    def test_fallback(self):
        self.fake("garbage")
        self.assertIsNone(model.ask("a", "b"))
        self.assertEqual(app.check("Asha", "Asha")["source"], "rules")

if __name__ == "__main__":
    unittest.main()
