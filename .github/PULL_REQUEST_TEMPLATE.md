## Summary
<!-- What changed and why, in 2-3 sentences. -->

## Linked work
- Closes #
- Milestone: M?
- Decisions: D-0??  <!-- leave blank if none -->

## Changes
<!-- Short list of the main changes. -->
-

## Spec impact
- [ ] No spec change needed
- [ ] Spec updated (list files):
- [ ] Decision log in `spec/07-open-questions.md` updated

## Verification
<!-- Commands you ran and the real results. Do not write "tested" without evidence. -->
```
$ uv run pytest
$ uv run ruff check .
```

Acceptance criteria from `spec/06-roadmap.md` for this milestone:
- [ ] <criterion 1> — evidence:
- [ ] <criterion 2> — evidence:

## Real LLM calls
- [ ] None (mocks only)
- [ ] Yes. Provider/model: ____  Actual cost: ____  Run ID: ____

## Checklist
- [ ] Follows `spec/agent-rules/coding-standards.md`
- [ ] All LLM calls go through `LLMClient`
- [ ] Structured outputs validated with pydantic
- [ ] No API keys, `.env`, or secrets in code, logs, or fixtures
- [ ] Untrusted PR content is treated as data (if prompts or tools changed)
- [ ] Commit messages follow Conventional Commits

## Notes for the reviewer
<!-- Trade-offs, risks, open questions. -->
