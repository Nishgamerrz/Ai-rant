from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LiveSubagentUiTests(unittest.TestCase):
    def test_live_chat_parses_safe_progress_streamed_answers_and_tools(self):
        source = (ROOT / "web" / "components" / "ChatWindow.tsx").read_text(encoding="utf-8")
        self.assertIn("export function parseLiveLogTail", source)
        self.assertIn(r"replace(/\x1b\[[0-9;]*m/g", source)
        self.assertIn("[subagent progress]", source)
        self.assertIn("[subagent answer]", source)
        self.assertIn("public result \\(streaming\\)", source)
        self.assertIn("[subagent tool]", source)
        self.assertIn("const toolEvent = plain.match", source)
        self.assertIn("event_id: eventId", source)
        self.assertIn("source: \"subagent\"", source)
        self.assertIn("mergeLiveMessages(messages, liveMsgs)", source)
        self.assertIn("export function mergeLiveTools", source)
        self.assertIn("const displayTools = mergeLiveTools(tools, liveTools)", source)
        self.assertIn("safePublicStatus(publicStatus)", source)
        self.assertIn("safeOllamaProgressStatus(plain)", source)
        self.assertIn("parseLiveModelActivity(tail)", source)
        self.assertIn("modelSummary", source)
        self.assertIn("Selected model · public rationale", source)
        self.assertIn("modelSummaryKind", source)
        self.assertIn("Streaming model reply", source)
        self.assertIn("quietModelProgress", source)
        model_progress = (ROOT / "web" / "lib" / "liveOllamaProgress.mjs").read_text(encoding="utf-8")
        self.assertIn("reasoning is active; private model thoughts are hidden", model_progress)
        self.assertIn("Local Ollama is processing the plan; only safe progress is shown.", model_progress)
        self.assertIn("Local Ollama is still processing the plan; private reasoning remains hidden", model_progress)
        self.assertIn("Local Ollama is preparing its structured plan; raw JSON stays hidden until validation.", model_progress)
        self.assertIn("Local Ollama is still preparing its structured plan; raw JSON stays hidden until validation", model_progress)
        self.assertIn("let modelSummaryLine = modelActivity.summaryLine", source)
        self.assertIn("if (lineIndex > modelSummaryLine)", source)
        self.assertIn('modelSummaryKind = "status"', source)
        self.assertIn("public_status:", source)
        self.assertNotIn("liveLog.slice(", source, "raw workflow logs must never render in chat")
        self.assertIn("Subagent-authored tool calls", (ROOT / "web" / "components" / "AiActivityTimeline.tsx").read_text(encoding="utf-8"))
        subagent_timeline = (ROOT / "web" / "components" / "SubagentTimeline.tsx").read_text(encoding="utf-8")
        self.assertIn("parseLiveSubagentLog", subagent_timeline)
        self.assertIn("call.publicStatus", subagent_timeline)
        self.assertIn("call.toolActivity", subagent_timeline)
        activity_timeline = (ROOT / "web" / "components" / "AiActivityTimeline.tsx").read_text(encoding="utf-8")
        self.assertIn("liveSubagentActivityEvents", activity_timeline)
        self.assertIn("[subagent answer chunk]", (ROOT / "web" / "lib" / "liveSubagentLog.mjs").read_text(encoding="utf-8"))
        result = subprocess.run(
            ["node", "--test",
             str(ROOT / "web" / "tests" / "liveSubagentLog.test.cjs"),
             str(ROOT / "web" / "tests" / "liveOllamaProgress.test.cjs"),
             str(ROOT / "web" / "tests" / "liveModelActivity.test.cjs")],
            cwd=ROOT / "web", capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)

    def test_chat_ui_never_renders_legacy_private_thought_fields(self):
        chat = (ROOT / "web" / "components" / "ChatWindow.tsx").read_text(encoding="utf-8")
        timeline = (ROOT / "web" / "components" / "AiActivityTimeline.tsx").read_text(encoding="utf-8")
        self.assertNotIn("m.thought", chat)
        self.assertNotIn("event.thinking", timeline)
        self.assertIn("Safe sub-agent progress", timeline)
        self.assertIn("Public progress", chat)


if __name__ == "__main__":
    unittest.main()
