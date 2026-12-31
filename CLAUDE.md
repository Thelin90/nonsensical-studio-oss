# CLAUDE.md

Guidance for Claude Code in this repo. Read `README.md`, then `docs/architecture.md` (pipeline, agent, gate) and
`docs/data-lake.md` before touching the lake.

**The code reads this file.** `just think` and the agent put the Animation section into the thinker's prompt
(`src/nonsensical_studio/adapters/llm/thinker.py`). Keep its heading and keep it to motion-prompt advice.

## Writing

Write docs, READMEs and PR text in the owner's own voice, as in their other repos. First person ("In this repo I
show how", "we choose X over Y because"), Title Case headings (`# Pre Requisites`, `# Setup`), one short lead line and
one command per bash block, `*` bullets, backticks around tool names, a `NOTE!` line for gotchas. Use full stops and
commas, with no colons, semicolons or dashes in prose. Say what actually happens, with numbers, and no slogans. Keep
it compressed, tables only for real tabular data. Comments, prompts and lessons stay short and precise.
Diagrams are hand-drawn PNGs from `docs/media/diagrams/*.mmd`, rendered with `just diagrams`; each doc opens with one
high-level drawing.
Code, comments, tests, prompts and docs stay generic; project specifics live in the user's repo.

## Commands

`just` lists every recipe: development ones in `justfile`, studio ones in `src/nonsensical_studio/studio.just` (also
imported by workspaces). Add a recipe for each new command.

```bash
just setup                     # .venv (uv, Python 3.12) and pre-commit hooks
just up / just down            # Docker Desktop: lake S3 store and lake explorer (tools/docker/); state on the host
just up-k8s / just down-k8s    # the same as a Helm release on Docker Desktop's Kubernetes (tools/k8s/helm/)
just check                     # ruff, mypy, pytest on fakes: must pass before a commit
just fmt                       # format and autofix
.venv/bin/python -m pytest -q tests/domain/animation   # one folder of tests
```

Making a Short:

```bash
just new <topic> [--write]     # scaffold projects/<topic>; --write: the research agent writes script and pack
just era <topic>               # sourced era dossier; shots and think need it
just voice <topic>             # narration and word timings
just shots <topic>             # stills
just auto <topic> [shots]      # the agent runs each shot, then render and thumbnail
just review <topic> "0:23 a third leg" -c limb_loss                   # label the take on screen
just review <topic> "0:15 wrong animal" -c wrong_subject --keep motion   # keep its good part
just make <topic> --mode video # voice, stills, agent, render, thumbnail; fresh work is skipped
just machine --once            # one step for the oldest open topic (docs/architecture.md, "The machine")
just review-queue              # Shorts awaiting review -> logs/review-queue.md
just approve <topic>           # publish on the next machine step
just reject <topic> "0:23 a third leg" -c limb_loss   # label the take; back to produced, the agent redoes it
just eval-gate                 # every labelled take is still called right
just eval-agent                # the agent picks a right tool in known cases (knowledge/agent_cases.yaml)
```

Single steps: `judge-stills`, `pick`, `stills-check`, `think`, `animate`, `render --animated`.

**The agent** (`just auto` → `studio agent`): per shot the thinker picks the next tool (`check_still`, `edit_still`,
`plan_motion`, `animate`, `finish`, `give_up`) from the results so far. `domain/agent/policy.py` decides which tools
are allowed: still first, GPU time only on a passing still, a budget per tool. `check_still` asks yes/no questions per
trait in `refs/subject.yaml`, trusting those the reference answers right. Per-shot `"keep": [...]` in `animate.json`
lists what the owner liked. Steps go to `machine.db` (`just trajectory <topic>`), open shots to
`logs/<topic>-open.md`. It stops before upload. Heavy models start once they fit in memory (`config.MODEL_MEMORY`).

**Models:** `research`, `era`, `think`, the judges and the agent use the open model in Ollama (README "Ollama").
`shots`, `voice`, `edit` and `animate` load large local models (an `animate` take runs up to an hour): ask before
starting them. Verify code with `just check`.

## Writing code

- **Lean first:** the least code with the most impact. Extend before adding; a function before a class; delete what a
  change makes unused.
- **Add one, remove three, in every PR:** for each line added to `src/`, compact three elsewhere (dead code,
  duplication, a simpler form). The PR template asks for `git diff --shortstat origin/main -- src/`; tests and docs
  are counted apart.
