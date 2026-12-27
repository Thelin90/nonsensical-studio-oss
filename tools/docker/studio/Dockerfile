# The studio image: the workspace's pinned engine and `just`. No command: each deployment says which recipe runs.
# Built from the workspace folder (only pyproject.toml and uv.lock enter) plus this folder as the `tools` context.
ARG UV_VERSION=0.14.0
ARG UV_DIGEST=sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f
ARG PYTHON_VERSION=3.12.13
ARG PYTHON_DIGEST=sha256:229a2c5bfa27522db7815ea81f9bed70af17ccb9de9fc7ad142b1877b5830d36

FROM ghcr.io/astral-sh/uv:${UV_VERSION}@${UV_DIGEST} AS uv
FROM python:${PYTHON_VERSION}-slim@${PYTHON_DIGEST}

ARG GIT_VERSION=1:2.47.3-0+deb13u1
ARG JUST_VERSION=1.40.0-1+b1

ENV PATH=/app/.venv/bin:$PATH \
    STUDIO_PY=/app/.venv/bin/python \
    STUDIO_HOME=/work \
    JUST_JUSTFILE=/app/justfile \
    JUST_WORKING_DIRECTORY=/work \
    PYTHONUNBUFFERED=1

COPY --from=uv /uv /usr/local/bin/uv

RUN apt-get update && \
    apt-get -y install --no-install-recommends git=${GIT_VERSION} && \
    apt-get -y install --no-install-recommends just=${JUST_VERSION} && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock ./
# torch, triton and CUDA come in through the voice dependencies (misaki[en]); voice runs on the host, so skip them
RUN skip=$(uv export --frozen --no-hashes --no-dev | grep -oE '^(torch|triton|nvidia-[a-z0-9-]+|cuda-[a-z0-9-]+)==' \
      | sed 's/==$//; s/^/--no-install-package /') && \
    uv sync --frozen --no-dev --no-install-project $skip
COPY --from=tools justfile /app/justfile

RUN useradd --create-home --uid 1000 studio
USER studio
WORKDIR /work
