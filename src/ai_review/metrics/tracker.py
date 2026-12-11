"""SQLite-backed and log-emitting recorder for LLM call metrics."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from ai_review.config import ModelSpec
from ai_review.logging_utils import get_run_logger

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS llm_call_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    run_id TEXT NOT NULL,
    pr_id TEXT NOT NULL,
    role TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    cost_estimate REAL NOT NULL,
    latency_ms REAL NOT NULL,
    success INTEGER NOT NULL,
    error_type TEXT
)
"""


def estimate_cost_usd(spec: ModelSpec, tokens_in: int, tokens_out: int) -> float:
    """Calculate estimated USD cost from token counts and models.yaml pricing."""
    in_cost = (tokens_in / 1_000_000) * spec.input_cost_per_1m_usd
    out_cost = (tokens_out / 1_000_000) * spec.output_cost_per_1m_usd
    return round(in_cost + out_cost, 8)


class LLMCallMetric(BaseModel):
    """Structured metric record for a single LLM call."""

    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    run_id: str = Field(min_length=1)
    pr_id: str = Field(default="local", min_length=1)
    role: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    tokens_in: int = Field(ge=0)
    tokens_out: int = Field(ge=0)
    cost_estimate: float = Field(ge=0.0)
    latency_ms: float = Field(ge=0.0)
    success: bool = True
    error_type: str | None = None

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out


class MetricsRecorder:
    """Persists LLM call metrics in SQLite and emits structured trace logs."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._db_target = str(db_path)
        self._conn = sqlite3.connect(self._db_target)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(_CREATE_TABLE_SQL)
        self._conn.commit()
        self._records: list[LLMCallMetric] = []

    @property
    def records(self) -> list[LLMCallMetric]:
        return list(self._records)

    def record(self, metric: LLMCallMetric) -> None:
        """Persist one metric row and emit a structured log entry."""
        self._records.append(metric)
        self._conn.execute(
            """
            INSERT INTO llm_call_metrics (
                timestamp, run_id, pr_id, role, provider, model,
                tokens_in, tokens_out, cost_estimate, latency_ms,
                success, error_type
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                metric.timestamp,
                metric.run_id,
                metric.pr_id,
                metric.role,
                metric.provider,
                metric.model,
                metric.tokens_in,
                metric.tokens_out,
                metric.cost_estimate,
                metric.latency_ms,
                1 if metric.success else 0,
                metric.error_type,
            ),
        )
        self._conn.commit()

        logger = get_run_logger("ai_review.metrics", run_id=metric.run_id, pr_id=metric.pr_id)
        logger.info(
            "Recorded LLM call metrics",
            extra={
                "extra_fields": {
                    "provider": metric.provider,
                    "model": metric.model,
                    "role": metric.role,
                    "tokens_in": metric.tokens_in,
                    "tokens_out": metric.tokens_out,
                    "cost_estimate": metric.cost_estimate,
                    "latency_ms": metric.latency_ms,
                    "success": metric.success,
                    "error_type": metric.error_type,
                }
            },
        )

    def total_tokens_for_pr(self, pr_id: str) -> int:
        """Return cumulative tokens_in + tokens_out recorded for a given PR."""
        row = self._conn.execute(
            "SELECT COALESCE(SUM(tokens_in + tokens_out), 0) AS total "
            "FROM llm_call_metrics WHERE pr_id = ?",
            (pr_id,),
        ).fetchone()
        return int(row["total"]) if row is not None else 0

    def list_metrics(self, *, run_id: str | None = None) -> list[LLMCallMetric]:
        """Query persisted metric rows, optionally filtered by run_id."""
        if run_id is None:
            rows = self._conn.execute("SELECT * FROM llm_call_metrics ORDER BY id ASC").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM llm_call_metrics WHERE run_id = ? ORDER BY id ASC",
                (run_id,),
            ).fetchall()
        return [
            LLMCallMetric(
                timestamp=row["timestamp"],
                run_id=row["run_id"],
                pr_id=row["pr_id"],
                role=row["role"],
                provider=row["provider"],
                model=row["model"],
                tokens_in=row["tokens_in"],
                tokens_out=row["tokens_out"],
                cost_estimate=row["cost_estimate"],
                latency_ms=row["latency_ms"],
                success=bool(row["success"]),
                error_type=row["error_type"],
            )
            for row in rows
        ]

    def close(self) -> None:
        self._conn.close()
