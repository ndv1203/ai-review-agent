"""Unit tests for structured logging and the review CLI."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from ai_review.cli import main
from ai_review.llm.types import LLMResponse, Message, TokenUsage, ToolSpec
from ai_review.logging_utils import configure_logging, get_run_logger
from ai_review.schemas import (
    FinderReport,
    Finding,
    LineRange,
    NoiseDecision,
    NoiseFilterReport,
    PreExistingDecision,
    PreExistingReport,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "diffs"


class _StubPipelineLLM:
    def complete(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        if response_schema is FinderReport:
            parsed: BaseModel = FinderReport(
                findings=[
                    Finding(
                        id="F-001",
                        file="app/users.py",
                        line_range=LineRange(start=5, end=6),
                        severity="blocker",
                        category="security",
                        title="SQL injection",
                        code_snippet="cur = conn.execute(query)",
                        explanation="Unsanitized interpolation in SQL query.",
                        suggested_fix="Use parameterized query.",
                        confidence=0.95,
                    )
                ],
                summary="Detected 1 SQL injection issue.",
            )
        elif response_schema is PreExistingReport:
            parsed = PreExistingReport(
                decisions=[
                    PreExistingDecision(
                        finding_id="F-001",
                        introduced_by_this_change=True,
                        reason="Introduced in added lines.",
                    )
                ]
            )
        elif response_schema is NoiseFilterReport:
            parsed = NoiseFilterReport(
                decisions=[
                    NoiseDecision(
                        finding_id="F-001",
                        keep=True,
                        reason="High-severity security vulnerability.",
                    )
                ]
            )
        else:
            raise AssertionError(f"Unexpected schema: {response_schema}")

        return LLMResponse(
            text=parsed.model_dump_json(),
            parsed=parsed,
            usage=TokenUsage(tokens_in=200, tokens_out=60, cost_estimate=0.000044),
            latency_ms=85.0,
            model="gemini-3.5-flash-lite",
            provider="google",
        )


def test_json_logging_includes_run_id_and_pr_id() -> None:
    buffer = io.StringIO()
    configure_logging(level="INFO", json_format=True, stream=buffer)
    logger = get_run_logger("ai_review.test", run_id="run-abc123", pr_id="pr-42")
    logger.info("hello world", extra={"extra_fields": {"step": "parse"}})

    record = json.loads(buffer.getvalue().strip())
    assert record["run_id"] == "run-abc123"
    assert record["pr_id"] == "pr-42"
    assert record["message"] == "hello world"
    assert record["step"] == "parse"


def test_cli_review_parse_only_text_and_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    diff_file = tmp_path / "change.diff"
    diff_file.write_text(
        """\
diff --git a/foo.py b/foo.py
--- a/foo.py
+++ b/foo.py
@@ -1 +1,2 @@
 a = 1
+b = 2
""",
        encoding="utf-8",
    )

    exit_code = main(
        [
            "review",
            "--diff",
            str(diff_file),
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--pr-id",
            "pr-99",
            "--parse-only",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "Files: 1 (+1 / -0)" in captured.out
    assert "foo.py" in captured.out
    log_lines = [json.loads(line) for line in captured.err.strip().splitlines()]
    assert len(log_lines) >= 2
    assert all(line["pr_id"] == "pr-99" and line["run_id"].startswith("run-") for line in log_lines)

    exit_code_json = main(
        [
            "review",
            "--diff",
            str(diff_file),
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--parse-only",
            "--json",
        ]
    )
    assert exit_code_json == 0
    captured_json = capsys.readouterr()
    payload = json.loads(captured_json.out)
    assert payload["summary"] == {"total_files": 1, "total_additions": 1, "total_deletions": 0}


def test_cli_review_runs_full_pipeline_and_finder_only(capsys: pytest.CaptureFixture[str]) -> None:
    diff_path = FIXTURES_DIR / "sql_injection_bug.diff"

    exit_code = main(
        [
            "review",
            "--diff",
            str(diff_path),
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--rules",
            str(REPO_ROOT / "REVIEW_RULES.md"),
        ],
        llm_client=_StubPipelineLLM(),
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "Filter stats: finder=1 -> after_preexisting=1" in captured.out
    assert "Findings: 1" in captured.out
    assert "[BLOCKER]" in captured.out

    exit_code_json = main(
        [
            "review",
            "--diff",
            str(diff_path),
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--rules",
            str(REPO_ROOT / "REVIEW_RULES.md"),
            "--json",
        ],
        llm_client=_StubPipelineLLM(),
    )
    assert exit_code_json == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["pipeline"]["stats"]["finder_count"] == 1
    assert payload["pipeline"]["stats"]["final_count"] == 1

    exit_code_finder_only = main(
        [
            "review",
            "--diff",
            str(diff_path),
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--rules",
            str(REPO_ROOT / "REVIEW_RULES.md"),
            "--finder-only",
            "--json",
        ],
        llm_client=_StubPipelineLLM(),
    )
    assert exit_code_finder_only == 0
    finder_payload = json.loads(capsys.readouterr().out)
    assert len(finder_payload["finder"]["report"]["findings"]) == 1


def test_cli_review_returns_nonzero_on_invalid_diff(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main(
        [
            "review",
            "--diff",
            "nonexistent-ref-xyz-12345",
            "--config",
            str(REPO_ROOT / "config.yaml"),
            "--models",
            str(REPO_ROOT / "models.yaml"),
            "--parse-only",
        ]
    )
    assert exit_code == 1
    captured = capsys.readouterr()
    assert "Failed to load diff" in captured.err
