# Deployment

Here I go through how the studio runs today, how the tools run in Docker, and how I plan to take it to a cluster.
The generation stays local until hosting starts.

![From one machine to a cluster](media/diagrams/deployment-overview.png)

# In Short

* Today the GPU work runs on the host, and `just up` runs the lake and explorer in Docker.
* `just up-k8s` runs the same services as a Helm release.
* Hosting later uses a transactional outbox and the agent as a saga.

# Today

* The object store (VersityGW) and the lake explorer run in Docker with `just up`, or on the host with
  `just lake-server` and `just lake-ui`.
* The LLM runs in Ollama on the host, or in vLLM through `LLM_API="openai"`.
* Wan, FLUX, Qwen-Image-Edit and Chatterbox run as workers in their own venvs, on whichever GPU the host has.
* The state lives in `takes/manifest.jsonl`, `machine.db` and the lake.

# Docker Compose

![Docker Compose](media/diagrams/deployment-compose.png)

The containers hold the services that need no GPU. The GPU work stays on the host, since Docker on macOS has no GPU and
on Linux it needs the NVIDIA toolkit, and the containers reach it at `host.docker.internal`. Configuration comes from the environment, and secrets from env
files mounted at run time, never baked into an image.

`tools/docker/studio/` holds the engine and `just` (non-root, every version an `ARG`, base images by digest), and
`tools/docker/explorer/` adds CPU torch for the ANN search. There is no entrypoint, each deployment runs a `just`
recipe. Postgres, Langfuse and health checks come next.

# Helm

![Cluster with Helm](media/diagrams/deployment-helm.png)

The chart in `tools/k8s/helm/nonsensical-studio` holds the object store and the explorer today (`just up-k8s`).
Later it gets an API, one worker Deployment per model family with `nvidia.com/gpu` limits, vLLM, Postgres and a relay.

* One CPU image for the API, relay and render, and one CUDA image per worker family with its own pinned torch. The
  worker contract stays the same, arguments in and one JSON line out.
* The weights sit on a persistent volume, filled once by a Job that checks `ALLOWED_LICENCES`.
* CI runs `helm lint`, `helm template` and an install of the CPU services on kind.
* A worker picks an NVIDIA GPU, then an Apple GPU, then the CPU, and Helm values set `STUDIO_DEVICE` and friends.

# Many Requests With A Transactional Outbox

We build this once we host, but the shape is fixed now so the code can grow into it.

1. The API writes the request and an `outbox` event in one Postgres transaction and returns 202 with a request id.
2. A relay reads `outbox` in order and publishes to a queue, one topic per stage, at least once.
3. Each worker takes a lease, retries with backoff, and sends a message to a dead-letter topic after N tries.
   Idempotency keys (the `take_id`, or shot + seed + still hash) make a redelivery harmless.
4. The agent becomes a saga. Every tool call is a persisted step in `trajectory_steps`, so a stopped run carries on.
5. Each user and run gets a quota, previews go before full renders, and GPU workers scale on queue depth (KEDA).

`NOTE!` Worth building now is keeping `job_runner.Jobs` in SQLite, so jobs survive a restart.
