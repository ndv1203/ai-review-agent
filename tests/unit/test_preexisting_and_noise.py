"""Unit tests for PreExistingChecker, NoiseFilterAgent, and ReviewPipeline."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ai_review.agents.finder import FinderAgent
from ai_review.agents.noise_filter import NoiseFilterAgent
from ai_review.agents.preexisting import PreExistingChecker
from ai_review.config import ReviewPolicyConfig
from ai_review.diff_parser import load_diff
from ai_review.llm.types import LLMResponse, Message, TokenUsage, ToolSpec
from ai_review.logging_utils import configure_logging
from ai_review.orchestrator.pipeline import ReviewPipeline
from ai_review.schemas import (
    DismissedComment,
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


class FakeSchemaLLM:
    """Mock LLM returning a fixed parsed schema and recording calls."""

    def __init__(
        self, parsed_obj: BaseModel, *, tokens_in: int = 120, tokens_out: int = 40
    ) -> None:
        self._parsed = parsed_obj
        self._tokens_in = tokens_in
        self._tokens_out = tokens_out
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
                "response_schema": response_schema,
            }
        )
        return LLMResponse(
            text=self._parsed.model_dump_json(),
            parsed=self._parsed,
            usage=TokenUsage(
                tokens_in=self._tokens_in,
                tokens_out=self._tokens_out,
                cost_estimate=0.00003,
            ),
            latency_ms=50.0,
            model="gemini-3.5-flash-lite",
            provider="google",
        )


def _make_finding(
    finding_id: str,
    *,
    severity: str = "major",
    confidence: float = 0.9,
    line: int = 10,
    title: str = "Bug title",
) -> Finding:
    return Finding(
        id=finding_id,
        file="app/orders.py",
        line_range=LineRange(start=line, end=line),
        severity=severity,  # type: ignore[arg-type]
        category="bug",
        title=title,
        code_snippet="discounted = price - (price / percent)",
        explanation="Incorrect discount formula.",
        suggested_fix="Use price * (1.0 - percent / 100.0).",
        confidence=confidence,
    )


def test_preexisting_checker_separates_preexisting_from_new_findings() -> None:
    parsed = load_diff(str(FIXTURES_DIR / "preexisting_and_noise.diff"))
    f_old = _make_finding("F-001", severity="blocker", line=6, title="Legacy SQL injection")
    f_new = _make_finding("F-002", severity="major", line=13, title="Wrong discount formula")
    f_missing = _make_finding("F-003", severity="minor", line=14, title="Missing bounds check")

    fake_llm = FakeSchemaLLM(
        PreExistingReport(
            decisions=[
                PreExistingDecision(
                    finding_id="F-001",
                    introduced_by_this_change=False,
                    reason="Line 6 is unchanged context from base.",
                ),
                PreExistingDecision(
                    finding_id="F-002",
                    introduced_by_this_change=True,
                    reason="Line 13 was added by this diff.",
                ),
            ]
        )
    )
    checker = PreExistingChecker(
        llm_client=fake_llm,
        prompt_path=REPO_ROOT / "prompts" / "preexisting.md",
        run_id="run-pre-1",
    )

    res = checker.run(
        parsed,
        [f_old, f_new, f_missing],
        base_files={"app/orders.py": "old base file"},
    )
    assert [f.id for f in res.introduced_findings] == ["F-002", "F-003"]
    assert len(res.preexisting_findings) == 1
    assert res.preexisting_findings[0].finding.id == "F-001"
    assert res.preexisting_findings[0].introduced_by_this_change is False
    assert "<untrusted_base_context>" in fake_llm.calls[0]["messages"][1].content


def test_preexisting_checker_skips_llm_when_no_findings() -> None:
    parsed = load_diff(str(FIXTURES_DIR / "preexisting_and_noise.diff"))
    fake_llm = FakeSchemaLLM(PreExistingReport(decisions=[]))
    checker = PreExistingChecker(
        llm_client=fake_llm,
        prompt_path=REPO_ROOT / "prompts" / "preexisting.md",
        run_id="run-pre-empty",
    )

    res = checker.run(parsed, [])
    assert res.introduced_findings == []
    assert fake_llm.calls == []


def test_noise_filter_drops_duplicates_nits_low_confidence_and_enforces_cap() -> None:
    parsed = load_diff(str(FIXTURES_DIR / "preexisting_and_noise.diff"))
    f_blocker = _make_finding("F-001", severity="blocker", confidence=0.95, title="Blocker bug")
    f_dup = _make_finding("F-002", severity="major", confidence=0.80, title="Duplicate of F-001")
    f_nit = _make_finding("F-003", severity="nit", confidence=0.90, title="Style nit")
    f_low_conf = _make_finding("F-004", severity="minor", confidence=0.30, title="Speculative")
    f_major = _make_finding("F-005", severity="major", confidence=0.85, title="Major bug")
    f_minor = _make_finding("F-006", severity="minor", confidence=0.75, title="Minor bug")

    fake_llm = FakeSchemaLLM(
        NoiseFilterReport(
            decisions=[
                NoiseDecision(finding_id="F-001", keep=True, reason="High-signal blocker."),
                NoiseDecision(
                    finding_id="F-002",
                    keep=False,
                    reason="Duplicate of F-001.",
                    merged_into="F-001",
                ),
                NoiseDecision(finding_id="F-003", keep=True, reason="Left for policy check."),
                NoiseDecision(finding_id="F-004", keep=True, reason="Left for confidence check."),
                NoiseDecision(finding_id="F-005", keep=True, reason="Valid major bug."),
                NoiseDecision(finding_id="F-006", keep=True, reason="Valid minor bug."),
            ]
        )
    )
    policy = ReviewPolicyConfig(max_comments_per_review=2, drop_nit=True, min_confidence=0.5)
    noise_agent = NoiseFilterAgent(
        llm_client=fake_llm,
        prompt_path=REPO_ROOT / "prompts" / "noise_filter.md",
        policy=policy,
        run_id="run-noise-1",
    )

    res = noise_agent.run(
        parsed,
        [f_minor, f_dup, f_nit, f_low_conf, f_major, f_blocker],
        dismissed_history=[
            DismissedComment(
                file="app/orders.py",
                title="Formatting preference",
                reason="Handled by ruff.",
            )
        ],
    )

    # Kept should be ranked blocker then major (cap=2 drops minor)
    assert [f.id for f in res.kept_findings] == ["F-001", "F-005"]
    assert res.after_llm_count == 5
    assert res.llm_dropped_count == 1
    assert res.merged_duplicate_count == 1
    assert res.nit_dropped_count == 1
    assert res.low_confidence_dropped_count == 1
    assert res.cap_dropped_count == 1
    assert len(res.dropped_findings) == 4
    assert "<untrusted_dismissed_history>" in fake_llm.calls[0]["messages"][1].content


def test_review_pipeline_records_before_after_stats_and_logs() -> None:
    parsed = load_diff(str(FIXTURES_DIR / "preexisting_and_noise.diff"))
    log_buf = io.StringIO()
    configure_logging(level="INFO", json_format=True, stream=log_buf)

    f_pre = _make_finding("F-001", severity="blocker", line=6, title="Pre-existing SQLi")
    f_bug = _make_finding("F-002", severity="major", line=13, title="Broken discount formula")
    f_dup = _make_finding("F-003", severity="minor", line=13, title="Duplicate discount comment")
    f_nit = _make_finding("F-004", severity="nit", line=18, title="Rename local var")

    finder_llm = FakeSchemaLLM(
        FinderReport(findings=[f_pre, f_bug, f_dup, f_nit], summary="Found 4 raw issues.")
    )
    pre_llm = FakeSchemaLLM(
        PreExistingReport(
            decisions=[
                PreExistingDecision(
                    finding_id="F-001",
                    introduced_by_this_change=False,
                    reason="Unchanged legacy line.",
                ),
                PreExistingDecision(
                    finding_id="F-002",
                    introduced_by_this_change=True,
                    reason="Added line.",
                ),
                PreExistingDecision(
                    finding_id="F-003",
                    introduced_by_this_change=True,
                    reason="Added line.",
                ),
                PreExistingDecision(
                    finding_id="F-004",
                    introduced_by_this_change=True,
                    reason="Added line.",
                ),
            ]
        )
    )
    noise_llm = FakeSchemaLLM(
        NoiseFilterReport(
            decisions=[
                NoiseDecision(finding_id="F-002", keep=True, reason="Real logic defect."),
                NoiseDecision(
                    finding_id="F-003",
                    keep=False,
                    reason="Duplicate of F-002.",
                    merged_into="F-002",
                ),
                NoiseDecision(finding_id="F-004", keep=True, reason="Minor nit."),
            ]
        )
    )

    pipeline = ReviewPipeline(
        finder=FinderAgent(
            llm_client=finder_llm,
            prompt_path=REPO_ROOT / "prompts" / "finder.md",
            run_id="run-pipe-1",
            pr_id="pr-77",
        ),
        preexisting=PreExistingChecker(
            llm_client=pre_llm,
            prompt_path=REPO_ROOT / "prompts" / "preexisting.md",
            run_id="run-pipe-1",
            pr_id="pr-77",
        ),
        noise_filter=NoiseFilterAgent(
            llm_client=noise_llm,
            prompt_path=REPO_ROOT / "prompts" / "noise_filter.md",
            policy=ReviewPolicyConfig(
                max_comments_per_review=10, drop_nit=True, min_confidence=0.5
            ),
            run_id="run-pipe-1",
            pr_id="pr-77",
        ),
        run_id="run-pipe-1",
        pr_id="pr-77",
    )

    result = pipeline.run(parsed)
    assert [f.id for f in result.findings] == ["F-002"]
    assert [p.finding.id for p in result.preexisting_findings] == ["F-001"]
    assert result.stats.finder_count == 4
    assert result.stats.after_preexisting_count == 3
    assert result.stats.preexisting_dropped_count == 1
    assert result.stats.after_noise_llm_count == 2
    assert result.stats.noise_llm_dropped_count == 1
    assert result.stats.merged_duplicate_count == 1
    assert result.stats.nit_dropped_count == 1
    assert result.stats.final_count == 1
    assert result.stats.total_dropped_count == 3
    assert result.total_tokens_in == 360
    assert result.total_tokens_out == 120

    log_records = [json.loads(line) for line in log_buf.getvalue().strip().splitlines()]
    pipeline_logs = [r for r in log_records if r["message"] == "Review pipeline completed"]
    assert len(pipeline_logs) == 1
    assert pipeline_logs[0]["finder_count"] == 4
    assert pipeline_logs[0]["final_count"] == 1
    assert pipeline_logs[0]["preexisting_dropped_count"] == 1
    assert pipeline_logs[0]["pr_id"] == "pr-77"
