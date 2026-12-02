import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

try:
    import openai
except ImportError:
    import sys
    from types import SimpleNamespace
    sys.modules["openai"] = SimpleNamespace(OpenAI=Mock())

import run_llm


class TestRunLLM(unittest.TestCase):
    def setUp(self):
        self.case = {
            "id": "compilation_001",
            "commit": "a" * 40,
            "lines": [
                "[INFO] Scanning for projects...",
                "[ERROR] bogenliga/common/Example.java: cannot find symbol",
                "Caused by: java.lang.IllegalStateException",
                "    at org.framework.Runner.run(Runner.java:5)",
                "    at de.bogenliga.Example.run(Example.java:4)",
                "[INFO] BUILD FAILURE",
            ],
            "diff": "--- a/Example.java\n+++ b/Example.java\n-old\n+new",
            "files": {"bogenliga/common/Example.java"},
            "reports": [],
        }
        self.variants = run_llm.prepare(self.case)
        self.answer = {
            "error_class": "compilation",
            "causal_file": "bogenliga/common/Example.java",
            "root_cause": "Eine Methode fehlt.",
            "evidence_lines": [{"line": 2, "text": self.case["lines"][1]}],
            "confidence": 0.8,
            "alternative_explanations": [],
            "suggested_fix": "Methode ergänzen.",
        }

    def check_answer(self, answer):
        _, result = run_llm.validate(json.dumps(answer), self.case, self.variants["v1"])
        return result

    def test_drei_varianten(self):
        self.assertEqual(set(self.variants), {"v0", "v1", "v2"})
        self.assertEqual(len({v["messages"][0]["content"] for v in self.variants.values()}), 1)

        v0 = json.loads(self.variants["v0"]["messages"][1]["content"])
        v1 = json.loads(self.variants["v1"]["messages"][1]["content"])
        v2 = json.loads(self.variants["v2"]["messages"][1]["content"])

        self.assertIn("maven_log", v0)
        self.assertIn("maven_errors", v1)
        self.assertEqual(v2.pop("change_diff"), self.case["diff"])
        self.assertEqual(v2, v1)

    def test_keine_ground_truth_in_den_eingaben(self):
        for variant in self.variants.values():
            payload = json.dumps(variant["messages"])
            self.assertNotIn("ground_truth.json", payload)
            self.assertNotIn("metadata.json", payload)

    def test_gueltige_diagnose(self):
        self.assertTrue(self.check_answer(self.answer)["valid"])

    def test_erfundene_logzeile(self):
        self.answer["evidence_lines"] = [{"line": 2, "text": "Erfundener Fehler"}]
        self.assertFalse(self.check_answer(self.answer)["valid"])

    def test_erfundene_datei(self):
        self.answer["causal_file"] = "Missing.java"
        self.assertFalse(self.check_answer(self.answer)["valid"])

    def test_ungueltige_konfidenz(self):
        self.answer["confidence"] = 1.5
        self.assertFalse(self.check_answer(self.answer)["valid"])

    def test_datei_nicht_ueberschreiben(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "result.json"
            run_llm.save_json(path, {"ok": True})
            with self.assertRaises(FileExistsError):
                run_llm.save_json(path, {"ok": False})

    def test_api_aufruf_ohne_internet(self):
        client = Mock()
        result = client.chat.completions.create.return_value
        result.choices = [Mock()]
        result.choices[0].message.content = json.dumps(self.answer)
        result.choices[0].finish_reason = "stop"
        result.usage = None
        result.model = run_llm.MODEL

        record = run_llm.run_request(client, self.case, "v1", self.variants["v1"], 1)
        self.assertEqual(record["status"], "completed")
        self.assertTrue(record["validation"]["valid"])
        client.chat.completions.create.assert_called_once()

if __name__ == "__main__":
    unittest.main()
