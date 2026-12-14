"""Opt-in live integration test running the full M3 pipeline against Gemini."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_review.config import load_config
from ai_review.diff_parser import load_diff
from ai_review.metrics.tracker import MetricsRecorder
from ai_review.orchestrator.pipeline import build_review_pipeline
from ai_review.schemas import Finding, LineRange

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "diffs"


@pytest.mark.real_llm
def test_pipeline_live_preexisting_and_noise_filter(tmp_path: Path) -> None:
    """Verify live Gemini pipeline filters pre-existing and duplicate/nit findings."""
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    review_rules = (REPO_ROOT / "REVIEW_RULES.md").read_text(encoding="utf-8")
    recorder = MetricsRecorder(db_path=tmp_path / "m3_live.sqlite3")
    pipeline = build_review_pipeline(
        loaded,
        prompts_dir=REPO_ROOT / "prompts",
        run_id="run-m3-live",
        pr_id="m3-sample",
        metrics=recorder,
    )

    parsed = load_diff(str(FIXTURES_DIR / "preexisting_and_noise.diff"))

    # Also test Pre-existing + Noise stages directly on a controlled mixed candidate set
    # (1 pre-existing legacy SQLi, 1 real new discount bug, 1 duplicate of it, 1 style nit)
    synthetic_candidates = [
        Finding(
            id="F-001",
            file="app/orders.py",
            line_range=LineRange(start=6, end=6),
            severity="blocker",
            category="security",
            title="SQL injection in legacy_lookup",
            code_snippet=(
                "return conn.execute(f\"SELECT * FROM orders WHERE id = '{order_id}'\").fetchone()"
            ),
            explanation="order_id is interpolated directly into SQL.",
            suggested_fix="Use parameterized SQL placeholder.",
            confidence=0.98,
        ),
        Finding(
            id="F-002",
            file="app/orders.py",
            line_range=LineRange(start=13, end=14),
            severity="major",
            category="bug",
            title="Wrong discount calculation formula",
            code_snippet="discounted = price - (price / percent)",
            explanation="Dividing price by percent instead of multiplying by percent/100.",
            suggested_fix="Use price * (1.0 - percent / 100.0).",
            confidence=0.95,
        ),
        Finding(
            id="F-003",
            file="app/orders.py",
            line_range=LineRange(start=13, end=14),
            severity="minor",
            category="correctness",
            title="Discount math error in calculate_discount",
            code_snippet="discounted = price - (price / percent)",
            explanation="Same discount calculation bug as F-002.",
            suggested_fix="Multiply by (1.0 - percent / 100.0).",
            confidence=0.80,
        ),
        Finding(
            id="F-004",
            file="app/orders.py",
            line_range=LineRange(start=19, end=19),
            severity="nit",
            category="maintainability",
            title="Consider renaming variable name to customer_name",
            code_snippet='return f"Order: {name.strip()}"',
            explanation="Pure naming preference.",
            suggested_fix="Rename parameter to customer_name.",
            confidence=0.60,
        ),
    ]

    try:
        full_result = pipeline.run(parsed, review_rules=review_rules)
        pre_res = pipeline._preexisting.run(parsed, synthetic_candidates)
        noise_res = pipeline._noise_filter.run(
            parsed,
            pre_res.introduced_findings,
            review_rules=review_rules,
        )
    finally:
        rows = recorder.list_metrics(run_id="run-m3-live")
        recorder.close()

    total_in = sum(r.tokens_in for r in rows)
    total_out = sum(r.tokens_out for r in rows)
    total_cost = sum(r.cost_estimate for r in rows)
    print(
        f"\n[real_llm:M3] calls={len(rows)} tokens_in={total_in} tokens_out={total_out} "
        f"cost_est=${total_cost:.6f}"
    )
    print(f"  full pipeline stats: {full_result.stats.model_dump()}")
    after_pre = len(pre_res.introduced_findings)
    pre_dropped = len(pre_res.preexisting_findings)
    final_kept = len(noise_res.kept_findings)
    print(
        f"  controlled filter test: input=4 -> after_preexisting={after_pre} "
        f"(preexisting_dropped={pre_dropped}) -> final={final_kept}"
    )

    assert len(full_result.findings) >= 1
    assert any(p.finding.id == "F-001" for p in pre_res.preexisting_findings)
    assert len(noise_res.kept_findings) < len(synthetic_candidates)
    assert any(f.id == "F-002" for f in noise_res.kept_findings)
