# Nonsensical Studio

In this repo I show how I make animated history Shorts for YouTube on one Mac, with open models only.

You give it a history topic, and it gives you back a narrated, captioned and animated Short. An agent works on each
shot by itself: it checks the still, edits it, plans the motion, animates it and runs a quality gate, until the shot
passes. Every note I write when I review a Short becomes a label, a lesson and an eval case, so the next run is
better.

![What it does, end to end](docs/media/diagrams/overview.png)

![The agent harness, step by step](docs/media/pipeline.gif)

# Example

The first 10 seconds of a Short made with the studio (the GIF has no sound).

<img src="docs/media/example-short.gif" width="240" alt="The first 10 seconds of an example Short">

# How It Works

* `just topics` ranks topics by Wikipedia pageviews, Google Trends and outlier views.
* `just era` builds an era dossier: dated events, people, places, dress and myths, each with its Wikipedia source.
* `just voice` reads the script in your own cloned voice (Chatterbox) and gets word timings (faster-whisper).
* `just shots` paints each shot with FLUX, and the still judge picks the try that fits the line and the era.
* `just auto` starts the agent. For each shot the thinker looks at the results so far and picks the next tool:
    * `check_still` runs the still judge, plus yes/no trait questions against `refs/subject.png`
    * `edit_still` edits the still with Qwen-Image-Edit, keeping what you said to keep
    * `plan_motion` writes a motion prompt and its checks
    * `animate` makes Wan 2.2 takes and runs them through the metric gate (motion, shape, identity, drift, regrowth)
    * `finish` or `give_up`, where a given up shot lands in `logs/<topic>-open.md`
* The render puts the timeline, crossfades, captions and music (ACE-Step) together at -14 LUFS.
* Then you review it.

