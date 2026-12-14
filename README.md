# AI Review Agent

Spec-driven multi-agent AI code review system. Specifications live in `spec/` and agent guidelines start at `AGENTS.md`.

## Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)

## Setup

```bash
uv sync
```

## Usage (M0–M3)

Run the full review pipeline (`Finder -> Pre-existing checker -> Noise filter`) on a unified diff file or a git reference (requires `GEMINI_API_KEY` in `.env` or environment):

```bash
uv run ai-review review --diff tests/fixtures/diffs/sql_injection_bug.diff
uv run ai-review review --diff HEAD~1..HEAD --rules REVIEW_RULES.md
uv run ai-review review --diff HEAD~1..HEAD --json
```

Run Finder only or parse a diff offline without calling any LLM:

```bash
uv run ai-review review --diff HEAD~1..HEAD --finder-only
uv run ai-review review --diff HEAD~1..HEAD --parse-only
```

## Development checks

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