- **Design, minus ceremony:** follow the layers; add a layer, port or option only with a second caller or a test
  reason. A port is a `Callable` alias unless it needs several methods.
- **Small diffs:** one change per PR, with its docs and `studio.just`.
- **Releases:** one release per about 10 merged commits, from a green `main`; a fix the studio needs now ships as a
  patch release at once. Semantic versions: patch for fixes, minor for features, major for breaking changes. Bump
  `version` in `pyproject.toml`, add a `CHANGELOG.md` entry of at most 50 words (tested) covering the whole batch, and
  use the same text as the annotated tag message.
- **Exact versions:** every dependency pinned with `==`, `uv.lock` pins the rest, setup and CI run `uv sync --frozen`.
  Updates come as weekly Dependabot PRs, one package each: read the notes, let CI run, try a real Short where it
  matters (`just dev-engine`), merge by hand. Move one package with `just upgrade <package>`. Apple-only packages are
  marked `sys_platform == 'darwin'`; optional tools go in an extra (`explorer`).
- **Inference** (in workers; reasons in `docs/inference.md`):
  - Any hardware: take `DEVICE`, `HALF`, `loader()` and `free()` from `adapters/project/torch_runtime.py` (NVIDIA
    GPU, then Apple GPU, then CPU; `STUDIO_DEVICE`, `STUDIO_BATCH`, `STUDIO_LOADER_WORKERS`, `STUDIO_THREADS`
    override). Name no device in a worker.
  - `model.eval()` and `torch.inference_mode()` around every forward.
  - Load the model once per process; repeat callers use a `--serve` mode.
  - Many items (batch inference, training): a `Dataset` + `DataLoader`, batched, input order kept. Measure
    `num_workers`: on macOS each loader process re-imports the worker. Single-input workers stay plain.
  - The lowest precision that keeps outputs equal (`HALF`), checked against fp32.
  - SDPA attention (`attn_implementation="sdpa"`).
  - Move results to the CPU once per batch: no `.item()` or `.cpu()` inside the loop.
  - Free GPU memory between heavy stages (`free()`).
  - A fixed seed for anything sampled.
  - Time the old and new worker on real inputs and compare outputs; put both in the PR.

## Code layout (hexagonal)

| Folder | Holds | Rule |
|---|---|---|
| `src/nonsensical_studio/models` | dataclasses | data only |
| `src/nonsensical_studio/domain` | pure rules: gate, policy, timing, lint, context | pure, unit tested |
| `src/nonsensical_studio/ports.py` | every port: `Protocol`s and `Callable` types | one file, grouped by stage |
| `src/nonsensical_studio/application` | use cases | ports and domain only |
| `src/nonsensical_studio/adapters` | models, files, ffmpeg, lake, workers | all I/O lives here |
| `src/nonsensical_studio/main.py` | the CLI that wires it together | heavy imports inside each `cmd_*` |
| `src/nonsensical_studio/config.py` | paths, model settings, animate profiles | the one place for machine paths |

- **Stage folders, the same in every layer:** `research`, `script`, `audio`, `stills`, `animation`, `render`, `llm`,
  `agent`, `machine`, `publish`, `lake`, `explorer`, `project` (architecture §2). A new module goes in its stage
  folder and starts with a one-line docstring.
- A worker script sits next to its adapter, which finds it with `Path(__file__).with_name(...)`.
- `adapters/lake/feature_groups.py` hashes some source files by path: update it when you move one.
- Imports start at the package: `from nonsensical_studio.domain.animation.takes import latest`.
- **Installed as a dependency** (README, "Use it from your own repo"): shipped files come from `config.PACKAGE`, the
  user's files (projects, knowledge, research, logs, CLAUDE.md) from `config.ROOT`.
- `__init__.py` files stay empty.
- **Torch lives in workers:** `adapters/**/*_worker.py` run in their own virtual environments (`~/code/video-gen`,
  `~/code/chatterbox`) and print one JSON line.
- **`tests/` mirrors `src/nonsensical_studio/`** (`domain/script/numbers.py` → `tests/domain/script/test_numbers.py`),
  with no `__init__.py`. Fixtures live in `tests/conftest.py`, fakes in `tests/fakes.py`; each test file stands alone.
  Tests run offline, model-free and GPU-free.
- Lines are at most 120 characters.

## Lessons (`knowledge/lessons.yaml`)

The pipeline learns here. To change what a judge or the thinker knows, add a lesson.

