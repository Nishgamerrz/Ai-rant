#!/usr/bin/env python3
"""Write concise, safe diagnostics for a failed workflow stage."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ai_activity import redact_secrets  # noqa: E402
from narration_delegation import DelegationError, extract_tasks  # noqa: E402


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None


def _safe_detail(value, limit: int = 360) -> str:
    text = redact_secrets(" ".join(str(value or "").split()))
    return text[:limit].rstrip() + ("…" if len(text) > limit else "")


def _result_rows(path: Path, label: str) -> list[str]:
    payload = _read_json(path)
    if not isinstance(payload, dict):
        return []
    rows = []
    results = payload.get("results")
    if not isinstance(results, list):
        results = []
    for result in results:
        if not isinstance(result, dict):
            continue
        task_id = _safe_detail(result.get("id") or "task", 40)
        state = "complete" if result.get("ok") is True else _safe_detail(result.get("status") or "failed", 40)
        provider = _safe_detail(result.get("provider") or "none", 40)
        detail = _safe_detail(result.get("error") or result.get("apply_error"), 360)
        row = f"- **{label} {task_id}:** {state}; provider: {provider}."
        if detail:
            row += f" Error: {detail}"
        rows.append(row)
    if payload.get("skipped") and not rows:
        rows.append(f"- **{label}:** skipped; no result was produced.")
    return rows


def _safe_count(value) -> int:
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


def _model_failure_reason(path: Path, label: str = "story narration") -> str:
    """Read only the selected narration call's structured, safe failure reason."""
    reason = ""
    try:
        with path.open(encoding="utf-8") as source:
            for line in source:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if (isinstance(event, dict) and event.get("type") == "model_error"
                        and event.get("stage") == "ollama" and event.get("provider") == "ollama"
                        and event.get("label") == label and event.get("status") == "failed"):
                    candidate = event.get("reason")
                    if isinstance(candidate, str) and candidate.strip():
                        reason = candidate
    except (OSError, UnicodeError):
        return ""
    return _safe_detail(reason, 360)


def narration_report(*, response_path: Path, creation_result_path: Path,
                     proofread_result_path: Path, narration_path: Path,
                     selected_model: str, duration_seconds: str,
                     activity_path: Path = Path("dist/ai_activity.jsonl")) -> tuple[list[str], str]:
    rows = [
        f"- **Selected local model:** {_safe_detail(selected_model or 'not reported', 120)}.",
        f"- **Video duration:** {_safe_detail(duration_seconds or 'not reported', 40)} seconds.",
    ]
    duration = str(duration_seconds or "unknown").strip()
    response = _read_json(response_path)
    issue = ""
    if not isinstance(response, dict):
        rows.append("- **Local response:** no completed response JSON was saved.")
        model_error = _model_failure_reason(activity_path)
        if model_error:
            rows.append(f"- **Selected-model failure:** {model_error}.")
            issue = f"Selected local model failed: {model_error}."
        else:
            issue = "No completed selected-model response JSON was saved."
    else:
        rows.append(
            "- **Local response:** "
            f"{_safe_count(response.get('eval_count'))} generated tokens; "
            f"{_safe_count(response.get('elapsed_seconds'))} seconds; "
            f"done reason {_safe_detail(response.get('done_reason') or 'unknown', 40)}; "
            f"truncated={response.get('truncated') is True}."
        )
        try:
            with tempfile.TemporaryDirectory(prefix="narration-diagnosis-") as temporary:
                extract_tasks(
                    response_path,
                    Path(temporary) / "creation.json",
                    Path(temporary) / "proofread.json",
                    Path(temporary) / "draft.txt",
                    duration,
                )
            rows.append("- **Narration delegation:** first response passes required task and rationale validation.")
        except DelegationError as exc:
            issue = str(exc)
            rows.append(f"- **Narration delegation:** {_safe_detail(issue)}")
        except Exception as exc:  # noqa: BLE001 - diagnostics must not hide the original failure
            issue = f"diagnostic validation failed ({type(exc).__name__})"
            rows.append(f"- **Narration delegation:** {issue}.")

    rows.extend(_result_rows(creation_result_path, "Creation helper"))
    rows.extend(_result_rows(proofread_result_path, "Proofreading helper"))

    try:
        narration = narration_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        rows.append("- **Final narration:** no validated narration file was saved.")
    else:
        words = len(narration.split())
        rows.append(f"- **Final narration:** {words} words were saved before the stage failed.")

    if not issue:
        for path, label in ((creation_result_path, "Creation helper"),
                            (proofread_result_path, "Proofreading helper")):
            payload = _read_json(path)
            if not isinstance(payload, dict):
                issue = f"{label.lower()} result file was not produced."
                break
            results = payload.get("results")
            if not isinstance(results, list):
                issue = f"{label.lower()} result file has no valid results list."
                break
            failed = next((item for item in results
                           if isinstance(item, dict) and item.get("ok") is not True), None)
            if failed:
                issue = _safe_detail(failed.get("error") or failed.get("status") or "helper failed")
                break
    if not issue and not narration_path.is_file():
        issue = "The narration stage ended before a validated narration file was produced."
    if not issue:
        issue = "The narration stage failed after the local response; inspect the workflow's first failing command."
    return rows, _safe_detail(issue, 500)


def _escape_command_data(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("narration",))
    parser.add_argument("--response", type=Path, default=Path("narration_response.json"))
    parser.add_argument("--creation-result", type=Path, default=Path("story_creation_results.json"))
    parser.add_argument("--proofread-result", type=Path, default=Path("story_subagent_results.json"))
    parser.add_argument("--narration", type=Path, default=Path("dist/narration.txt"))
    parser.add_argument("--activity", type=Path, default=Path("dist/ai_activity.jsonl"))
    parser.add_argument("--selected-model", default=os.environ.get("SELECTED_MODEL", ""))
    parser.add_argument("--duration-seconds", default=os.environ.get("DURATION_SECONDS", ""))
    args = parser.parse_args()

    rows, issue = narration_report(
        response_path=args.response,
        creation_result_path=args.creation_result,
        proofread_result_path=args.proofread_result,
        narration_path=args.narration,
        selected_model=args.selected_model,
        duration_seconds=args.duration_seconds,
        activity_path=args.activity,
    )
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        try:
            with Path(summary).open("a", encoding="utf-8") as out:
                out.write("## Narration-stage diagnostics\n\n")
                out.write("The selected preset was kept; hidden reasoning and response text are not included.\n\n")
                out.write("\n".join(rows) + "\n")
        except OSError:
            pass
    print(f"::error title=Narration workflow failed::{_escape_command_data(issue)}", flush=True)
    for row in rows:
        print(row, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
