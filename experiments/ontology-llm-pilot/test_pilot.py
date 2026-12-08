import json
import os
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

import pilot


SNAPSHOT = Path(os.environ.get("LZO_PILOT_SNAPSHOT", pilot.DEFAULT_SNAPSHOT))
POND = "CAD-ABCD-TG01"


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = pilot.Snapshot.load(SNAPSHOT)

    def test_pond_has_typed_derived_measurements_and_missing_depth(self):
        result = self.snapshot.call("get_cad_object", {"object_id": POND})
        self.assertEqual(result["object"]["measurements"]["area_m2"], 9639.690994825563)
        self.assertEqual(result["object"]["measurements"]["perimeter_m"], 420.64882748819565)
        self.assertIsNone(result["object"]["depth_m"])
        self.assertEqual(result["object"]["nature"], "cad_candidate_unverified")
        self.assertIn("算法派生", result["object"]["measurements"]["basis"])
        self.assertEqual(result["object"]["source_refs"][0]["row_number"], 70)
        self.assertNotIn("geometry", result["object"])

    def test_camera_relation_retains_candidate_evidence_and_unknown_online_state(self):
        result = self.snapshot.call("get_cad_relations", {"object_id": "摄像头候选 20"})
        self.assertEqual(result["object"]["online_status"], "unknown")
        self.assertIsNone(result["object"]["device_iri"])
        relation = result["relations"][0]
        self.assertEqual(relation["object_id"], "CAD-ABCD-T01")
        self.assertTrue(relation["predicate"].endswith(":spatiallyWithinCandidate"))
        self.assertFalse(relation["business_ownership"])
        self.assertEqual(relation["meaning"], "候选空间落入")
        self.assertEqual(relation["source_refs"][0]["row_number"], 20)

    def test_absent_id_returns_snapshot_scoped_not_found(self):
        result = self.snapshot.call("get_cad_object", {"object_id": "CAD-TEST-NOT-FOUND"})
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["snapshot_id"], "057c6984aaead37371a8c6cedfa949762cbfd4fe8aaffc3b4f0355addfd07530")

    def test_unknown_tool_and_unexpected_parameters_are_rejected(self):
        self.assertEqual(self.snapshot.call("write", {"object_id": POND})["status"], "unknown_tool")
        result = self.snapshot.call("get_cad_object", {"object_id": POND, "path": "private.env"})
        self.assertEqual(result["status"], "invalid_arguments")

    def test_tampered_snapshot_fails_before_queries(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "manifest.json").write_bytes((SNAPSHOT / "manifest.json").read_bytes())
            (path / "objects.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "objects.json.*SHA-256"):
                pilot.Snapshot.load(path)


class DialogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = pilot.Snapshot.load(SNAPSHOT)

    def test_model_tool_call_is_executed_and_evidence_is_returned_to_model(self):
        tool_call = {
            "id": "call_pond", "type": "function",
            "function": {"name": "get_cad_object", "arguments": json.dumps({"object_id": POND})},
        }

        def complete(messages):
            if len(messages) == 2:
                return {"role": "assistant", "content": None, "tool_calls": [tool_call]}
            self.assertEqual(messages[-2]["tool_calls"], [tool_call])
            self.assertEqual(messages[-1]["tool_call_id"], "call_pond")
            self.assertEqual(json.loads(messages[-1]["content"])["object"]["id"], POND)
            return {"role": "assistant", "content": "水深未知。"}

        run = pilot.run_case(self.snapshot, complete, "水深是多少？")
        self.assertEqual(run["answer"], "水深未知。")
        self.assertEqual(len(run["tool_trace"]), 1)
        self.assertEqual(run["tool_trace"][0]["arguments"], {"object_id": POND})

    def test_direct_model_answer_does_not_count_as_a_tool_call(self):
        run = pilot.run_case(self.snapshot, lambda _: {"content": "猜测答案"}, "水深是多少？")
        self.assertEqual(run["tool_trace"], [])

    def test_malformed_tool_call_is_saved_as_a_model_error(self):
        run = pilot.run_case(self.snapshot, lambda _: {"tool_calls": [{"id": "call_incomplete"}]}, "查对象。")
        self.assertEqual(run["status"], "model_error")

    def test_wrong_lookup_or_rejected_call_does_not_satisfy_case(self):
        for tool, object_id in [("get_cad_object", "CAD-ABCD-TG02"), ("unknown", POND)]:
            with self.subTest(tool=tool, object_id=object_id):
                trace = [{"tool": tool, "result": self.snapshot.call(tool, {"object_id": object_id})}]
                self.assertFalse(pilot.has_expected_evidence("pond", trace))
        valid = [{"tool": "get_cad_object", "result": self.snapshot.call("get_cad_object", {"object_id": POND})}]
        self.assertTrue(pilot.has_expected_evidence("pond", valid))


class LocalModelHttpTests(unittest.TestCase):
    def test_loopback_model_access_works_with_a_proxy_configured(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"local result"}}]}')

            def log_message(self, *_):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
                with patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:1", "no_proxy": "example.invalid"}):
                    result = pilot.complete_local(endpoint, "test-model", [])
                self.assertEqual(result["content"], "local result")
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
