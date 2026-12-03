from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


class WorkflowFailureReportTests(unittest.TestCase):
    def test_narration_diagnostics_identify_a_missing_model_authored_task_without_leaking_text(self):
        from workflow_failure_report import narration_report

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            response = root / "narration_response.json"
            response.write_text(json.dumps({
                "model": "qwen3:8b",
                "done_reason": "stop",
                "eval_count": 412,
                "elapsed_seconds": 45.6,
                "truncated": False,
                "message": {"content": json.dumps({
                    "public_rationale": "The brothers' promise gives the ending a clear emotional payoff.",
                    "narration": "SECRET_PRIVATE_STORY_TEXT",
                    "subagent_tasks": [],
                    "thinking": "PRIVATE_CHAIN_OF_THOUGHT",
                })},
                "thinking": "PRIVATE_CHAIN_OF_THOUGHT",
            }), encoding="utf-8")
            creation = root / "creation.json"
            proofread = root / "proofread.json"
            narration = root / "dist" / "narration.txt"
            rows, issue = narration_report(
                response_path=response,
                creation_result_path=creation,
                proofread_result_path=proofread,
                narration_path=narration,
                selected_model="qwen3:8b",
                duration_seconds="98",
                activity_path=root / "activity.jsonl",
            )

        combined = "\n".join(rows) + issue
        self.assertIn("qwen3:8b", combined)
        self.assertIn("Video duration:** 98 seconds", combined)
        self.assertIn("exactly two narration sub-agent tasks", combined)
        self.assertIn("Narration delegation", combined)
        self.assertNotIn("SECRET_PRIVATE_STORY_TEXT", combined)
        self.assertNotIn("PRIVATE_CHAIN_OF_THOUGHT", combined)

    def test_malformed_diagnostics_inputs_fall_back_without_crashing(self):
        from workflow_failure_report import narration_report

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            response = root / "response.json"
            response.write_text(json.dumps({
                "eval_count": "not-a-count",
                "elapsed_seconds": "NaN",
                "truncated": "false",
                "message": {"content": "not valid JSON"},
            }), encoding="utf-8")
            results = root / "results.json"
            results.write_text(json.dumps({"results": "malformed"}), encoding="utf-8")
            rows, issue = narration_report(
                response_path=response,
                creation_result_path=results,
                proofread_result_path=root / "missing-proofread.json",
                narration_path=root / "missing-narration.txt",
                selected_model="qwen3:8b",
                duration_seconds="98",
                activity_path=root / "activity.jsonl",
            )

        combined = "\n".join(rows) + issue
        self.assertIn("0 generated tokens; 0 seconds", combined)
        self.assertIn("truncated=False", combined)
        self.assertNotIn("not-a-count", combined)

    def test_narration_diagnostics_include_the_structured_selected_model_failure(self):
        from workflow_failure_report import narration_report

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            activity = root / "ai_activity.jsonl"
            events = [
                {"type": "model_error", "stage": "ollama", "provider": "ollama",
                 "label": "other stage", "status": "failed", "reason": "ignore this event"},
                {"type": "model_error", "stage": "ollama", "provider": "ollama",
                 "label": "story narration", "status": "failed",
                 "reason": "selected model produced no answer after one same-model retry"},
            ]
            activity.write_text("\n".join(json.dumps(event) for event in events) + "\n",
                                encoding="utf-8")
            rows, issue = narration_report(
                response_path=root / "missing-response.json",
                creation_result_path=root / "missing-creation.json",
                proofread_result_path=root / "missing-proofread.json",
                narration_path=root / "missing-narration.txt",
                selected_model="qwen3:4b",
                duration_seconds="30",
                activity_path=activity,
            )

        combined = "\n".join(rows) + issue
        self.assertIn("Selected-model failure", combined)
        self.assertIn("selected model produced no answer after one same-model retry", combined)
        self.assertNotIn("ignore this event", combined)

    def test_narration_diagnostics_validate_using_the_run_duration(self):
        import workflow_failure_report

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            response = root / "response.json"
            response.write_text(json.dumps({
                "message": {"content": json.dumps({
                    "public_rationale": "Maya's small promise makes the final choice feel earned.",
                    "narration": "Maya found a lost key near the station.",
                    "subagent_tasks": [
                        {"id": "t1", "kind": "write", "topic": "narration",
                         "instruction": "Develop the draft into a vivid narration.",
                         "input": "USE_FIRST_DRAFT"},
                        {"id": "t2", "kind": "edit", "topic": "narration",
                         "instruction": "Proofread grammar, spelling, punctuation, names, and continuity.",
                         "input": "USE_T1_CREATION_RESULT"},
                    ],
                })},
            }), encoding="utf-8")
            with patch.object(workflow_failure_report, "extract_tasks",
                              wraps=workflow_failure_report.extract_tasks) as extract:
                workflow_failure_report.narration_report(
                    response_path=response,
                    creation_result_path=root / "creation.json",
                    proofread_result_path=root / "proofread.json",
                    narration_path=root / "narration.txt",
                    selected_model="qwen3:8b",
                    duration_seconds="98",
                    activity_path=root / "activity.jsonl",
                )

        self.assertEqual(extract.call_args.args[-1], "98")

    def test_narration_diagnostics_report_helper_provider_errors_safely(self):
        from workflow_failure_report import narration_report

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            creation = root / "creation.json"
            creation.write_text(json.dumps({"results": [{
                "id": "t1", "kind": "write", "ok": False,
                "status": "skipped", "provider": "none",
                "error": "no provider credentials configured; Bearer abcdefghijklmnop123456",
            }]}), encoding="utf-8")
            rows, issue = narration_report(
                response_path=root / "missing-response.json",
                creation_result_path=creation,
                proofread_result_path=root / "missing-proofread.json",
                narration_path=root / "missing-narration.txt",
                selected_model="qwen3:8b",
                duration_seconds="98",
                activity_path=root / "activity.jsonl",
            )

        combined = "\n".join(rows) + issue
        self.assertIn("Creation helper t1", combined)
        self.assertIn("no provider credentials configured", combined)
        self.assertNotIn("Bearer", combined)
        self.assertIn("[REDACTED]", combined)
        self.assertNotIn("abcdefghijklmnop123456", combined)

    def test_workflow_reports_narration_failures_with_hidden_reasoning_kept_out(self):
        workflow = (ROOT / ".github" / "workflows" / "main.yml").read_text(encoding="utf-8")
        story = workflow.index("- name: Write a believable real-life story")
        diagnosis = workflow.index("- name: Report safe narration-stage diagnostics", story)
        map_step = workflow.index("- name: Orchestrate and review the delegated map", diagnosis)
        self.assertIn("id: story", workflow[story:diagnosis])
        self.assertIn("steps.story.outcome == 'failure'", workflow[diagnosis:map_step])
        self.assertIn("SELECTED_MODEL: ${{ steps.model-preset.outputs.selected_model }}", workflow[diagnosis:map_step])
        self.assertIn('workflow_failure_report.py narration --duration-seconds "$DURATION_SECONDS"',
                      workflow[diagnosis:map_step])


if __name__ == "__main__":
    unittest.main()
