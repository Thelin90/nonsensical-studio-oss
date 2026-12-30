# Nonsensical Studio

In this repo I show how I make animated history Shorts for YouTube on my own machine, with open models only.

You give it a topic and get back a narrated, captioned and animated Short. An agent works on each shot by itself. It
checks the still, edits it, plans the motion and animates it until the shot passes the quality gate. Every note from
my review becomes a label, a lesson and an eval case, so the next run gets better.

![What it does, end to end](docs/media/diagrams/overview.png)

![The agent harness, step by step](docs/media/pipeline.gif)

# Example

The first 10 seconds of a Short made with the studio (no sound in the GIF).

<img src="docs/media/example-short.gif" width="240" alt="The first 10 seconds of an example Short">

# How It Works

* `just topics` ranks topics by Wikipedia pageviews, Google Trends and outlier views
* `just era` builds a dossier of dated events, people, places and dress, each with its Wikipedia source
* `just voice` reads the script in your cloned voice (Chatterbox) and gets the word timings (faster-whisper)
* `just shots` paints each shot with FLUX, and the still judge picks the best try
* `just auto` starts the agent, which picks the next tool for each shot
    * `check_still` runs the still judge and yes/no trait questions against `refs/subject.png`
    * `edit_still` edits the still with Qwen-Image-Edit
    * `plan_motion` writes a motion prompt and its checks
    * `animate` makes Wan 2.2 takes and runs them through the metric gate
    * `finish` or `give_up`, and a given up shot lands in `logs/<topic>-open.md`
* The render adds crossfades, captions and music (ACE-Step) at -14 LUFS, and then you review it