The model picks the tool, but the code decides which tools are allowed and how many tries each shot gets. More on that
in [the agent](docs/architecture.md#the-agent).

To label a take while you review:

```bash
just review <topic> "0:23 a third leg" -c limb_loss
```

If the take was bad but its motion was good, add `--keep motion` and the agent keeps that part.

Every take, verdict and label stays in `takes/manifest.jsonl`. That file is both the eval set and the training data
later on. The data lake (`just lake`, `just lake-ui`) versions the takes, prompts and lessons.

# Architecture

## The System

Everything runs on one Mac. One CLI runs the small models itself, sends the heavy models to worker scripts that
live in their own virtual environments, and asks the open model in Ollama for plans, verdicts and next steps.

![The system](docs/media/diagrams/system.png)

I think of it as five layers:

* **Agents** (`application/agent/`, `domain/agent/`): for each shot the thinker picks a tool, and the rules in code
  allow it or not.
* **Serving** (`adapters/project/memory.py`): a heavy model only starts once it fits in memory. The open model
  stays warm until a heavy model needs its room.
* **Models**: FLUX, Qwen-Image-Edit, Wan and Chatterbox run in worker scripts, and Qwen3-VL runs in Ollama.
* **State** (`adapters/machine/store.py`): `machine.db` holds the shot progress, every agent step with its model
  calls, and the outbox to the lake.
* **Knowledge**: the lake holds the takes, labels, traces, lessons and model weights by sha256. See
  [docs/data-lake.md](docs/data-lake.md).

To see where the time and swap go per kind of model call:

```bash
just perf
```

To replay what the agent did on a topic:

```bash
just trajectory <topic>
```

## The Code

The code is hexagonal. The rules are pure functions, and everything that touches a model, a file or the network
sits behind a port, so the tests run on fakes. Every layer uses the same stage folders (`research`, `script`,
`audio`, `stills`, `animation`, `render`, `llm`, `agent`, `machine`, `publish`, `lake`, `explorer`, `project`), so one
stage has the same name everywhere.

![The code layers](docs/media/diagrams/code-layers.png)

* [`models/`](src/nonsensical_studio/models) holds the dataclasses (`Shot`, `Timeline`, `ClipScore`, `Verdict`), data only.
* [`domain/`](src/nonsensical_studio/domain) holds the gate thresholds, agent policy, timing, captions and prompt lint. All pure and unit tested.
* [`ports.py`](src/nonsensical_studio/ports.py) says what the application needs from the outside.
* [`application/`](src/nonsensical_studio/application) holds the use cases (`run_agent`, `animate_shots`, `render_video`), using only ports and domain.
* [`adapters/`](src/nonsensical_studio/adapters) is where all the I/O lives: FLUX, Wan, Chatterbox, ffmpeg, Ollama, the lake and the workers.
* [`main.py`](src/nonsensical_studio/main.py) and [`studio.just`](src/nonsensical_studio/studio.just) are the CLI and its recipes. Heavy imports go inside each command.
* [`config.py`](src/nonsensical_studio/config.py) is the one place for paths, model settings and animate profiles.
* [`tests/`](tests) mirrors `src/` and runs with `just check`, without any model.

## Read More

* [Architecture](docs/architecture.md): the pipeline, the code layout, the learning loop and the agent
* [Evaluation](docs/evaluation.md): how we know it works
* [Research](docs/research.md): the papers behind the judges and the agent
* [Data lake](docs/data-lake.md)
* [Deployment](docs/deployment.md): Docker, Helm and many requests
* [Inference](docs/inference.md): memory budget, warm models, hardware and batching
* [CLAUDE.md](CLAUDE.md) and [CONTRIBUTING.md](CONTRIBUTING.md) for the code rules

# Pre Requisites

* An Apple Silicon Mac. I built it on an M5 Pro with 24 GB, close other apps for long Wan runs.
* [`just`](https://github.com/casey/just) and [`uv`](https://github.com/astral-sh/uv)
* [Docker Desktop](https://www.docker.com/products/docker-desktop/) for `just up` (free for personal use and small businesses)
* [Helm](https://helm.sh) if you want `just up-k8s`
* Worker virtual environments for the heavy models: `~/code/video-gen`, `~/code/chatterbox` and `~/code/ace-step`.
  Each worker prints one JSON line back, so the studio itself never imports torch.

## Ollama

Research, the era dossier, the agent and the judges all use Qwen3-VL-8B Instruct, served by Ollama with a 16k
context. Every answer follows a JSON Schema, and it all runs on your Mac for free.

```bash
brew install ollama
```

Start it (or open the Ollama app):

```bash
ollama serve
```

Pull the model once, it is about 6 GB:

```bash
ollama pull qwen3-vl:8b-instruct
```

We use the Instruct tag because it answers directly. For another server, for example vLLM on a GPU host, set
`LLM_API=openai`, `LLM_ENDPOINT`, `LLM_MODEL` and `LLM_API_KEY` if it needs one. A judge's version includes the model
name, so a new model judges the cached takes again.

## Voice Clean-Up (Optional)

If `~/code/deepfilter/.venv` exists, `just voice` cleans each narration with DeepFilterNet3 and keeps the raw take
as `*-echo.wav`.

```bash
uv venv -p 3.11 ~/code/deepfilter/.venv
```

```bash
uv pip install --python ~/code/deepfilter/.venv/bin/python torch==2.6.0 torchaudio==2.6.0 deepfilternet==0.5.6
```

# Setup

```bash
just setup
```

This makes the `.venv` with `uv` and installs the pre-commit hooks.

Start the local services in Docker Desktop, the lake's S3 store on `:9000` and the lake explorer on `:8766`:

```bash
just up
```

Run lint, types and tests:

```bash
just check
```

# Make A Short

Scaffold a new topic under `projects/<topic>`:

```bash
just new <topic>
```

Then the era dossier, the voice and the stills:

```bash
just era <topic>
```

```bash
just voice <topic>
```

```bash
just shots <topic>
```

Want more tries on some shots? `just shots <topic> --only 3 5 --tries 4`.

Now let the agent run every shot. It renders a draft and the thumbnail at the end:

```bash
just auto <topic>
```

Or do all of it in one go. Work that is already fresh gets skipped:

```bash
just make <topic> --mode video
```

`just --list` shows every step on its own (`judge-stills`, `think`, `animate`, `render` and so on).

`NOTE!` `just auto` stops before the upload. You review the Short, and the next run reads your labels.

## The Machine

The machine moves each topic one step at a time, from idea to published. To run one step for the oldest open topic:

```bash
just machine --once
```

Use `--status` to see where every topic is, and `--add <topic>` to add one.

To see the Shorts waiting for you (it writes `logs/review-queue.md`):

```bash
just review-queue
```

Approve one, and it gets published on the next machine step:

```bash
just approve <topic>
```

Or reject it with a note. That labels the take, and the agent redoes the shot:

```bash
just reject <topic> "0:23 a third leg" -c limb_loss
```

# Docker

`just up` builds the studio image from the engine your workspace pins and starts two services:

* `lake-s3` ([VersityGW](https://github.com/versity/versitygw), Apache-2.0) on `127.0.0.1:9000`, web UI on `:9001`.
  The data lives in `$LAKE_DATA` on the host.
* `explorer` (`just lake-ui`) on `127.0.0.1:8766`, reading your workspace folder.

There are two images, each with its own Dockerfile and no fixed command:

* `tools/docker/studio/` holds the pinned engine and `just`
* `tools/docker/explorer/` is the studio image plus CPU torch for the ANN search

You can run any recipe in the studio image:

```bash
docker compose -f <engine>/tools/docker/compose.yaml run --rm studio just machine --once
```

To stop them (every file is kept, and a rebuilt image finds the same lake and workspace):

```bash
just down
```

The heavy models (Wan, Qwen-Image-Edit, FLUX, Ollama) stay on the Mac, since Docker on macOS has no Apple GPU.

## Kubernetes

The same services also come as a Helm chart in `tools/k8s/helm/nonsensical-studio/`. Turn on Kubernetes in Docker
Desktop, then:

```bash
just up-k8s
```

To remove the release and keep the data:

```bash
just down-k8s
```

`local/values.yaml` mounts the same host folders. `values.yaml` is the base for a real cluster, with
PersistentVolumeClaims that are kept on uninstall.

# Use It From Your Own Repo

I keep my own projects, lessons and research in a private repo, and install the engine pinned to a tag:

```toml
# pyproject.toml
dependencies = ["nonsensical-studio[explorer] @ git+https://github.com/Thelin90/nonsensical-studio-oss@v0.7.7"]
```

The `explorer` extra adds FastAPI and uvicorn for `just lake-ui`.

Run `python -m nonsensical_studio <command>` from that repo, or set `STUDIO_HOME`. The engine reads `projects/`,
`knowledge/`, `research/` and `CLAUDE.md` there and writes `logs/` there. A file in your own `prompts/` replaces the
shipped one with the same name, and `knowledge/queries.sql` adds saved queries. Import
`nonsensical_studio/studio.just` from your `justfile` to get the recipes.

# Models

Every model runs locally, under a licence that allows commercial use. The weights download from Hugging Face the
first time they are used.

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

Please check each model card yourself before commercial use, licences can change.

# Please Note

* Only clone your own voice, or one you have clear consent to use. The reference goes in
  `research/voices/owner_ref.wav`, which git ignores.
* The research tools read public pages. Keep it light and throttled (`yt-dlp --sleep-requests 1`), follow each
  site's terms, and use the YouTube Data API for a service. Research only uses metadata.
* `knowledge/lessons.yaml` starts with general lessons. Your own reviews are what make the judges fit your content.
* Media stays out of git. We version the text (prompts, scores, labels) and the GIFs in `docs/media/`.
* You review every Short before it ships. The gate, the judges and the agent filter, but you approve.

# Licence

[MIT](LICENSE) for the code. The models keep their own licences (see above). The fonts in
`src/nonsensical_studio/fonts/` are under the SIL Open Font Licence.

# Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for branches and reviews. Please report security problems privately, see
[SECURITY.md](SECURITY.md).
