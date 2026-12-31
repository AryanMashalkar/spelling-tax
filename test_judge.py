import json, os, pathlib, tempfile, unittest
from unittest import mock

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
import app, store
from test_app import serve, call

class JudgeModeTest(unittest.TestCase):
    def setUp(self):
        app.hits.clear()
        server, self.base = serve(app.Server, app.Handler)
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)

    def post(self, pairs):
        return call(self.base + "/api/batch", json.dumps({"pairs": pairs}).encode())[:2]

    def test_bench_files_are_served(self):
        for name, key in (("trace", "after"), ("results", "rows")):
            status, body = call(self.base + f"/bench/{name}.json")[:2]
            self.assertEqual(status, 200); self.assertIn(key, body)
        status, body = call(self.base + "/bench/disagreements.json")[:2]
        self.assertEqual(status, 200); self.assertIn("verdicts", body[0])

    def test_other_bench_files_are_not_served(self):
        self.assertEqual(call(self.base + "/bench/run_benchmark.py")[0], 404)

    def test_batch_triages_in_order(self):
        status, body = self.post([{"name_a": "Asha Nair", "name_b": "NAIR ASHA"}, {"name_a": "Amit Kumar", "name_b": "Sumit Kumar"}])
        self.assertEqual(status, 200)
        self.assertEqual([r["result"] for r in body["results"]], ["match", "likely_reject"])
        self.assertEqual(body["engine"], "Rules-only batch")

    def test_batch_cap(self):
        pair = {"name_a": "Asha", "name_b": "Asha"}
        self.assertEqual(self.post([pair] * 100)[0], 200)
        self.assertEqual(self.post([pair] * 101)[0], 400)
        self.assertEqual(self.post([])[0], 400)

    def test_batch_blocks_id_numbers_without_echoing_names(self):
        for secret in ("Ram 123456", "Ram ABCDE1234F"):
            status, body = self.post([{"name_a": "Asha", "name_b": "Asha"}, {"name_a": secret, "name_b": "Ram"}])
            self.assertEqual((status, body["code"]), (400, "ID_NUMBER"))
            self.assertNotIn("Ram", body["error"]); self.assertIn("2", body["error"])

    def test_batch_stores_no_names_and_counts_apart(self):
        before = call(self.base + "/api/stats")[1]
        self.post([{"name_a": "Zzyzx Unique", "name_b": "Zzyzx Unique"}] * 3)
        after = call(self.base + "/api/stats")[1]
        self.assertEqual(after["checks"], before["checks"])
        self.assertEqual(after["batch_pairs_since_restart"], before["batch_pairs_since_restart"] + 3)
        for path in pathlib.Path(store.data_dir()).rglob("*"):
            if path.is_file(): self.assertNotIn(b"Zzyzx", path.read_bytes())

    def test_batch_rejects_bad_rows(self):
        self.assertEqual(self.post([{"name_a": "Asha"}])[0], 400)
        self.assertEqual(self.post([{"name_a": "A" * 101, "name_b": "A"}])[0], 400)

    def test_fast_path_skips_model_only_for_rules_match(self):
        env = {"FAST_PATH": "1", "MODEL_URL": "http://127.0.0.1:9"}
        with mock.patch.dict(os.environ, env), mock.patch("model.ask", return_value=None) as ask:
            self.assertEqual(app.check("Asha Nair", "NAIR ASHA")["engine"], "Rules fast-path (v6 on hold)")
            ask.assert_not_called()
            app.check("Amit Kumar", "Sumit Kumar")
            ask.assert_called_once()

    def test_fast_path_is_off_by_default(self):
        with mock.patch.dict(os.environ, {"MODEL_URL": "http://127.0.0.1:9"}), mock.patch("model.ask", return_value=None) as ask:
            os.environ.pop("FAST_PATH", None)
            self.assertEqual(app.check("Asha Nair", "NAIR ASHA")["engine"], "Rules-only")
            ask.assert_called_once()


class MatterAuditTest(unittest.TestCase):
    def setUp(self):
        app.hits.clear()
        server, self.base = serve(app.Server, app.Handler)
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)

    def post(self, *texts):
        return call(self.base + "/api/matter", json.dumps({"documents": [{"text": t} for t in texts]}).encode())[:2]

    def pairs(self, body, group):
        return {frozenset((p["a"], p["b"])) for p in body[group]}

    def test_sample_matter_splits_and_merge_risks(self):
        docs = json.loads((pathlib.Path(app.__file__).with_name("bench") / "trace.json").read_text(encoding="utf-8"))["documents"]
        status, body = self.post(*[d["text"] for d in docs])
        self.assertEqual(status, 200)
        self.assertIn(frozenset(("लक्ष्मी देवी", "Laxmi Devi")), self.pairs(body, "false_splits"))
        self.assertEqual(self.pairs(body, "merge_risks"), {frozenset(("Amit Sharma", "Sumit Sharma")), frozenset(("R. Kumar", "S. Kumar"))})
        self.assertNotIn(frozenset(("Amit Sharma", "S. Kumar")), self.pairs(body, "needs_proof"))

    def test_evidence_lines_and_role_labels(self):
        status, body = self.post("Nominee: Smt. Asha Nair.", "Witness: Nair Asha")
        self.assertEqual([n["name"] for n in body["names"]], ["Asha Nair", "Nair Asha"])
        self.assertEqual(body["names"][0]["seen"], [{"doc": "Document 1", "line": "Nominee: Smt. Asha Nair."}])

    def test_blocks_id_numbers_and_limits(self):
        self.assertEqual(self.post("Name: Asha\nPAN ABCDE1234F")[1]["code"], "ID_NUMBER")
        self.assertEqual(self.post(*["Name: Asha"] * 11)[0], 400)
        self.assertEqual(self.post("Name: Asha " + "x " * 11000)[0], 413)
        self.assertEqual(self.post("")[0], 400)
