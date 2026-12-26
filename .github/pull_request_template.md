## What and why
<!-- What does this change, and why is it needed? Link the issue if there is one. -->

## How it was tested
<!-- `just check` passes. Anything else you ran (a Short, a judge eval)? -->

## Compaction
<!-- For every line added to src/, remove three. Paste `git diff --shortstat origin/main -- src/`. -->
`src/`: +X / -Y

## Checklist
- [ ] Branch is named `<type>/<short-topic>` and rebased on the latest `main`
- [ ] `just check` passes locally
- [ ] Tests added or updated for changed rules
- [ ] `src/` lines removed ≥ 3× lines added (dead code, duplication, simpler forms)
- [ ] Only commercial-safe licences; no tokens, keys, personal data or other people's media
