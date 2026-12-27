# The lake explorer image: the studio image plus CPU torch for the CLIP text worker behind ANN search.
# Mount the host's Hugging Face cache read-only at /home/studio/.cache/huggingface; the worker loads its weights from there.
FROM studio

ARG TORCH_VERSION=2.15.0
ARG TRANSFORMERS_VERSION=5.27.0
ARG ACCELERATE_VERSION=1.16.0

ENV VIDEO_GEN_DIR=/app \
    HF_HUB_OFFLINE=1

USER root
RUN uv pip install --python /app/.venv/bin/python \
      torch==${TORCH_VERSION} \
      transformers==${TRANSFORMERS_VERSION} \
      accelerate==${ACCELERATE_VERSION}
USER studio
