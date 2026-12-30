# Deployment

In this doc I go through how the studio runs today, how the tools run in Docker, and how I plan to take it to a
cluster with Helm and many requests. We build it in small PRs, and the generation stays local until hosting starts.

![From one Mac to a cluster](media/diagrams/deployment-overview.png)

# Today

* The object store (VersityGW) runs with `just up` as the `lake-s3` container, or with `just lake-server` without Docker.
* The lake explorer and the jobs API run with `just up` as the `explorer` container, or with `just lake-ui` on the host.
* The LLM and VLM run in Ollama on the host. vLLM works too, through `LLM_API="openai"`.
* Wan, FLUX, Qwen-Image-Edit and Chatterbox run as `*_worker.py` in their own venvs, on Apple MPS.
* The state lives in `takes/manifest.jsonl`, `machine.db` (progress, trajectory, outbox) and the lake.

# Docker Compose For The Tools

![Docker Compose](media/diagrams/deployment-compose.png)

The containers hold the services that need no GPU: the object store, the explorer API and UI, and later Postgres and
Langfuse. The GPU work stays on the host, since Docker on macOS has no MPS. The containers reach the workers and
Ollama at `host.docker.internal`.

Configuration is environment only: `LAKE_ENDPOINT`, `LLM_API`, the LLM base URL and `STUDIO_PROJECTS`. Secrets come
from env files mounted at run time, and they are never baked into an image.

Where we are:

* Done: `tools/docker/studio/` (the engine and `just`, non-root, every version an `ARG`, base images by digest) and
  `tools/docker/explorer/` (plus CPU torch for the ANN search). There is no entrypoint, each deployment runs a `just`
  recipe.
* Done: `tools/docker/compose.yaml` with `just up` and `just down`. The state stays in host folders.
* Next: Postgres and Langfuse services, and health checks.

# Cluster With Helm

![Cluster with Helm](media/diagrams/deployment-helm.png)

The chart lives in `tools/k8s/helm/nonsensical-studio`. Today it holds the object store and the explorer
(`just up-k8s`). Later it gets an `api`, one worker Deployment per model family (GPU through `nvidia.com/gpu` limits
and a `nodeSelector`), vLLM, Postgres and a relay.

* **Images**: one CPU image for the API, relay and render, and one CUDA image per worker family with its own pinned
  torch. The worker contract stays the same, arguments in and one JSON line out.
* **Weights**: a persistent volume, filled once by a Job that checks `ALLOWED_LICENCES`.
* **CI**: `helm lint`, `helm template`, then an install of the CPU services on kind.
* **GPU backends**: the cluster, or Modal behind the same worker contract.
* **Any hardware**: a worker picks an NVIDIA GPU, then an Apple GPU, then the CPU. The image picks the torch build
  (CUDA or CPU), and the Helm values set `STUDIO_DEVICE`, `STUDIO_BATCH`, `STUDIO_LOADER_WORKERS` and `STUDIO_THREADS`.

# Many Requests With A Transactional Outbox

We build this once we host, but the shape is fixed now so the code can grow into it.

1. **Accept**: the API writes the request row and an `outbox` event in one Postgres transaction, then returns 202 with
   a request id. The jobs API keeps its shape, so you poll `GET /api/jobs/{id}` or follow its server-sent events.
2. **Relay**: it reads `outbox` in order and publishes to the queue (Redis Streams or NATS locally, SQS when hosted),
   one topic per stage: still, edit, animate, judge and render. It marks each event as sent, so delivery is at least
   once.
3. **Work**: each worker takes a lease (a visibility timeout), retries with backoff, and moves a message to a
   dead-letter topic after N tries. Idempotency keys make a redelivery harmless: the `take_id`, or shot + seed + still
   hash for a take. The result and the next event commit in one transaction through the same outbox.
4. **The agent becomes a saga**: every tool call is a persisted step, so a stopped run carries on from its last step.
   `domain/agent/policy.py` and the budgets run as they are, and `trajectory_steps` in `machine.db` is the step table.
5. **Fairness**: a quota and a budget per user and run, priority lanes (previews before full renders), GPU workers
   scaled on queue depth (KEDA), and one heavy model per GPU.

`NOTE!` Worth building now: keep `job_runner.Jobs` in SQLite, so jobs and agent runs survive a restart.
