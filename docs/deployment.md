# Deployment: local tools in Docker, a cluster with Helm, many requests

A design to build in small PRs. Generation stays local until hosting starts.

![From one Mac to a cluster](media/diagrams/deployment-overview.png)

## Today

| Part | Runs as |
|---|---|
| Object store (VersityGW) | `just up` (container `lake-s3`), or `nohup` from `just lake-server` without Docker |
| Lake explorer API + UI, jobs API | `just up` (container `explorer`), or `just lake-ui` on the host |
| LLM / VLM | Ollama on the host; vLLM through `LLM_API="openai"` |
| Wan, FLUX, Qwen-Image-Edit, Chatterbox | `*_worker.py` in their own venvs, Apple MPS |
| State | `takes/manifest.jsonl`, `machine.db` (progress, trajectory, outbox), the lake |

## Local: Docker Compose for the tools

![Docker Compose](media/diagrams/deployment-compose.png)

- **Containers hold the services without a GPU:** object store, explorer API and UI, Postgres, optional Langfuse.
- **The host keeps GPU work:** Docker on macOS has no MPS, so workers and Ollama stay native; containers reach them
  at `host.docker.internal`.
- **Configuration is environment only:** `LAKE_ENDPOINT`, `LLM_API`, the LLM base URL, `STUDIO_PROJECTS`. Secrets come
  from env files mounted at run time, never baked into images.
- **Steps:**
  1. Done: `tools/docker/studio/` (the engine, `just`, non-root, every version an `ARG`, base images by digest) and
     `tools/docker/explorer/` (plus CPU torch for ANN search). No entrypoint: each deployment runs a `just` recipe.
  2. Done: `tools/docker/compose.yaml`; `just up` / `just down`. State stays in host folders.
  3. Next: Postgres and Langfuse services, health checks.

## Cluster: Helm

![Cluster with Helm](media/diagrams/deployment-helm.png)

- Chart `tools/k8s/helm/nonsensical-studio` (today: object store and explorer; `just up-k8s`): `api`, one worker Deployment per model family (GPU via `nvidia.com/gpu`
  limits and a `nodeSelector`), vLLM, object store, Postgres, a relay.
- **Images:** one CPU image for API, relay and render; one CUDA image per worker family with its own pinned torch.
  The worker contract stays the same: arguments in, one JSON line out.
- **Weights:** a persistent volume, filled once by a Job that checks `ALLOWED_LICENCES`.
- **CI:** `helm lint`, `helm template`, then an install of the CPU services on kind.
- **GPU backends:** the cluster, or Modal behind the same worker contract.
- **Any hardware:** workers pick an NVIDIA GPU, then an Apple GPU, then the CPU. The image picks the torch build
  (CUDA or CPU); Helm values set `STUDIO_DEVICE`, `STUDIO_BATCH`, `STUDIO_LOADER_WORKERS` and `STUDIO_THREADS`.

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
   `domain/agent/policy.py` and the budgets run unchanged; `trajectory_steps` in `machine.db` is the step table.
5. **Fairness:** a quota and budget per user and run, priority lanes (previews before full renders), GPU workers
   scaled on queue depth (KEDA), one heavy model per GPU.

**Worth building now:** persist `job_runner.Jobs` in SQLite, so jobs and agent runs survive a restart.
