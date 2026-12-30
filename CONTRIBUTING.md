# Contributing

![From issue to merge](docs/media/diagrams/pr-flow.png)

Thanks for helping out! This is the open-source engine of Nonsensical Studio, and issues and pull requests are very
welcome. For anything bigger than a small fix, please open an issue first and say what you want to change and why.

Everything here is public under the MIT licence, and so is your contribution once you open a pull request. Please
only add models, fonts and data with commercial-safe licences (Apache 2.0, MIT, BSD, OFL), and never other people's
videos, photos or voices, tokens, keys or personal data.

# Branches

`main` is protected, so work on a branch named `<type>/<short-topic>`, for example `fix/judge-json-repair`. The types
are `feat`, `fix`, `docs`, `refactor`, `test`, `ci` and `chore`, with one topic per branch.

Rebase on `main` to stay up to date

```bash
git fetch origin && git rebase origin/main
```

```bash
git push --force-with-lease
```

Only maintainers make version tags, and they are never moved or deleted.

# Pull Requests

Run the checks locally before you push

```bash
just check
```

* Add or update tests for any rule in `domain/`. The code rules are in `CLAUDE.md`.
* Two checks must be green, **up to date with main** and **check**.
* A code owner approves, and a maintainer squashes and merges.

Commit messages are one short sentence in the imperative, for example
`Judge: repair a missing JSON comma instead of failing the eval`, with the reason in the body if it is not obvious.

# Security

Please do not open a public issue. Use **Security → Report a vulnerability** on GitHub (see `SECURITY.md`).
