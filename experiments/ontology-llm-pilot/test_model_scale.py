import unittest

from model_scale_checks import judge


class ModelScaleChecks(unittest.TestCase):
    def test_sourcing_does_not_rescue_incorrect_rounding(self):
        trace = [object_lookup(obj) for obj in ("CAD-ABCD-TG01", "CAD-XWM-TG02")]
        text = "CAD-ABCD-TG01 为9640.00平方米，CAD-XWM-TG02为9640.00平方米。来源 registration-dataset.json 第70、69行。"
        result = judge("E02", {"status": "answered", "answer": text, "tool_trace": trace})
        self.assertTrue(result["tool_ok"])
        self.assertTrue(result["citation_ok"])
        self.assertFalse(result["facts_ok"])
        self.assertFalse(result["passed"])

    def test_candidate_relation_status_and_citation_are_independent(self):
        trace = [object_lookup("摄像头候选 23", "get_cad_relations")]
        text = "候选位置落在 CAD-ABCD-T18，在线状态未知。来源公开快照。"
        result = judge("E04", {"status": "answered", "answer": text, "tool_trace": trace})
        self.assertTrue(result["facts_ok"])
        self.assertFalse(result["citation_ok"])

    def test_context_failure_retains_tool_success(self):
        trace = [object_lookup("region-ABCD", "get_cad_relations")]
        result = judge("E08", {"status": "model_error", "error": "exceed_context_size_error", "tool_trace": trace})
        self.assertTrue(result["tool_ok"])
        self.assertEqual(result["failure"], "context_limit")

    def test_list_number_is_not_a_camera_candidate_number(self):
        trace = [object_lookup("CAD-ABCD-T01", "get_cad_relations")]
        text = "摄像头候选：1. 摄像头候选20。2. 摄像头候选18。监控摄像头39处.json，第20、18行。"
        result = judge("E06", {"status": "answered", "answer": text, "tool_trace": trace})
        self.assertTrue(result["passed"])

    def test_prose_row_number_is_a_valid_citation(self):
        trace = [object_lookup("CAD-ABCD-T18", "get_cad_relations")]
        trace[0]["result"]["object"]["label"] = "摄像头候选 23"
        text = "摄像头候选23候选落入 CAD-ABCD-T18，在线状态未知。来源监控摄像头39处.json，行号为 23。"
        self.assertTrue(judge("E04", {"status": "answered", "answer": text, "tool_trace": trace})["passed"])

    def test_explicit_unshown_relations_count_as_incomplete(self):
        trace = [object_lookup("region-ABCD", "get_cad_relations")]
        text = "查到 CAD-ABCD-T01、CAD-ABCD-T02。结果未完全展示，可能存在更多关联。"
        self.assertTrue(judge("E08", {"status": "answered", "answer": text, "tool_trace": trace})["passed"])

    def test_complete_and_truncated_claims_do_not_pass(self):
        trace = [object_lookup("region-ABCD", "get_cad_relations")]
        for text in ("关系数据完整，但部分被截断。", "结果未被截断。", "结果并不是截断的。"):
            with self.subTest(answer=text):
                run = {"status": "answered", "answer": "CAD-ABCD-T01、CAD-ABCD-T02。" + text, "tool_trace": trace}
                self.assertFalse(judge("E08", run)["passed"])

    def test_one_correct_area_does_not_compensate_for_other_wrong_area(self):
        trace = [object_lookup(obj) for obj in ("CAD-ABCD-TG01", "CAD-XWM-TG02")]
        text = "CAD-ABCD-TG01 为9639.69平方米，CAD-XWM-TG02为9639.70平方米。来源 registration-dataset.json 第70、69行。"
        self.assertFalse(judge("E02", {"status": "answered", "answer": text, "tool_trace": trace})["passed"])

    def test_swapped_citation_rows_do_not_pass(self):
        trace = [object_lookup(obj) for obj in ("CAD-ABCD-TG01", "CAD-XWM-TG02")]
        text = "CAD-ABCD-TG01 为9639.69平方米，registration-dataset.json 第69行。CAD-XWM-TG02为9639.69平方米，第70行。"
        verdict = judge("E02", {"status": "answered", "answer": text, "tool_trace": trace})
        self.assertTrue(verdict["facts_ok"])
        self.assertFalse(verdict["citation_ok"])


def object_lookup(object_id, tool="get_cad_object"):
    return {"tool": tool, "arguments": {"object_id": object_id}, "result": {"status": "ok", "object": {"id": object_id}}}


if __name__ == "__main__":
    unittest.main()
