import unittest

from live_api_benchmark import ApiError, verify_release, score
from live_api_cases import CASES, CATEGORIES, RELEASE


class BenchmarkTests(unittest.TestCase):
    def test_release_must_match(self):
        self.assertEqual(verify_release({"release_id": RELEASE})["release_id"], RELEASE)
        with self.assertRaises(ApiError):
            verify_release({"release_id": "other"})

    def test_evidence_must_be_in_a_tool_return(self):
        case = CASES[0]
        answer = {"facts": case["facts"], "evidence": case["evidence"], "answer": "找到销售单。"}
        trace = [{"signature": case["steps"][0], "result": {}}]
        self.assertFalse(score(case, answer, trace)["passed"])
        trace[0]["result"]["ref"] = case["evidence"][0]
        self.assertTrue(score(case, answer, trace)["passed"])

    def test_levels_and_ids(self):
        self.assertEqual(len({case["id"] for case in CASES}), len(CASES))
        self.assertEqual(
            {(case["category"], case["level"]) for case in CASES},
            {(category, level) for category in CATEGORIES.values() for level in ("L1", "L2", "L3")},
        )


if __name__ == "__main__":
    unittest.main()
