# Nonsensical Studio

A local, open-model studio that turns a history topic into an animated, narrated and captioned YouTube Short. An
agent runs each shot: it checks the still, edits it, plans the motion, animates and gates, until the shot passes.
Every human review note becomes a label, a lesson and an eval case.

![The agent harness, step by step](docs/media/pipeline.gif)

## Example

The first 10 seconds of *Mike the Headless Chicken* (sound off in the GIF). Script, prompts and shot plans:
[`projects/mike-headless-chicken/`](projects/mike-headless-chicken).

<img src="docs/media/example-short.gif" width="240" alt="Example Short: Mike the Headless Chicken">

## How it works

1. **Research** (`just topics`): ranks topics by Wikipedia pageviews, Google Trends and outlier views.
2. **Era dossier** (`just era`): dated events, people, places, dress and myths, each citing a Wikipedia page.
3. **Script and voice:** your cloned voice (Chatterbox) with word timings (faster-whisper).
4. **Stills:** FLUX paints each shot; the still judge ranks the tries against the line and the era.
5. **Agent** (`just auto`): per shot, the thinker picks the next tool from the results so far:

   | Tool | What it does |
   |---|---|
   | `check_still` | still judge, plus yes/no trait questions against `refs/subject.png` |
   | `edit_still` | Qwen-Image-Edit with the reference and the keep-list |
   | `plan_motion` | a motion prompt and its checks |
   | `animate` | Wan 2.2 takes through the metric gate: motion, shape, identity, drift, regrowth |
   | `finish`, `give_up` | done, or listed in `logs/<topic>-open.md` |

   Code sets the allowed tools and a budget per shot ([the agent](docs/architecture.md#the-agent)).
6. **Render:** timeline, crossfades, captions and music (ACE-Step) at -14 LUFS.
7. **Human review:** `just review <topic> "0:23 a third leg" -c limb_loss` labels the take, and
   `--keep motion` keeps its good part. `just eval-gate` and `just eval-agent` then score the gate and the agent on
   every label and case.

Every take, verdict and label stays in `takes/manifest.jsonl` as eval and preference data. The data lake
(`just lake`, `just lake-ui`) versions takes, prompts and lessons.

```mermaid
flowchart LR
    R["Research"] --> E["Era dossier"] --> S["Script + voice"] --> F["Stills<br/>FLUX"]
    F --> AG
    subgraph AG["Agent per shot"]
        T["Thinker<br/>picks a tool"] --> P[["Policy<br/>tools, budgets"]] --> TO["check · edit · plan · animate + gate"]
        TO -->|result| T
    end
    AG --> X["Render"] --> H{{"Human review"}}
    H -->|labels, lessons, cases| EV["eval-gate · eval-agent"] -.-> AG
```

## Architecture

### The system

Everything runs on one Mac. One CLI runs the small models itself, sends the heavy models to worker scripts in
their own virtual environments, and asks the open model in Ollama for plans, verdicts and next steps.

```mermaid
flowchart LR
    U(["You: just auto / just ..."]) --> CLI["nonsensical-studio CLI<br/>main.py"]
    subgraph AG["Agent loop per shot (just auto)"]
        TH["Thinker = agent<br/>picks the next tool"] --> PO[["Policy in code<br/>allowed tools, budgets"]]
        PO --> TO["Tools: check / edit still,<br/>plan motion, animate + gate"]
        TO -->|result| TH
    end
    CLI --> AG
    TO -->|subprocess, one JSON line back| W["Worker venvs<br/>FLUX, Qwen-Image-Edit, Wan 2.2,<br/>Chatterbox, OWLv2 + SAM 2 + DINOv2 + CLIP"]
    TH -->|HTTP, JSON Schema answers| O["LLM server<br/>Ollama on the Mac, vLLM when hosted<br/>Qwen3-VL"]
    CLI -->|HTTP| WEB["Wikipedia, Wikidata,<br/>Google Trends, yt-dlp"]
    CLI <--> P[("projects/topic/<br/>script, stills, takes, renders,<br/>refs/subject.png")]
    CLI <--> K[("knowledge/<br/>lessons, agent cases")]
    P --> EV["Evals: eval-gate, eval-agent,<br/>judge-stills --labels"]
    K --> EV
    EV -->|scores per version| LG[("logs/, docs/gate-results.md")]
    CLI --> L[("Data lake<br/>Delta + Lance on S3 API")]
    L --> X["Explorer<br/>just lake-ui"]
    CLI --> H{{"Human review<br/>before anything ships"}}
    H -->|labels| P
```

### The code

Hexagonal: rules are pure functions, and everything that touches a model, a file or the network sits behind a port,
so tests run on fakes. Each layer uses the same stage folders (`research`, `script`, `audio`, `stills`,
`animation`, `render`, `llm`, `agent`, `lake`, `explorer`, `project`).

```mermaid
flowchart TB
    CLI["main.py<br/>CLI, wires adapters in"] --> APP["application/<br/>use cases"]
    APP --> DOM["domain/<br/>pure rules: gate, policy, timing, lint"]
    APP --> PORTS["ports.py<br/>interfaces"]
    DOM --> MOD["models/<br/>dataclasses"]
    ADP["adapters/<br/>models, files, ffmpeg, lake, Ollama"] -. implements .-> PORTS
    CLI --> ADP
```

| Where | Holds | Rule |
|---|---|---|
| [`models/`](src/nonsensical_studio/models) | dataclasses: `Shot`, `Timeline`, `ClipScore`, `Verdict` ... | data only |
| [`domain/`](src/nonsensical_studio/domain) | gate thresholds, agent policy, timing, captions, prompt lint | pure, unit tested |
| [`ports.py`](src/nonsensical_studio/ports.py) | what the application needs from outside | interfaces |
| [`application/`](src/nonsensical_studio/application) | use cases: `run_shot`, `animate_shots`, `render_video` ... | ports and domain only |
| [`adapters/`](src/nonsensical_studio/adapters) | FLUX, Wan, Chatterbox, ffmpeg, Ollama, the lake, workers | all I/O lives here |
| [`main.py`](src/nonsensical_studio/main.py), [`studio.just`](src/nonsensical_studio/studio.just) | the CLI and its recipes | heavy imports inside each command |
| [`config.py`](src/nonsensical_studio/config.py) | paths, model settings, animate profiles | the one place for machine paths |
| [`tests/`](tests) | pytest with fakes, mirroring `src/` | `just check`, model-free |

### Read more

| Topic | Where |
|---|---|
| Pipeline, stage by stage | [architecture §1](docs/architecture.md#1-pipeline) |
| Code layout | [architecture §2](docs/architecture.md#2-code-layout-hexagonal) |
| The learning loop | [architecture §3](docs/architecture.md#3-the-learning-loop-thinker--generate--gate--judge--human--eval) |
| The agent: tools, rules, memory | [architecture, The agent](docs/architecture.md#the-agent) |
| How we know it works | [docs/evaluation.md](docs/evaluation.md) |
| Timeline, project files, runtime | [architecture §4–6](docs/architecture.md#4-timeline-and-transitions) |
| Data lake | [docs/data-lake.md](docs/data-lake.md) |
| Deployment: Docker, Helm, many requests | [docs/deployment.md](docs/deployment.md) |
| Code rules | [CLAUDE.md](CLAUDE.md), [CONTRIBUTING.md](CONTRIBUTING.md) |

## Quick start

```bash
just setup                    # .venv (uv) and pre-commit hooks
just check                    # ruff, mypy, pytest on fakes
just new <topic>              # scaffold projects/<topic>
just era <topic>              # sourced era dossier
just voice <topic>            # narration + word timings
just shots <topic>            # stills; --only 3 5 --tries 4 for more tries
just auto <topic> [shots]     # the agent runs every shot, then renders a draft and the thumbnail
just review <topic> "0:23 a third leg" -c limb_loss
```

`just --list` shows every step on its own (`judge-stills`, `think`, `animate`, `render` ...). `just auto` stops
before upload: you review the Short, and the next run reads your labels.

## Use it from your own repo

Keep projects, lessons and research in your own repo and install the engine pinned to a tag:

```toml
# pyproject.toml
dependencies = ["nonsensical-studio[explorer] @ git+https://github.com/Thelin90/nonsensical-studio-oss@v0.4.0"]
```

The `explorer` extra adds FastAPI and uvicorn for `just lake-ui`. Run `python -m nonsensical_studio <command>` from
that repo (or set `STUDIO_HOME`). The engine reads `projects/`, `knowledge/`, `research/` and `CLAUDE.md` there and
writes `logs/` there. Files in your `prompts/` or `knowledge/queries/` replace the shipped ones of the same name.
Import `nonsensical_studio/studio.just` from your `justfile` for the recipes.

## Requirements

- An Apple Silicon Mac; built on an M5 Pro with 24 GB. Close other apps for long Wan runs.
- [`just`](https://github.com/casey/just) and [`uv`](https://github.com/astral-sh/uv).
- Worker virtual environments for the heavy models (`~/code/video-gen`, `~/code/chatterbox`, `~/code/ace-step`); each
  worker prints one JSON line, so the studio stays torch-free.
- Optional voice clean-up: with `~/code/deepfilter/.venv`, `just voice` cleans each narration with DeepFilterNet3
  and keeps the raw take as `*-echo.wav`:
  `uv venv -p 3.11 ~/code/deepfilter/.venv && uv pip install --python ~/code/deepfilter/.venv/bin/python
  torch==2.6.0 torchaudio==2.6.0 deepfilternet==0.5.6`

### Open models (Ollama)

Research, the era dossier, the agent and the judges use Qwen3-VL-8B Instruct, served by Ollama with a 16k-token
context. Every answer follows a JSON Schema. Everything runs on your Mac, free.

```bash
brew install ollama
ollama serve                      # or open the Ollama app
ollama pull qwen3-vl:8b-instruct  # about 6 GB, once (the Instruct tag answers directly)
```

For another server, such as vLLM on a GPU host, set `LLM_API=openai`, `LLM_ENDPOINT`, `LLM_MODEL` and, if needed,
`LLM_API_KEY`. A judge's version includes the model name, so a new model re-judges cached takes. Run judges between
`animate` jobs: both need the Mac's memory.

## Models

Every model runs locally under a licence that allows commercial use. Weights download from Hugging Face at run time.

| Stage | Model | Licence |
|---|---|---|
| Stills | FLUX.1 [schnell] (via mflux) | Apache 2.0 |
| Still edits | Qwen-Image-Edit | Apache 2.0 |
| Animation | Wan 2.2 TI2V-5B, A14B (+ Lightning LoRA), FastWan | Apache 2.0 |
| Voice | Chatterbox | MIT |
| Voice clean-up (optional) | DeepFilterNet3 | MIT / Apache 2.0 |
| Word timings | faster-whisper | MIT |
| Music | ACE-Step | Apache 2.0 |
| Gate | OWLv2, SAM 2.1, CLIP, DINOv2 | Apache 2.0 / MIT |
| Research, dossier, agent, judges | Qwen3-VL-8B Instruct (via Ollama, MIT) | Apache 2.0 |

Check each model card before commercial use; licences can change.

## Please note

- **Voice cloning:** clone your own voice, or one you have clear consent to use. The reference goes in
  `research/voices/owner_ref.wav` (git-ignored).
- **Research tools read public pages:** keep it light and throttled (`yt-dlp --sleep-requests 1`), follow each
  site's terms, and use the YouTube Data API for a service. Research uses metadata only.
- **Lessons:** `knowledge/lessons.yaml` starts with general lessons; your own reviews make the judges fit your content.
- **Media stays out of git:** text is versioned (prompts, scores, labels), plus the GIFs in `docs/media/`.
- **You review every Short before it ships.** The gate, the judges and the agent filter; you approve.

## Licence

[MIT](LICENSE) for the code. Models keep their own licences (above). Fonts in `src/nonsensical_studio/fonts/` are
under the SIL Open Font Licence.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) covers branches and reviews. Report security problems privately
([SECURITY.md](SECURITY.md)).
