set positional-arguments
set shell := ["bash", "-o", "pipefail", "-c"]
# Nonsensical Studio: every command runs through here. `just` lists them.

set dotenv-load := false

import 'src/nonsensical_studio/studio.just'  # voice, shots, animate, render, lake, research...

default:
    @just --list

# ---- setup & checks -------------------------------------------------------

# create the environment from uv.lock (exact versions) and install git hooks
setup:
    uv sync --frozen --extra dev --extra explorer
    .venv/bin/pre-commit install

# move one package to a new version on purpose: `just upgrade numpy`, then `just check` and a PR
upgrade package:
    uv lock --upgrade-package {{package}}
    uv sync --frozen --extra dev --extra explorer

test:
    {{py}} -m pytest -q

lint:
    .venv/bin/ruff check src tests

fmt:
    .venv/bin/ruff format src tests
    .venv/bin/ruff check --fix src tests

typecheck:
    .venv/bin/mypy src

# lint + types + tests
check: lint typecheck test

# render docs/media/diagrams/*.mmd to hand-drawn PNGs
diagrams:
    for f in docs/media/diagrams/*.mmd; do npx -y @mermaid-js/mermaid-cli@12.2.0 -q -i "$f" -o "${f%.mmd}.png" -c docs/media/diagrams/style.json -s 2 -b white; done