```yaml
- id: judge-extra-limb          # unique, kebab-case
  rule: What happened and what to do instead.
  severity_rule: An extra leg on the subject in ANY frame is severity 3.
  roles: [judge]
  tags: []
```

- **Roles:** `thinker`, `judge` (takes), `still-judge`, `script`, `packaging`. Tests check that something reads each.
- **`severity_rule`** is required for `judge` and `still-judge`: it is the text a judge sees. Other roles read `rule`.
- **Severity:** 3 = a casual viewer notices it on a phone (fails the take), 2 = visible when paused, 1 = nitpick. Ask
  for severity, since "when unsure, fail" rejected every good take.
- **Retire** a lesson with `status: retired`. Quote any value containing `: `.
- A judge's version hashes its template (`prompts/*.md`), rules and model, so a new lesson re-judges cached takes.

**Every review note becomes code:**

1. Label the take with `just review` (categories in `domain/animation/takes.py`).
2. Make `just eval-gate` catch it: a lesson, a metric in `domain/animation/clip_quality.py`, or a project check.
3. If the prompt caused it, add a `Rule` with its reason to `domain/animation/prompt_rules.py`.
4. Then generate again.

## Animation

Wan 2.2 animates an approved still and follows the picture far more than the text.

- **Fix the still first.** Show a tool already at its target, gripped by the fingers, with the liquid still inside.
- **Give every shot one concrete moving thing:** a person's small action, a flickering lamp, a camera push-in.
- **Keep a fragile subject calm:** small motions such as a weight shift or ruffling feathers. Rising and stretching
  swell the body; turning around adds legs.
- **Keep hands apart from the subject:** touching blends the two bodies.
- **Use a few people near the camera, moving in place:** crowds melt.
- **Choose words carefully:** "drawing" brings a hand with a pen, "camera flash" a photographer, and naming a
  missing body part grows it back.
- **Use concrete actions instead of wind, steam or smoke:** wind streams the ground sideways and steam attaches to
  the nearest opening.

## Data and the lake

- **Keep every take:** clips stay in `projects/<topic>/takes/` and `takes/manifest.jsonl` is append-only. Bad takes
  are the eval set.
- **Human labels are the ground truth:** write `"by": "human"` only for the user's own labels.
- **Generated files** (rewritten by their command): `docs/gate-results.md` and `datasets/preference_pairs.jsonl`
  (`just eval-gate`); `logs/judge_scores.jsonl` and `datasets/finetune_opportunities.jsonl` (appended by
  `just eval-gate` and `just judge-stills <topic> --labels`).
- **Lake layers:** raw and processed files (non-tabular), bronze tables (full history, SCD2) and silver, the
  feature store (current versions, SCD1). Retire files
  with `just lake --retire <media_id> --reason "..."`; pinned files stay.
- **Data contracts:** give each new file format a Pandera schema in `models/<stage>/contracts.py` and read or write it
  through `adapters/project/contract_files.py`; optional fields stay `nullable` so older files load.
- **Saved queries:** defaults in `tools/queries/default/queries.sql`, each opened by `-- name: <id>` and `-- <title>`;
  `just lake` loads them into `bronze.brz_query` (SCD2) and the explorer lists the current versions. A workspace adds
  its own in `knowledge/queries.sql`. DuckDB SQL over `bronze.*` and `feature_store.*` plus `bm25()`, `ann()`, `hybrid()`.

## Ground rules

- **Design goal:** anyone runs it on any topic and it runs on its own until the Short is good enough, better every
  run (`docs/architecture.md` Design Goal). Build each fix as an agent step for every project, calibrated in the run.
- **Secrets:** keep `HF_TOKEN` and the lake keys (`~/.config/nonsensical-studio/lake.env`) out of output, logs and git.
- **Media:** pictures, audio, video and builds are git-ignored, except the GIFs in `docs/media/`. Redraw
  `pipeline.gif` with `python docs/media/make_pipeline_gif.py <project>` when the harness changes.
- **Licences:** commercial-safe models only (`ALLOWED_LICENCES` in `domain/lake/model_store.py`), listed in the README.
- **Voices:** the user's own voice, or one with clear consent.
- **Other creators' work:** metadata only for research.
- **Content:** gore-free. Every script line has a sourced event (`just era <topic> --check`); legends carry a hedge
  such as "the story goes".
- **A human reviews every Short before it ships.** The gate, judges and agent filter; the human approves.
