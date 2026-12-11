# Review Rules (Sample Template)

> This is a sample `REVIEW_RULES.md` for testing AI Review Agent (see `spec/03-rules-and-risk.md`).
> Target repositories should maintain their own `REVIEW_RULES.md`.

## Sensitive Paths
- `auth/`, `security/`, `payments/`, `migrations/`
- `.github/workflows/`, `docker/`, `infra/`
- `pyproject.toml`, `package.json`, lockfiles

## Common Defect Patterns to Flag
- SQL, shell, or template injection from untrusted input
- Hard-coded credentials, tokens, or secrets
- Swallowed exceptions or silent error fallbacks that hide failures
- Incorrect boundary conditions, off-by-one errors, or missing null/empty checks on external input
- Mutable default arguments or unintended shared state in Python

## Ignore / Noise
- Pure formatting or import-ordering issues (handled by `ruff` / linters)
- Minor naming preferences that do not affect clarity or correctness
