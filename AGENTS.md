# AGENTS.md

This repository is planned before implementation. Read the documents in this order:

1. `docs/00-product-spec.md`
2. `docs/01-architecture.md`
3. `docs/02-plugin-packaging.md`
4. `docs/03-implementation-plan.md`
5. `docs/04-testing-and-acceptance.md`
6. `docs/05-security-and-privacy.md`

## Rules for coding agents

- Do not invent product requirements that contradict the latest user instruction.
- Treat the manual human decision as final.
- Never add a candidate to the anti-duplicate database automatically.
- Never treat click-to-copy at the anti-duplicate stage as navigation.
- Keep `skills/` portable and free of secrets.
- Run the task verification command before marking a task complete.
- Commit after each completed plan task.
- Do not skip tests because the application is local-only.
- Do not bundle model weights in Git.
- Keep the web server loopback-only by default.

## Current phase

Planning. Implementation starts at Phase 1, Task 1.1 after owner approval.