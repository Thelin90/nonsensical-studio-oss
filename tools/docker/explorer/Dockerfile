# The lake explorer image: the studio image plus a CPU torch venv for the CLIP text worker behind ANN search.
# The worker runs in its own venv, as on the Mac (config.VIDEO_GEN_DIR); its versions are in uv.lock here.
# Mount the host's Hugging Face cache read-only at /home/studio/.cache/huggingface; the worker loads its weights there.
FROM studio

ENV VIDEO_GEN_DIR=/opt/clip \
    HF_HUB_OFFLINE=1

USER root
WORKDIR /opt/clip
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --python /usr/local/bin/python3.12
USER studio
WORKDIR /work
