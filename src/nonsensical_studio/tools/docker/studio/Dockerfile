# The studio image: the workspace's pinned engine plus CPU torch for the CLIP text search.
# Built from the workspace folder; only pyproject.toml and uv.lock enter the build.
ARG UV_VERSION=0.14.0
ARG UV_DIGEST=sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f
ARG PYTHON_VERSION=3.12.13
ARG PYTHON_DIGEST=sha256:229a2c5bfa27522db7815ea81f9bed70af17ccb9de9fc7ad142b1877b5830d36

FROM ghcr.io/astral-sh/uv:${UV_VERSION}@${UV_DIGEST} AS uv
FROM python:${PYTHON_VERSION}-slim@${PYTHON_DIGEST}

ARG GIT_VERSION=1:2.47.3-0+deb13u1
ARG TORCH_VERSION=2.15.0
ARG TRANSFORMERS_VERSION=5.27.0
ARG ACCELERATE_VERSION=1.16.0

ENV PATH=/app/.venv/bin:$PATH \
    VIDEO_GEN_DIR=/app \
    STUDIO_HOME=/work \
    HF_HUB_OFFLINE=1 \
    PYTHONUNBUFFERED=1

COPY --from=uv /uv /usr/local/bin/uv

RUN apt-get update && \
    apt-get -y install --no-install-recommends git=${GIT_VERSION} && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project && \
    uv pip install --python .venv/bin/python \
      torch==${TORCH_VERSION} transformers==${TRANSFORMERS_VERSION} accelerate==${ACCELERATE_VERSION}

WORKDIR /work
ENTRYPOINT ["python", "-m", "nonsensical_studio"]