The model picks the tool, and the code decides which tools are allowed and how many tries a shot gets. More in
[the agent](docs/architecture.md#the-agent).

To label a take while you review

```bash
just review <topic> "0:23 a third leg" -c limb_loss
```

Add `--keep motion` if the motion was good, and the agent keeps that part.

Every take, verdict and label stays in `takes/manifest.jsonl`, which is the eval set now and the training data later.
The data lake (`just lake`, `just lake-ui`) versions the takes, prompts and lessons.

# Architecture

Everything runs on one machine, an NVIDIA GPU, an Apple GPU or the CPU. One CLI runs the small models itself, sends the heavy ones to worker scripts in their own
virtual environments, and asks the open model in Ollama for plans, verdicts and next steps.

![The system](docs/media/diagrams/system.png)

I think of it as five layers.

* **Agents** in `application/agent/` and `domain/agent/`. The thinker picks a tool and the rules in code allow it or not.
* **Serving** in `adapters/project/memory.py`. A heavy model starts once it fits in memory, and the open model stays
  warm until a heavy one needs its room.
* **Models**. FLUX, Qwen-Image-Edit, Wan and Chatterbox run in workers, Qwen3-VL runs in Ollama.
* **State** in the trajectory store, `machine.db`, with every agent step, the shot progress and the outbox to the
  lake.
* **Knowledge** in the [lake](docs/data-lake.md), with takes, labels, traces, lessons and model weights by sha256.

`just perf` shows where time and swap go per kind of model call.

## Trajectory Store

Every agent step is a row in `machine.db` `trajectory_steps`, with the tool, the instruction, why it chose it, the
result, the still's sha and the ids of the model calls it made. The step, the shot's progress and its outbox event are
written in one transaction, so a killed run carries on from its last step and nothing is written twice. `agent_runs`
holds each run's engine version and models, and the prompts and answers of each call sit in `logs/traces.jsonl`.

To replay what the agent did on one shot

```bash
just trajectory <topic> --shot 5
```

This is the record we learn from. The steps become agent cases, and later the rewards and training sets.

## The Code

The code is hexagonal. Rules are pure functions, and everything that touches a model, a file or the network sits
behind a port, so the tests run on fakes. Every layer uses the same stage folders (`research`, `stills`,
`animation`, `render`, `agent` and so on).

![The code layers](docs/media/diagrams/hexagonal.png)

* [`models/`](src/nonsensical_studio/models) holds the dataclasses
* [`domain/`](src/nonsensical_studio/domain) holds the pure rules, all unit tested
* [`ports.py`](src/nonsensical_studio/ports.py) says what the application needs from outside
* [`application/`](src/nonsensical_studio/application) holds the use cases
* [`adapters/`](src/nonsensical_studio/adapters) is where all I/O lives, models, ffmpeg, Ollama, the lake and the workers
* [`main.py`](src/nonsensical_studio/main.py) and [`studio.just`](src/nonsensical_studio/studio.just) are the CLI and its recipes
* [`config.py`](src/nonsensical_studio/config.py) is the one place for paths, model settings and profiles
* [`tests/`](tests) mirrors `src/` and runs without any model

## For Agents

If you are a coding agent, start with [AGENTS.md](AGENTS.md) (the same file as `CLAUDE.md`) for the commands, the code
rules and the ground rules. [llms.txt](llms.txt) lists every doc with one line on what it holds, and each doc opens
with an In Short section. Run `just check` before any commit, it needs no model.

While `just lake-ui` runs, the lake, every take's verdicts and the agent's trajectory are read-only MCP tools at
http://127.0.0.1:8766/mcp (docs/data-lake.md, "For Agents").

## Read More

* [Architecture](docs/architecture.md), the pipeline, the learning loop and the agent
* [Evaluation](docs/evaluation.md), how we know it works
* [Research](docs/research.md), the papers behind the judges and the agent
* [Data lake](docs/data-lake.md)
* [Deployment](docs/deployment.md), Docker, Helm and many requests
* [Inference](docs/inference.md), memory, warm models, hardware and batching
* [CLAUDE.md](CLAUDE.md) and [CONTRIBUTING.md](CONTRIBUTING.md) for the code rules

# Pre Requisites

* A machine with an NVIDIA GPU or an Apple GPU, about 24 GB or more. I built and measured it on an M5 Pro with 24 GB.
* The torch workers pick the device themselves. FLUX and Qwen-Image-Edit run through `mflux` today, which needs
  Apple Silicon, so on NVIDIA plug in a diffusers adapter behind the same port.
* [`just`](https://github.com/casey/just) and [`uv`](https://github.com/astral-sh/uv)
* [Docker Desktop](https://www.docker.com/products/docker-desktop/) for `just up`, and [Helm](https://helm.sh) for `just up-k8s`
* Worker virtual environments in `~/code/video-gen`, `~/code/chatterbox` and `~/code/deepfilter`, built by `just workers`
  from the pinned locks in `tools/workers/`, and `~/code/ace-step` for music. Each worker prints one JSON line back, so the
  studio never imports torch.

## Ollama

Research, the dossier, the agent and the judges use Qwen3-VL-8B Instruct in Ollama, with a JSON Schema for every answer.

```bash
brew install ollama
```

```bash
ollama serve
```

Pull the model once (about 6 GB)

```bash
ollama pull qwen3-vl:8b-instruct
```

For another server like vLLM, set `LLM_API=openai`, `LLM_ENDPOINT`, `LLM_MODEL` and `LLM_API_KEY` if needed.

## Voice Clean-Up (Optional)

With `~/code/deepfilter/.venv` in place, `just voice` cleans each narration with DeepFilterNet3 and keeps the raw take
as `*-echo.wav`. `just workers` builds it with the other workers.

```bash
just workers
```

# Setup

Make the `.venv` and the pre-commit hooks

```bash
just setup
```

Start the lake's S3 store (`:9000`) and the explorer (`:8766`) in Docker Desktop

```bash
just up
```

Run lint, types and tests

```bash
just check
```

# Make A Short

```bash
just new <topic>
```

```bash
just era <topic>
```

```bash
just voice <topic>
```

```bash
just shots <topic>
```

Then let the agent run every shot. It renders a draft and the thumbnail at the end.

```bash
just auto <topic>
```

Or do it all in one go, skipping what is already fresh

```bash
just make <topic> --mode video
```

`NOTE!` `just auto` stops before the upload. You review the Short, and the next run reads your labels.

## The Machine

The machine moves each topic one step at a time, from idea to published.

```bash
just machine --once
```

See the Shorts waiting for you in `logs/review-queue.md`

```bash
just review-queue
```

Approve one, and the next machine step publishes it

```bash
just approve <topic>
```

Or reject it with a note, and the agent redoes the shot

```bash
just reject <topic> "0:23 a third leg" -c limb_loss
```

# Docker

`just up` builds the studio image from the engine your workspace pins and starts two services. `lake-s3`
([VersityGW](https://github.com/versity/versitygw)) listens on `127.0.0.1:9000` with its data in `$LAKE_DATA`, and
`explorer` on `127.0.0.1:8766`. The images live in `tools/docker/studio/` and `tools/docker/explorer/`, with no fixed
command, so you can run any recipe in them.

```bash
docker compose -f <engine>/tools/docker/compose.yaml run --rm studio just machine --once
```

`just down` stops them and keeps every file. The heavy models stay on the host, where the GPU is.

## Kubernetes

The same services come as a Helm chart in `tools/k8s/helm/nonsensical-studio/`. Turn on Kubernetes in Docker Desktop.

```bash
just up-k8s
```

`just down-k8s` removes the release and keeps the data.

# Use It From Your Own Repo

I keep my projects, lessons and research in a private repo and install the engine pinned to a tag.

```toml
dependencies = ["nonsensical-studio[explorer] @ git+https://github.com/Thelin90/nonsensical-studio-oss@v0.7.7"]
```

The engine reads `projects/`, `knowledge/`, `research/` and `CLAUDE.md` from that repo and writes `logs/` there. A
file in your own `prompts/` replaces the shipped one, and you import `nonsensical_studio/studio.just` from your
`justfile` to get the recipes.

# Models

All local, all with licences that allow commercial use.

| Stage | Model | Licence |
|---|---|---|
| Stills | FLUX.1 [schnell] (mflux) | Apache 2.0 |
| Still edits | Qwen-Image-Edit | Apache 2.0 |
| Animation | Wan 2.2 A14B + Lightning, TI2V-5B | Apache 2.0 |
| Voice | Chatterbox | MIT |
| Voice clean-up | DeepFilterNet3 | MIT / Apache 2.0 |
| Word timings | faster-whisper | MIT |
| Music | ACE-Step | Apache 2.0 |
| Gate | OWLv2, SAM 2.1, CLIP, DINOv2 | Apache 2.0 / MIT |
| Agent and judges | Qwen3-VL-8B Instruct (Ollama) | Apache 2.0 |

Please check each model card before commercial use, licences can change.

# Please Note

* Only clone your own voice, or one you have consent to use. It goes in `research/voices/owner_ref.wav`, which git ignores.
* The research tools read public pages, so keep it throttled and follow each site's terms.
* Your own reviews are what make the judges fit your content.
* Media stays out of git, we version the text, scores and labels.
* You review every Short before it ships.

# Licence

[MIT](LICENSE) for the code. Models keep their own licences, and the fonts are under the SIL Open Font Licence.

# Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), and report security problems privately via [SECURITY.md](SECURITY.md).
