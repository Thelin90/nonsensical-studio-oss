# Nonsensical Studio

A local, open-model pipeline that turns a history topic into a fully animated, narrated and captioned YouTube Short.
It paints every shot as a still and checks it before animating, and it checks every animated take with a quality
gate and a vision judge. Every human review note becomes a lesson the judges read the next time.

![The pipeline, stage by stage](docs/media/pipeline.gif)

## Example

The first 10 seconds of *Mike the Headless Chicken*, made with this pipeline (sound off in the GIF). The script,
prompts and shot plans are in [`projects/mike-headless-chicken/`](projects/mike-headless-chicken).

<img src="docs/media/example-short.gif" width="240" alt="Example Short: Mike the Headless Chicken">

## How it works

1. **Research** (`just topics`): rank topics by Wikipedia pageviews, Google Trends and an outlier score (a video's
   views divided by its channel's median). Benchmark Shorts can be read with yt-dlp (metadata and replay heatmaps).
2. **Era dossier** (`just era`): dated events, people, places, dress, myths and a never-show list. The code reads
   the Wikipedia article, the linked articles it mentions most and their Wikidata dates; the open model writes the
   dossier from those pages only, and every entry cites one of them (`--wikipedia` picks the article, `--check`
   rejects a source that was not read). The script lines are tied to it, and the stills are judged against it.
3. **Script and voice:** Chatterbox, cloned from your own voice, plus word timings from faster-whisper.
4. **Stills:** FLUX paints several tries per shot; the still judge ranks them against the line and the era.
   Qwen-Image-Edit makes targeted fixes.
5. **Think:** a planner writes each shot's motion prompt and the checks its judge must run. With `just auto` the
   thinker is an **agent**: per shot it checks and edits the still, plans, animates and gates, choosing each next
   tool from the results until the shot passes or its budget is spent ([architecture](docs/architecture.md#the-agent)).
6. **Animate:** Wan 2.2 image-to-video, best-of-N takes, then a metric gate (motion, subject shape with OWLv2 +
   SAM 2, drift, regrowth, restyle) and a vision judge that rates each problem 1 to 3.
7. **Render:** timeline, crossfades, captions, music (ACE-Step) at -14 LUFS.
8. **Human review:** `just review <topic> "0:23 a third leg"` labels the take; `just eval-gate` must then catch it.
   Lessons live in [`knowledge/lessons.yaml`](knowledge/lessons.yaml) and are built into every judge prompt.
   Each eval run logs the judge's score per version (`logs/judge_scores.jsonl`), and every case where it disagrees
   with you is kept in `datasets/finetune_opportunities.jsonl`: the examples to fine-tune the open judge on later.

Every take, verdict and label stays on disk (`takes/manifest.jsonl`) as eval data and preference pairs for
post-training later. A Delta + Lance data lake (`just lake`, `just lake-ui`) versions takes, prompts and lessons.

```mermaid
flowchart LR
    R["Research<br/>Wikipedia, Trends"] --> E["Era dossier"] --> S["Script"] --> V["Voice<br/>Chatterbox"]
    S --> F["Stills<br/>FLUX"] --> SJ["Still judge"] --> FX["Fix<br/>Qwen-Image-Edit"]
    SJ --> T["Thinker"] --> A["Animate<br/>Wan 2.2"] --> G["Gate + judge"] --> X["Render<br/>ffmpeg"] --> H{{"Human review"}}
    V --> X
    H --> L[("Lessons")]
    L -.-> SJ & T & G
```

## Architecture

### The system

Everything runs on one Mac. The `just` recipes call one CLI. It runs the small models itself, sends the heavy
models (FLUX, Wan, Chatterbox, the gate's scorers) to worker scripts in their own virtual environments, and asks
the open model in Ollama for plans and verdicts. A project folder holds one Short; the data lake keeps every take,
verdict and label.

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

Hexagonal: the rules are pure functions, and everything that touches a model, a file or the network sits behind
a port, so tests run with fakes and no model. Each layer is split by pipeline stage with the same folder names
(`research`, `script`, `audio`, `stills`, `animation`, `render`, `llm`, `lake`, `explorer`, `project`).

```mermaid
flowchart TB
    CLI["main.py<br/>CLI, wires adapters in"] --> APP["application/<br/>use cases"]
    APP --> DOM["domain/<br/>pure rules: gate, timing, lint, context"]
    APP --> PORTS["ports.py<br/>interfaces"]
    DOM --> MOD["models/<br/>dataclasses"]
    ADP["adapters/<br/>models, files, ffmpeg, lake, Ollama"] -. implements .-> PORTS
    CLI --> ADP
```

| Where | What it holds | Rule |
|---|---|---|
| [`models/`](src/nonsensical_studio/models) | dataclasses: `Shot`, `Timeline`, `ClipScore`, `Verdict` ... | no logic |
| [`domain/`](src/nonsensical_studio/domain) | the gate thresholds, timing, captions, prompt lint, prompt context | no I/O, unit tested |
| [`ports.py`](src/nonsensical_studio/ports.py) | what the application needs from outside | interfaces only |
| [`application/`](src/nonsensical_studio/application) | use cases: `animate_shots`, `render_video`, `build_lake` ... | never imports an adapter |
| [`adapters/`](src/nonsensical_studio/adapters) | FLUX, Wan, Chatterbox, ffmpeg, Ollama, the lake, worker scripts | the only layer with I/O |
| [`main.py`](src/nonsensical_studio/main.py), [`studio.just`](src/nonsensical_studio/studio.just) | the CLI and its recipes | heavy imports inside each command |
| [`config.py`](src/nonsensical_studio/config.py) | paths, model settings, animate profiles | the only place for machine paths |
| [`tests/`](tests) | pytest with fakes, mirroring `src/` | `just check`, no model needed |

### Read more

| Topic | Where |
|---|---|
| Pipeline, stage by stage | [architecture §1](docs/architecture.md#1-pipeline) |
| Code layout, folder by folder | [architecture §2](docs/architecture.md#2-code-layout-hexagonal) |
| The learning loop: thinker → generate → gate → judge → human → eval | [architecture §3](docs/architecture.md#3-the-learning-loop-thinker--generate--gate--judge--human--eval) |
| Timeline and transitions | [architecture §4](docs/architecture.md#4-timeline-and-transitions) |
| A project's files | [architecture §5](docs/architecture.md#5-project-files) |
| Time and memory on the Mac | [architecture §6](docs/architecture.md#6-runtime-on-the-mac) |
| How we know it works: evals, release criteria, hosting | [docs/evaluation.md](docs/evaluation.md) |
| The agent: tools, rules, memory | [architecture, The agent](docs/architecture.md#the-agent) |
| Data lake: tables, versions, search, the explorer | [docs/data-lake.md](docs/data-lake.md) |
| Code rules for contributors | [CLAUDE.md](CLAUDE.md), [CONTRIBUTING.md](CONTRIBUTING.md) |

## Quick start

```bash
just setup                    # create .venv (uv) and pre-commit hooks
just check                    # ruff, mypy, pytest: no models needed
just new <topic>              # scaffold projects/<topic>
just era <topic>              # era dossier (shots and think refuse to run without it)
just voice <topic>            # narration + word timings
just shots <topic>            # stills; --only 3 5 --tries 4 for more tries
just judge-stills <topic>     # still judge; --tries ranks every try, --pick uses the best
just pick <topic> <shot> <seed>
just think <topic> [shots]   # shot plans; --apply writes animate.json
just animate <topic> [shots] --profile a14b
just render <topic> --animated
```

Or let it decide end to end, on this Mac, after `era`, `voice` and `shots`: `just auto <topic> [shots]` hands each
shot to the thinker as an agent. It checks the still against the narration, the era and `refs/subject.png`, edits it
until it passes, plans the motion, animates and gates, choosing each next step from the results, within a budget per
shot. A shot whose clip still passes just finishes. Then it renders a draft with the thumbnail; shots it could not
fix are listed in `logs/<topic>-open.md`. It stops before upload, and the finished Short still needs your review
(`just review` labels what it got wrong; the next run reads it).

## Use it from your own repo

Keep your projects, lessons and research in a separate (private) repo and install the engine into it, pinned to a tag:

```toml
# pyproject.toml
dependencies = ["nonsensical-studio[explorer] @ git+https://github.com/Thelin90/nonsensical-studio-oss@v0.3.8"]
```

The `explorer` extra adds FastAPI and uvicorn for `just lake-ui`; leave it out if you do not use the explorer.

Run `python -m nonsensical_studio <command>` from that repo's folder (or set `STUDIO_HOME` to it). The engine reads
`projects/`, `knowledge/lessons.yaml`, `research/` and `CLAUDE.md` there and writes `logs/` there. It ships its own
prompts, fonts and saved queries; a file with the same name in your `prompts/` or `knowledge/queries/` replaces the
shipped one. The `just` recipes are in the package too: import `nonsensical_studio/studio.just` from your `justfile`.

## Requirements

- An Apple Silicon Mac; developed on an M5 Pro with 24 GB. Wan 2.2 at 704x1280 swaps on 24 GB, so close other apps
  for long runs.
- [`just`](https://github.com/casey/just) and [`uv`](https://github.com/astral-sh/uv).
- The heavy models run as worker scripts in their own virtual environments (`~/code/video-gen`, `~/code/chatterbox`,
  `~/code/ace-step`) and print one JSON line each; the studio itself never imports torch.
- Optional: a cloned voice copies the echo and noise of the room its reference was recorded in. With
  `~/code/deepfilter/.venv` present, `just voice` cleans every narration with DeepFilterNet3 (same length, so word
  timings hold) and keeps the raw take as `*-echo.wav`:
  `uv venv -p 3.11 ~/code/deepfilter/.venv && uv pip install --python ~/code/deepfilter/.venv/bin/python
  torch==2.6.0 torchaudio==2.6.0 deepfilternet==0.5.6`
- Topic ideas, era research, the thinker and the judges run on an open-weight model on your Mac, through
  [Ollama](https://ollama.com) (below). No paid API or account is needed.

### Open models (Ollama)

Topic ideas, era research, the thinker, the still judge and the take judge use Qwen3-VL-8B, served by Ollama through its own chat API with a 16k-token
context (Ollama's default of 4,096 cuts long answers off). Every answer is forced to the judge's JSON Schema, so it is always valid JSON. Nothing is sent to a paid API.

```bash
brew install ollama
ollama serve                  # or open the Ollama app; leave it running
ollama pull qwen3-vl:8b-instruct  # about 6 GB, once. The Instruct tag: plain qwen3-vl:8b is the
                                  # Thinking model, which spends its whole answer budget reasoning
```

To use another model or server, such as vLLM on a GPU host, set `LLM_API=openai`, `LLM_ENDPOINT` (default
`http://localhost:11434`), `LLM_MODEL` (default `qwen3-vl:8b-instruct`) and, if the server needs one, `LLM_API_KEY`. A judge's
version includes the model name, so changing the model re-judges cached takes. Don't run a judge while `animate`
is generating: both need the Mac's memory.

## Models

All generation models run locally and have licences that allow commercial use. Weights are downloaded from
Hugging Face at run time and are not part of this repo.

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
| Topic ideas, era dossier, thinker, judges | Qwen3-VL-8B Instruct (via Ollama, MIT; pulled with `ollama pull`) | Apache 2.0 |

Check each model card yourself before commercial use; licences can change.

## Please note

- **Voice cloning:** clone only your own voice, or a voice you have clear consent to use. Put the reference at
  `research/voices/owner_ref.wav` (git-ignored).
- **Research tools read public pages** (Google Trends; yt-dlp for benchmark metadata). Keep it to light personal
  research, throttle requests (`yt-dlp --sleep-requests 1`), respect each site's terms, and use the official
  YouTube Data API for anything you run as a service. Use metadata only: never store or train on another
  creator's video, audio or captions.
- **Starter lessons:** `knowledge/lessons.yaml` holds a starter set of general lessons. Add your own from your
  reviews: that is how the judges get better on your content.
- **Media is not committed:** pictures, audio, video and builds are git-ignored; only text (prompts, scores,
  labels) is versioned. The GIFs in `docs/media/` are the exception.
- **Human review before anything ships.** The gate and judges filter; they do not replace your eye.

## Licence

[MIT](LICENSE) for the code. Models keep their own licences (above). Fonts in `src/nonsensical_studio/fonts/` are under the SIL Open Font
Licence.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for branch rules and how pull requests are reviewed and merged. Report security problems privately ([SECURITY.md](SECURITY.md)).
