set positional-arguments
set shell := ["bash", "-o", "pipefail", "-c"]
# Nonsensical Studio: every command runs through here. `just` lists them.

set dotenv-load := false

import 'src/nonsensical_studio/studio.just'  # voice, shots, animate, render, lake, research...

default:
    @just --list

# ---- setup & checks -------------------------------------------------------

# create the environment and install git hooks
setup:
    uv venv --python 3.12 .venv
    uv pip install --python {{py}} -e ".[dev]"
    .venv/bin/pre-commit install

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
