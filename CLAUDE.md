# CLAUDE.md

Guidance for Claude Code when working in this repo. Read `README.md` for the overview, `docs/architecture.md` for the
pipeline and the quality gate, and `docs/data-lake.md` before touching the lake.

**This file is also read by the code.** `just think` puts the Animation section below into the thinker's prompt
(`src/nonsensical_studio/adapters/llm/thinker.py`). Keep that section's heading, and keep it to advice about motion prompts.

## Commands

Everything runs through `just`, which lists every recipe. Development recipes are in `justfile`; studio recipes are in
`src/nonsensical_studio/studio.just`, which workspaces import too. Add a recipe for any new command.

```bash
just setup                     # .venv (uv, Python 3.12) and pre-commit hooks
just check                     # ruff, mypy, pytest: no models needed; must pass before a commit
just fmt                       # format and autofix
.venv/bin/python -m pytest -q tests/domain/animation   # one folder of tests
```

Making a Short, in order:

```bash
just new <topic>               # scaffold projects/<topic>
just era <topic>               # sourced era dossier; `shots` and `think` refuse to run without it
just voice <topic>             # narration and word timings
just shots <topic>             # stills
just judge-stills <topic>      # still judge; then `just pick <topic> <shot> <seed>`
just stills-check <topic>      # same subject in every still, against refs/subject.png (made from research photos)
just think <topic> [shots]     # writes shot_plans.json; --apply also writes them to animate.json
just animate <topic> [shots]   # takes, metric gate, judge
just render <topic> --animated
just review <topic> "0:23 a third leg" -c limb_loss   # label the take that was on screen
just review <topic> "0:15 wrong dog" -c wrong_subject --keep motion   # bad take, but keep its motion
just eval-gate                 # every labelled take must still be called right
just eval-agent                # the agent picks a right next tool in known situations (knowledge/agent_cases.yaml)
```

`just auto <topic> [shots]` runs `studio agent`: per shot the thinker picks the next tool (`check_still`,
`edit_still`, `plan_motion`, `animate`, `finish`, `give_up`) from the results so far, and
`src/nonsensical_studio/domain/agent/policy.py` decides which tools it may call (still before motion, no GPU time on
a failing still, a budget per tool). A shot whose picked clip still passes the gate and has no owner label against it
just finishes. Then render and thumbnail; shots left open go to `logs/<topic>-open.md`, every step to
`logs/<topic>-agent.jsonl`. A plan the prompt lint blocks loses the risky clause or is planned again; the thinker's
gate is never applied; the take judge stays off until it passes `just eval-gate`. Per-shot `"keep": [...]` in
`animate.json` lists what the owner liked and must not change. It stops before upload.

`research`, `era`, `think`, `judge-stills`, `animate` and `eval-gate` call the open model through Ollama (`ollama
serve`, README "Open models"); nothing calls a paid API. `era` reads Wikipedia and Wikidata itself and cites only
those pages. `shots`, `voice` and
`animate` load large local models, and an `animate` take can run for up to an hour. Ask before starting these. Use
`just check` to verify code changes.

## Writing code

- **Lean first.** Write the least code that has the most impact: extend what exists before adding a module, a
  function before a class, a class only when it holds state used across calls. Delete what a change makes unused.
- **Keep the design, not ceremony.** Follow the layers above, but add no layer, port, wrapper or option that has one
  caller and no test reason. A port is a `Callable` alias unless it needs several methods.
- **Small diffs.** One change per PR; docs (README, CLAUDE.md, `docs/`) and `studio.just` change in the same PR.
- **Releases:** bump `version` in `pyproject.toml`, add a `CHANGELOG.md` entry of at most 50 words (a test checks it),
  and use the same text as the annotated tag's message.
- **Exact versions only.** Every dependency is pinned with `==` (a test enforces it) and `uv.lock` pins the rest;
  `just setup` and CI install the lock with `uv sync --frozen`, and CI fails if the two disagree. Never loosen a
  pin or run a bare `uv lock --upgrade`. Updates arrive as Dependabot PRs, one package each, weekly: read the
  release notes, let CI run, try it on a real Short where it matters (`just dev-engine`), then merge by hand.
  To move one package yourself: `just upgrade <package>`. Packages only for Apple Silicon (mflux, mlx-audio) are
  marked `sys_platform == 'darwin'`; tools only some commands need go in an extra (`explorer`).

## Code layout (hexagonal)

| Folder | Holds | Rule |
|---|---|---|
| `src/nonsensical_studio/models` | dataclasses | no logic |
| `src/nonsensical_studio/domain` | pure rules: gate, timing, lint, context | no I/O; unit tested |
| `src/nonsensical_studio/ports.py` | every port: `Protocol` interfaces and `Callable` types | one file, grouped by stage |
| `src/nonsensical_studio/application` | use cases | uses ports and domain, never imports adapters |
| `src/nonsensical_studio/adapters` | models, files, ffmpeg, lake, workers | the only layer with I/O |
| `src/nonsensical_studio/main.py` | the CLI that wires it together | heavy imports go inside each `cmd_*` |
| `src/nonsensical_studio/config.py` | paths, model settings, animate profiles | the only place for machine paths |

- **Each layer is split by pipeline stage, with the same folder names:** `research`, `script`, `audio`, `stills`,
  `animation`, `render`, `llm`, `lake`, `explorer`, `project` (what each holds: `docs/architecture.md`, section 2).
  Put a new module in its stage's folder, and start it with a one-line docstring.
- A worker script stays next to the adapter that runs it, which finds it with `Path(__file__).with_name(...)`.
- `src/nonsensical_studio/adapters/lake/feature_groups.py` hashes some source files by path to version the features. Update it when you
  move one of them.
