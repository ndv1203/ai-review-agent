# AI Review Agent

Spec-driven multi-agent AI code review system. Specifications live in `spec/` and agent guidelines start at `AGENTS.md`.

## Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)

## Setup

```bash
uv sync
```

## Usage (M0)

Parse and inspect a unified diff from a file or a git reference:

```bash
uv run ai-review review --diff path/to/changes.diff
uv run ai-review review --diff HEAD~1..HEAD
uv run ai-review review --diff HEAD~1..HEAD --json
```

## Development checks

```bash
uv run pytest
uv run ruff check .
```
