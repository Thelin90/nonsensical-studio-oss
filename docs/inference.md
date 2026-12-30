# Inference In Workers

![How a worker runs a model](media/diagrams/inference.png)

# In Short

* Every model runs in a worker in its own venv and prints one JSON line.
* A worker takes `DEVICE`, `HALF`, `loader()` and `free()` from `adapters/project/torch_runtime.py`.
* Heavy models start only once they fit in memory (`adapters/project/memory.py`).
* `just perf` shows time and swap per kind of call.

Every model runs in a worker (`adapters/**/*_worker.py`) in its own virtual environment, and the workers only run
models, they never train. These are the rules we follow so they stay fast, light on memory and portable.

# Any Hardware

`adapters/project/torch_runtime.py` picks the hardware once per process, from a pure and tested function in
`domain/project/hardware.py`.

| Present | `DEVICE` | `HALF` | DataLoader default |
|---|---|---|---|
| NVIDIA GPU | `cuda` | bf16 (fp16 on older cards) | up to 4 loader processes, pinned memory |
| Apple GPU | `mps` | fp16 | decode in line |
| CPU only | `cpu` | fp32 | up to 4 loader processes on Linux |

`STUDIO_DEVICE`, `STUDIO_BATCH`, `STUDIO_LOADER_WORKERS` and `STUDIO_THREADS` override each choice. A worker uses
`DEVICE`, `HALF`, `loader()`, `free()` and `sync()` and never names a device itself.

# `torch.inference_mode()`

We wrap every forward pass in `torch.inference_mode()` together with `model.eval()`. It turns off gradients like
`no_grad`, and also skips the version counters and view tracking autograd would need later. A worker never calls
`backward()`, so that is pure saving, most of all in many small operations like per-frame scoring.

An output you change in place outside the block, or use in a gradient, needs a `.clone()` first.

# Batching

Many items go through a `Dataset` and a `DataLoader`, one forward per batch, with each result written back to its
input index. Results move to the CPU once per batch, since each `.item()` waits for the GPU. Single-input workers stay
plain.

On an Apple GPU, with equal outputs, embeddings for 140 stills went from 25.8 s to 5.3 s and a likeness check of 30
stills from 44.5 s to 9.9 s.

# Precision And Memory

* `HALF` where outputs stay within tolerance of fp32, and fp32 where scores must stay identical
* SDPA attention with `attn_implementation="sdpa"`
* `free()` between heavy stages, for example between the two Wan experts and before the video decode
* A fixed seed for anything sampled, so old and new runs compare

# Memory And Serving

On a machine with one pool of memory, like an Apple GPU, a model that starts next to another swaps both. A Wan take that
started that way swapped out 78 GB and spent 149 s a step!

So before Wan, Qwen-Image-Edit or FLUX starts, `adapters/project/memory.admit` checks free memory against the model's
peak in `config.MODEL_MEMORY` plus 3 GB. If it does not fit, the warm vision model is unloaded and the job waits.
Ollama keeps qwen3-vl loaded between the agent's calls the rest of the time.

Every model call is a span in `logs/traces.jsonl` with its `seconds`, its `stages` (Ollama's `load`, `prompt_eval` and
`eval`, or mflux's denoise time) and `swap_out_gb`. To see the medians per kind of call

```bash
just perf
```

Please read them before you change how a model is kept loaded or batched.

# Changing A Worker

Run the old and the new worker on the same real inputs, compare the outputs within a stated tolerance, time both, and
put that table in the PR.
