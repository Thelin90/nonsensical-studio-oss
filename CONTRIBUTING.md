# Contributing

![From issue to merge](docs/media/diagrams/pr-flow.png)

Thanks for helping out! This is the open-source engine of Nonsensical Studio, a video pipeline that plans, paints,
animates and judges its own takes with open models. Issues and pull requests are very welcome.

# Before You Start

* For anything bigger than a small fix, please open an issue first and say what you want to change and why.
* Everything in this repo is public under the MIT licence. When you open a pull request you agree that your
  contribution is released under it.
* Only add models, fonts and data with commercial-safe licences (Apache 2.0, MIT, BSD, OFL). Please never add other
  people's videos, photos or voices, and never commit tokens, keys or personal data.

# Branches

`main` is protected. Nobody pushes to it directly, and it is never force-pushed or deleted.

Work on a branch named `<type>/<short-topic>`, lowercase with hyphens, for example `fix/judge-json-repair`. The types
we use:

* `feat/` a new capability
* `fix/` a bug fix
* `docs/` documentation only
* `refactor/` a code change that keeps the behaviour
* `test/` tests only
* `ci/` workflows and tooling
* `chore/` dependencies and housekeeping

Keep one topic per branch and per pull request.

To stay up to date, rebase on `main` instead of merging it into your branch:

```bash
git fetch origin && git rebase origin/main
```

```bash
git push --force-with-lease
```

Version tags (`v*`) are made by the maintainers only, and they are never moved or deleted.

# Pull Requests

Set up and make your change, then run the checks locally (ruff, mypy, pytest):

```bash
just setup
```

```bash
just check
```

* Add or update tests for any rule in `domain/`. The code rules and the layout are in `CLAUDE.md`.
* Open the pull request against `main` and fill in the template.
* Two checks must be green: **up to date with main** (rebase if it turns red) and **check** (the same as `just check`).
* A code owner (see `.github/CODEOWNERS`) must approve. New commits after an approval need a new approval.
* A maintainer merges with **squash and merge**, so each pull request becomes one commit on `main`.

# Commit Messages

A short sentence in the imperative that says what changed, and why if that helps, for example
`Judge: repair a missing JSON comma instead of failing the eval`. Put the reason in the body when it is not obvious.

# Reporting A Security Problem

Please do not open a public issue. Use **Security → Report a vulnerability** on GitHub (see `SECURITY.md`).
