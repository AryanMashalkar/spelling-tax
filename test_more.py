import csv, json, os, pathlib, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
import app, model, store, tokens
from test_app import serve, call

HERE = pathlib.Path(__file__).parent
sys.path.insert(0, str(HERE / "bench"))
import run_benchmark as bench

def tiles(text, segmenter=True):
    """Runs the page's own cut() in node."""
    page = (HERE / "demo.html").read_text(encoding="utf-8")
    js = page[page.index("const seg = Intl.Segmenter"):page.index("const rem = ")]
    head = "" if segmenter else "delete Intl.Segmenter;\n"
    out = subprocess.run(["node", "-e", head + js + f"console.log(JSON.stringify(cut({json.dumps(text)})))"], capture_output=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)

@unittest.skipUnless(shutil.which("node"), "node not installed")
class TileTest(unittest.TestCase):
    def test_matras_stay_with_consonant(self):
        self.assertEqual(tiles("देवी"), ["दे", "वी"])
    def test_conjunct_is_one_tile(self):
        self.assertEqual(tiles("लक्ष्मी"), ["ल", "क्ष्मी"])
    def test_latin_is_per_letter(self):
        self.assertEqual(tiles(" Laxmi "), list("Laxmi"))
    def test_no_segmenter_uses_word_tiles(self):
        self.assertEqual(tiles("लक्ष्मी देवी", False), ["लक्ष्मी", " ", "देवी"])
        self.assertEqual(tiles("Ram", False), ["R", "a", "m"])

class StoreTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(os.environ, {"DATA_DIR": tempfile.mkdtemp()}); p.start(); self.addCleanup(p.stop)
    def test_counter_starts_at_zero_and_persists(self):
        self.assertEqual(store.count(), 0)
        store.bump(); store.bump()
        self.assertEqual(store.count(), 2)
    def test_upstash_down_falls_back_to_file(self):
        with mock.patch.dict(os.environ, {"UPSTASH_REDIS_REST_URL": "http://127.0.0.1:1", "UPSTASH_REDIS_REST_TOKEN": "x"}):
            store.bump()
            self.assertEqual(store.count(), 1)
    def test_digit_blocking(self):
        for bad in ("123456", "1234 5678 9012", "12-34-56", "१२३४५६", "ABCDE1234F", "uan 100 200 300"):
            self.assertTrue(store.looks_like_id(bad), bad)
        for ok in ("Ravi Kumar", "born 1998", "2 spellings, 3 documents", "लक्ष्मी"):
            self.assertFalse(store.looks_like_id(ok), ok)

class RouteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.server, cls.url = serve(app.Server, app.Handler)
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()
    def setUp(self):
        app.hits.clear()
        p = mock.patch.dict(os.environ, {"DATA_DIR": tempfile.mkdtemp(), "MODEL_URL": "", "HF_ENDPOINT": ""}); p.start(); self.addCleanup(p.stop)
    def post(self, path, **body): return call(self.url + path, json.dumps(body).encode())[:2]

    def test_flag_saved(self):
        self.assertEqual(self.post("/api/flag", name_a="Asha", name_b="Aasha", note="long a"), (200, {"saved": True}))
        self.assertEqual(json.loads((store.data_dir() / "flags.jsonl").read_text(encoding="utf-8"))["name_b"], "Aasha")
    def test_flag_with_id_number_is_rejected_and_not_written(self):
        status, out = self.post("/api/flag", name_a="Asha", name_b="Aasha", note="1234 5678 9012")
        self.assertEqual((status, out["code"]), (400, "ID_NUMBER"))
        self.assertFalse((store.data_dir() / "flags.jsonl").exists())
    def test_only_checks_are_counted(self):
        self.post("/api/tokens", name_a="Asha", name_b="Aasha")
        self.assertEqual(store.count(), 0)
        self.post("/api/check", name_a="Asha", name_b="Aasha")
        self.assertEqual(store.count(), 1)
    def test_rules_badge(self):
        self.assertEqual(self.post("/api/check", name_a="Asha", name_b="Asha")[1]["engine"], "Rules-only")
    def test_dead_model_falls_back_to_rules(self):
        with mock.patch.dict(os.environ, {"HF_ENDPOINT": "http://127.0.0.1:1", "MODEL_TIMEOUT": "1"}):
            out = self.post("/api/check", name_a="Asha", name_b="Asha")[1]
        self.assertEqual((out["result"], out["engine"]), ("match", "Rules-only"))
    def test_model_badge(self):
        with mock.patch.object(model, "ask", return_value=("match", "EXACT")):
            self.assertEqual(app.check("Asha", "Asha")["engine"], "Qwen3.5-4B v6 + Rules")
    def test_proxy_client_address_needs_opt_in(self):
        h = object.__new__(app.Handler)
        h.headers, h.client_address = {"X-Forwarded-For": "1.1.1.1, 2.2.2.2"}, ("9.9.9.9", 1)
        self.assertEqual(h.client(), "9.9.9.9")
        with mock.patch.dict(os.environ, {"TRUST_PROXY": "1"}): self.assertEqual(h.client(), "2.2.2.2")

class TokenTest(unittest.TestCase):
    def test_ratio_only_across_scripts(self):
        with mock.patch.object(tokens, "counters", return_value={"len": len}):
            self.assertEqual(tokens.compare("Ram", "रामरा")["counts"], [{"tokenizer": "len", "a": 3, "b": 5, "ratio": 1.67}])
            self.assertIsNone(tokens.compare("Ram", "Rama")["counts"][0]["ratio"])
    def test_no_tokenizer_means_no_numbers(self):
        with mock.patch.object(tokens, "counters", return_value={}):
            self.assertEqual(tokens.compare("a", "b"), {"available": False, "counts": []})

class BenchTest(unittest.TestCase):
    def test_missing_keys_are_pending_with_no_output(self):
        out = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {}, clear=True):
            bench.main(["--data", str(HERE / "bench" / "template.csv"), "--out", out, "--models", "rules_only,claude,irys"])
        d = json.loads((pathlib.Path(out) / "results.json").read_text(encoding="utf-8"))
        status = {s["model"]: (s["status"], s["accuracy"] is None) for s in d["summary"]}
        self.assertEqual((status["claude"], status["irys"], status["rules_only"][0]), (("PENDING", True), ("PENDING", True), "OK"))
        self.assertTrue(all(r["output"] is None for r in d["rows"] if r["status"] == "PENDING"))

if __name__ == "__main__":
    unittest.main()