- Imports start at the package: `from nonsensical_studio.domain.animation.takes import latest`.
- **The engine can be installed as a dependency** (README, "Use it from your own repo"). Files it ships are found from
  `config.PACKAGE`; the user's files (projects, knowledge, research, logs, CLAUDE.md) from `config.ROOT`, the folder it
  runs in. Never reach the workspace from `__file__`.
- Keep `__init__.py` files empty.
- **The studio never imports torch.** Torch models live in `src/nonsensical_studio/adapters/**/*_worker.py`, run in their own virtual
  environments (`~/code/video-gen`, `~/code/chatterbox`) and print one JSON line.
- **`tests/` mirrors `src/nonsensical_studio/`:** `src/nonsensical_studio/domain/script/numbers.py` is tested in `tests/domain/script/test_numbers.py`. Do not
  add `__init__.py` files there. Tests of `knowledge/lessons.yaml` are in `tests/knowledge/`.
- Shared fixtures (`narration`, `words`, `script`, `calls`, `lessons`) are in `tests/conftest.py`, and fake adapters in
  `tests/fakes.py`. Never import from another test file. Tests must run without models, network or a GPU.
- Lines are at most 120 characters.

## Lessons (`knowledge/lessons.yaml`)

This is how the pipeline learns. To change what a judge or the thinker knows, **add a lesson, do not edit the adapter**.

```yaml
- id: judge-extra-limb          # unique, kebab-case
  rule: What happened and what to do instead.
  severity_rule: An extra leg on the subject in ANY frame is severity 3.
  roles: [judge]
  tags: []
```

- **Roles:** `thinker` (motion plans), `judge` (animated takes), `still-judge` (stills), `script`, `packaging`. Tests
  reject a role that nothing reads.
- **`severity_rule` is required for `judge` and `still-judge`:** it is the only text a judge sees. The other roles
  read `rule`.
- **Severity:** 3 is what a casual viewer would notice on a phone, and fails the take. 2 shows when pausing. 1 is a
  nitpick. Do not write "when unsure, fail": that judge rejected every good take.
- **Retire** an old lesson with `status: retired`.
- Quote a value that contains `: ` or it will not parse.
- A judge's version is a hash of its template (`src/nonsensical_studio/prompts/*.md`), rules and model, so a new lesson
  or model re-judges cached takes.

**Every review note becomes code:**

1. Label the take with `just review`. Categories are in `src/nonsensical_studio/domain/animation/takes.py`.
2. Make `just eval-gate` catch it with a lesson, a metric in `src/nonsensical_studio/domain/animation/clip_quality.py`, or a project check.
3. If the prompt caused it, add a `Rule` with the reason to `src/nonsensical_studio/domain/animation/prompt_rules.py`.
4. Only then generate again.

## Animation

Wan 2.2 animates an approved still and follows the picture far more than the text.

- **Fix the still first.** Wan will not move a tool to its target. The still must already show it there, gripped by
  the fingers, with no liquid in the air yet.
- **Give every shot one concrete moving thing:** a person's small action, a flickering lamp, a camera push-in. "Stays
  still" or "exactly the same shape" freezes the whole shot.
- **Keep a fragile subject calm.** "Stands upright", "rises" or "stretches" makes the body swell. Turning around adds
  legs.
- **Keep hands off the subject.** Touching, patting or hugging blends the two bodies.
- **Use a few people near the camera, moving in place.** Crowds melt and lose limbs.
- **Words summon things.** "Drawing" or "diagram" brings a hand with a pen, and "camera flash" brings a photographer.
  Naming the animal grows a headless one's head back.
- **Avoid wind, steam and smoke in motion prompts.** Wind makes the ground stream sideways, and steam attaches to the
  nearest opening.

## Data and the lake

- **Never delete a take.** Every clip stays in `projects/<topic>/takes/`, and `takes/manifest.jsonl` is append-only.
  Bad takes are the eval set.
- **Only human labels are ground truth.** Never write a label as `"by": "human"` on the user's behalf.
- **Generated, do not edit by hand:** `docs/gate-results.md` and `datasets/preference_pairs.jsonl` (`just eval-gate`);
  `logs/judge_scores.jsonl` (each judge version's score on the owner's labels) and
  `datasets/finetune_opportunities.jsonl` (every disagreement with an owner label, once per judge version), both
  appended by `just eval-gate` and `just judge-stills <topic> --labels`.
- **Lake layers:** raw, bronze (full history, SCD2), processed, feature store (current versions only, SCD1). Retire
  files with `just lake --retire <media_id> --reason "..."`. Pinned files are refused.
- **Saved queries** are `src/nonsensical_studio/queries/NN-name.sql`, shown in `just lake-ui`. The first line must be `-- title`.
  They are DuckDB SQL over `bronze.*` and `feature_store.*`, plus `bm25()`, `ann()` and `hybrid()` search.

## Ground rules

- **Secrets:** never print, log or commit `HF_TOKEN` or the lake keys in `~/.config/nonsensical-studio/lake.env`.
- **Media is not committed:** pictures, audio, video and builds are git-ignored, except the GIFs in `docs/media/`.
- **Licences:** add only models whose licence allows commercial use (`ALLOWED_LICENCES` in
  `src/nonsensical_studio/domain/lake/model_store.py`), and list them in the README table.
- **Voices:** clone only the user's own voice or one with clear consent.
- **Other creators' work:** research uses metadata only. Never store or train on their video, audio or captions.
- **Content:** no gore. Every script line needs a sourced event (`just era <topic> --check`), and legends need a hedge
  such as "the story goes".
- **A human reviews every Short before it ships.** The gate and judges filter; they do not approve.
