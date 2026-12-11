"""Unit tests for FinderAgent (mocked LLMClient)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from ai_review.agents.finder import FinderAgent, render_numbered_diff
from ai_review.diff_parser import load_diff, parse_unified_diff
from ai_review.llm.types import LLMResponse, Message, TokenUsage, ToolSpec
from ai_review.schemas import FinderReport, Finding, LineRange

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "diffs"


class FakeLLMClient:
    """Mock LLMClient capturing calls and returning a predetermined FinderReport."""

    def __init__(self, report: FinderReport) -> None:
        self._report = report
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        self.calls.append(
            {
                "messages": list(messages),
                "tools": tools,
                "response_schema": response_schema,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        return LLMResponse(
            text=self._report.model_dump_json(),
            parsed=self._report,
            usage=TokenUsage(tokens_in=320, tokens_out=95, cost_estimate=0.00007),
            latency_ms=110.0,
            model="gemini-3.5-flash-lite",
            provider="google",
        )


def _sample_finding(
    *,
    finding_id: str = "F-001",
    file: str = "app/users.py",
    severity: str = "blocker",
) -> Finding:
    return Finding(
        id=finding_id,
        file=file,
        line_range=LineRange(start=5, end=6),
        severity=severity,  # type: ignore[arg-type]
        category="security",
        title="SQL injection via interpolated query",
        code_snippet="query = f\"SELECT id, username FROM users WHERE username = '{username}'\"",
        explanation="Interpolating username directly into SQL allows SQL injection.",
        suggested_fix="Use parameterized SQL placeholders (?, (username,)).",
        confidence=0.98,
    )


def test_finder_reports_valid_findings_and_wraps_untrusted_blocks() -> None:
    parsed = load_diff(str(FIXTURES_DIR / "sql_injection_bug.diff"))
    fake_llm = FakeLLMClient(
        FinderReport(
            findings=[_sample_finding()],
            summary="Found one SQL injection blocker in app/users.py.",
        )
    )
    agent = FinderAgent(
        llm_client=fake_llm,
        prompt_path=REPO_ROOT / "prompts" / "finder.md",
        run_id="run-finder-1",
    )

    result = agent.run(
        parsed,
        review_rules=(REPO_ROOT / "REVIEW_RULES.md").read_text(encoding="utf-8"),
    )

    assert len(result.report.findings) == 1
    assert result.report.findings[0].file == "app/users.py"
    assert result.dropped_out_of_scope == 0
    assert result.usage.tokens_in == 320
    assert result.usage.tokens_out == 95
    assert len(fake_llm.calls) == 1

    sent_messages = fake_llm.calls[0]["messages"]
    assert fake_llm.calls[0]["response_schema"] is FinderReport
    assert "UNTRUSTED DATA" in sent_messages[0].content
    assert "<untrusted_diff>" in sent_messages[1].content
    assert "<untrusted_review_rules>" in sent_messages[1].content
    assert "+L5:" in sent_messages[1].content


def test_finder_drops_out_of_scope_files_and_deduplicates_ids() -> None:
    parsed = load_diff(str(FIXTURES_DIR / "sql_injection_bug.diff"))
    fake_llm = FakeLLMClient(
        FinderReport(
            findings=[
                _sample_finding(finding_id="F-001", file="b/app/users.py"),
                _sample_finding(finding_id="F-001", file="app/users.py", severity="major"),
                _sample_finding(finding_id="F-002", file="app/unrelated.py"),
            ],
            summary="Reported findings.",
        )
    )
    agent = FinderAgent(
        llm_client=fake_llm,
        prompt_path=REPO_ROOT / "prompts" / "finder.md",
        run_id="run-finder-scope",
    )

    result = agent.run(parsed)
    assert result.dropped_out_of_scope == 1
    assert len(result.report.findings) == 2
    assert result.report.findings[0].file == "app/users.py"
    assert len({f.id for f in result.report.findings}) == 2


def test_finder_skips_llm_on_empty_or_binary_only_diff() -> None:
    empty_diff = parse_unified_diff("", source="empty")
    fake_llm = FakeLLMClient(FinderReport(findings=[], summary="unused"))
    agent = FinderAgent(
        llm_client=fake_llm,
        prompt_path=REPO_ROOT / "prompts" / "finder.md",
        run_id="run-finder-empty",
    )

    result = agent.run(empty_diff)
    assert result.report.findings == []
    assert fake_llm.calls == []
    assert result.usage.total_tokens == 0


def test_finder_reads_file_context_safely_within_context_root(tmp_path: Path) -> None:
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    (app_dir / "users.py").write_text("def helper():\n    return 1\n", encoding="utf-8")

    parsed = load_diff(str(FIXTURES_DIR / "sql_injection_bug.diff"))
    fake_llm = FakeLLMClient(FinderReport(findings=[], summary="Clean."))
    agent = FinderAgent(
        llm_client=fake_llm,
        prompt_path=REPO_ROOT / "prompts" / "finder.md",
        run_id="run-finder-ctx",
    )

    agent.run(parsed, context_root=tmp_path)
    user_msg = fake_llm.calls[0]["messages"][1].content
    assert "<untrusted_file_context>" in user_msg
    assert "def helper():" in user_msg


def test_line_range_rejects_inverted_bounds() -> None:
    with pytest.raises(ValueError, match="must be >= start"):
        LineRange(start=10, end=5)


def test_render_numbered_diff_formats_add_and_delete_lines() -> None:
    parsed = load_diff(str(FIXTURES_DIR / "sql_injection_bug.diff"))
    rendered = render_numbered_diff(parsed)
    assert "=== FILE: app/users.py (status=modified) ===" in rendered
    assert "-L5:" in rendered
    assert "+L5:" in rendered
