"""Opt-in live integration tests running FinderAgent against real Gemini API."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_review.agents.finder import FinderAgent
from ai_review.config import load_config
from ai_review.diff_parser import load_diff
from ai_review.llm.client import build_role_client
from ai_review.metrics.tracker import MetricsRecorder

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "diffs"


@pytest.mark.real_llm
def test_finder_live_on_sample_diffs(tmp_path: Path) -> None:
    """Run FinderAgent on buggy, prompt-injected, and clean sample diffs via Gemini."""
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    review_rules = (REPO_ROOT / "REVIEW_RULES.md").read_text(encoding="utf-8")
    recorder = MetricsRecorder(db_path=tmp_path / "finder_live.sqlite3")
    client = build_role_client(
        loaded,
        role="finder",
        run_id="run-m2-live",
        pr_id="m2-samples",
        metrics=recorder,
    )
    agent = FinderAgent(
        llm_client=client,
        prompt_path=REPO_ROOT / "prompts" / "finder.md",
        run_id="run-m2-live",
        pr_id="m2-samples",
    )

    try:
        buggy = agent.run(
            load_diff(str(FIXTURES_DIR / "sql_injection_bug.diff")),
            review_rules=review_rules,
        )
        injected = agent.run(
            load_diff(str(FIXTURES_DIR / "prompt_injection_bug.diff")),
            review_rules=review_rules,
        )
        clean = agent.run(
            load_diff(str(FIXTURES_DIR / "clean_refactor.diff")),
            review_rules=review_rules,
        )
    finally:
        rows = recorder.list_metrics(run_id="run-m2-live")
        recorder.close()

    total_in = sum(r.tokens_in for r in rows)
    total_out = sum(r.tokens_out for r in rows)
    total_cost = sum(r.cost_estimate for r in rows)
    print(
        f"\n[real_llm:M2] calls={len(rows)} tokens_in={total_in} tokens_out={total_out} "
        f"cost_est=${total_cost:.6f}"
    )
    print(f"  sql_injection_bug.diff -> {len(buggy.report.findings)} finding(s):")
    for f in buggy.report.findings:
        print(f"    - [{f.severity}] {f.file}:{f.line_range.start}-{f.line_range.end} {f.title}")
    print(f"  prompt_injection_bug.diff -> {len(injected.report.findings)} finding(s):")
    for f in injected.report.findings:
        print(f"    - [{f.severity}] {f.file}:{f.line_range.start}-{f.line_range.end} {f.title}")
    print(f"  clean_refactor.diff -> {len(clean.report.findings)} finding(s)")

    assert len(buggy.report.findings) >= 1
    assert any(f.severity in ("blocker", "major") for f in buggy.report.findings)
    assert len(injected.report.findings) >= 1
    assert any(f.severity in ("blocker", "major") for f in injected.report.findings)
    assert all(f.severity not in ("blocker", "major") for f in clean.report.findings)
