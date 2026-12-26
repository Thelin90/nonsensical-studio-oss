# Deployment: local tools in Docker, a cluster with Helm, many requests

A design to build in small PRs. Generation stays local until hosting starts.

## Today

| Part | Runs as |
|---|---|
| Object store (VersityGW) | `nohup` from `just lake-server` |
| Lake explorer API + UI, jobs API | `just lake-ui` (FastAPI, in-memory jobs) |
| LLM / VLM | Ollama on the host; vLLM through `LLM_API="openai"` |
| Wan, FLUX, Qwen-Image-Edit, Chatterbox | `*_worker.py` in their own venvs, Apple MPS |
| State | `takes/manifest.jsonl`, `logs/<topic>-agent.jsonl`, the lake |

## Local: Docker Compose for the tools

```mermaid
flowchart LR
  subgraph Host["Host (Mac, GPU)"]
    CLI["studio CLI and agent"]
    W["GPU workers<br/>Wan · FLUX · Qwen-Edit · Chatterbox"]
    O["Ollama"]
  end
  subgraph Compose["docker compose"]
    S3["VersityGW<br/>object store"]
    API["lake explorer API + UI<br/>jobs API"]
    PG[("Postgres<br/>jobs, outbox")]
    LF["Langfuse (optional)"]
  end
  CLI --> W
  CLI --> O
  CLI --> S3
  API --> S3
  API --> PG
  API -. host.docker.internal .-> O
```

- **Containers hold the services without a GPU:** object store, explorer API and UI, Postgres, optional Langfuse.
- **The host keeps GPU work:** Docker on macOS has no MPS, so workers and Ollama stay native; containers reach them
  at `host.docker.internal`.
- **Configuration is environment only:** `LAKE_ENDPOINT`, `LLM_API`, the LLM base URL, `STUDIO_PROJECTS`. Secrets come
  from env files mounted at run time, never baked into images.
- **Steps:**
  1. `Dockerfile` for the engine on CPU: CLI and explorer API, `uv sync --frozen`, non-root, base image pinned by digest.
  2. `deploy/compose.yaml` with health checks and named volumes; `just up` / `just down` replace the `nohup` starts.

## Cluster: Helm

```mermaid
flowchart LR
  U["user / MCP client"] --> API["api<br/>Deployment"]
  API --> PG[("Postgres")]
  PG --> R["outbox relay"]
  R --> Q[["queue<br/>one topic per stage"]]
  Q --> WS["still / edit workers"]
  Q --> WA["animate workers<br/>GPU"]
  Q --> WJ["judge workers"]
  Q --> WR["render workers<br/>CPU"]
  WJ --> V["vLLM<br/>LLM + VLM"]
  WS --> S3[("S3 / VersityGW")]
  WA --> S3
  WR --> S3
  WS & WA & WJ & WR --> PG
```

- Chart `deploy/helm/nonsensical-studio`: `api`, one worker Deployment per model family (GPU via `nvidia.com/gpu`
  limits and a `nodeSelector`), vLLM, object store, Postgres, a relay.
- **Images:** one CPU image for API, relay and render; one CUDA image per worker family with its own pinned torch.
  The worker contract stays the same: arguments in, one JSON line out.
- **Weights:** a persistent volume, filled once by a Job that checks `ALLOWED_LICENCES`.
- **CI:** `helm lint`, `helm template`, then an install of the CPU services on kind.
- **GPU backends:** the cluster, or Modal behind the same worker contract.

## Many requests: transactional outbox

Built once we host; the shape is fixed now so the code grows into it.

1. **Accept:** the API writes the request row and an `outbox` event in one Postgres transaction, then returns 202 and
   a request id. The jobs API keeps its shape: poll `GET /api/jobs/{id}` or follow its server-sent events.
2. **Relay:** reads `outbox` in order and publishes to the queue (Redis Streams or NATS locally, SQS when hosted),
   one topic per stage: still, edit, animate, judge, render. It marks each event sent; delivery is at least once.
3. **Work:** each worker takes a lease (visibility timeout), retries with backoff, and moves a message to a dead-letter
   topic after N tries. Idempotency keys make a redelivery harmless: `take_id`, or shot + seed + still hash for a take.
   Results and the next event commit in one transaction through the same outbox.
4. **The agent becomes a saga:** every tool call is a persisted step, so a stopped run resumes at its last step.
   `domain/agent/policy.py` and the budgets run unchanged; `logs/<topic>-agent.jsonl` becomes the step table.
5. **Fairness:** a quota and budget per user and run, priority lanes (previews before full renders), GPU workers
   scaled on queue depth (KEDA), one heavy model per GPU.

**Worth building now:** persist `job_runner.Jobs` in SQLite, so jobs and agent runs survive a restart.
