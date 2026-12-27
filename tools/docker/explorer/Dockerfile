# The lake explorer image: the studio image plus a CPU torch venv for the CLIP text worker behind ANN search.
# The worker runs in its own venv, as on the Mac (config.VIDEO_GEN_DIR). Its packages: requirements.txt, hash-pinned.
# Mount the host's Hugging Face cache read-only at /home/studio/.cache/huggingface; the worker loads its weights there.
FROM studio

ENV VIDEO_GEN_DIR=/opt/clip \
    HF_HUB_OFFLINE=1

USER root
COPY requirements.txt /opt/clip/requirements.txt
RUN uv venv /opt/clip/.venv --python /usr/local/bin/python3.12 && \
    uv pip install --python /opt/clip/.venv/bin/python --torch-backend cpu --require-hashes -r /opt/clip/requirements.txt
USER studio
