# Contributing

![From issue to merge](docs/media/diagrams/pr-flow.png)

Thanks for helping. This is the open-source engine of Nonsensical Studio: a video pipeline that plans, paints,
animates and judges its own takes, on open models. Issues and pull requests are welcome.

## Before you start
- For anything bigger than a small fix, open an issue first and say what you want to change and why.
- Everything in this repo is public under the MIT licence. By opening a pull request you agree that your
  contribution is released under it.
- Only add models, fonts and data with commercial-safe licences (Apache 2.0, MIT, BSD, OFL). Never add other people's
  videos, photos or voices, and never commit tokens, keys or personal data.

## Branches
- `main` is protected: nobody pushes to it directly, and it is never force-pushed or deleted.
- Work on a branch named `<type>/<short-topic>`, in lowercase with hyphens, for example `fix/judge-json-repair`:

  | Type | For |
  |---|---|
  | `feat/` | a new capability |
  | `fix/` | a bug fix |
  | `docs/` | documentation only |
  | `refactor/` | a code change that keeps behaviour |
  | `test/` | tests only |
  | `ci/` | workflows and tooling |
  | `chore/` | dependencies, housekeeping |

- One topic per branch and per pull request.
- Keep your branch up to date by **rebasing** on `main` (`git fetch origin && git rebase origin/main`, then
  `git push --force-with-lease` to your own branch). Don't merge `main` into your branch.
- Version tags (`v*`) are made by maintainers only, and are never moved or deleted.

## Pull requests
1. `just setup`, make your change, then `just check` (ruff, mypy, pytest) must pass locally.
2. Add or update tests for any rule in `domain/`; code rules and the layout are in `CLAUDE.md`.
3. Open the pull request against `main` and fill in the template.
4. Two checks run on every pull request and must be green:
   - **up to date with main**: your branch must contain the latest `main`; rebase if it turns red.
   - **check**: lint, format, types and tests, the same as `just check`.
5. A code owner (see `.github/CODEOWNERS`) must approve. New commits after an approval need a new approval.
6. A maintainer merges it with **squash and merge**, so each pull request becomes one commit on `main`.

## Commit messages
A short sentence in the imperative that says what changed and, if useful, why, for example
`Judge: repair a missing JSON comma instead of failing the eval`. Explain the reason in the body when it isn't
obvious.

## Reporting a security problem
Don't open a public issue. Use **Security → Report a vulnerability** on GitHub (see `SECURITY.md`).
