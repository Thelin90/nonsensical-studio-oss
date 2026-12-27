# The studio image: the engine at the workspace's pinned tag, the lake explorer, and a CPU venv for the CLIP text
# worker (ANN search). Built from the workspace folder: only pyproject.toml and uv.lock enter the build.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM python:3.12.13-slim@sha256:229a2c5bfa27522db7815ea81f9bed70af17ccb9de9fc7ad142b1877b5830d36
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
# config.VIDEO_GEN_DIR is ~/code/video-gen: the text worker's venv, CPU torch (same versions as the Mac's)
RUN uv venv /root/code/video-gen/.venv --python 3.12 \
 && uv pip install --python /root/code/video-gen/.venv/bin/python --index-url https://download.pytorch.org/whl/cpu \
      torch==2.15.0 \
 && uv pip install --python /root/code/video-gen/.venv/bin/python transformers==5.27.0 accelerate==1.16.0 pillow==13.0.0
ENV PATH=/app/.venv/bin:$PATH STUDIO_HOME=/work HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
WORKDIR /work
ENTRYPOINT ["python", "-m", "nonsensical_studio"]
