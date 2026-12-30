# Inference In Workers

![How a worker runs a model](media/diagrams/inference.png)

Every model runs in a worker (`adapters/**/*_worker.py`) in its own virtual environment. The workers only run
models, nothing in them trains. Here I explain the rules we follow so they stay fast, light on memory and portable.

# Any Hardware

`adapters/project/torch_runtime.py` picks the hardware once per process. The choice itself is a pure, tested
function in `domain/project/hardware.py`.

| Present | `DEVICE` | `HALF` | DataLoader default |
|---|---|---|---|
| NVIDIA GPU | `cuda` | bf16 (fp16 on older cards) | up to 4 loader processes, pinned memory |
| Apple GPU | `mps` | fp16 | decode in line (`num_workers=0`) |
| CPU only | `cpu` | fp32 | up to 4 loader processes on Linux |

* You can override each choice with `STUDIO_DEVICE`, `STUDIO_BATCH`, `STUDIO_LOADER_WORKERS` and `STUDIO_THREADS`.
* The Docker image picks the torch build (CUDA or CPU), and the Helm values set the variables per machine.
* A worker uses `DEVICE`, `HALF`, `loader()`, `free()` and `sync()`, and never names a device itself.

# `torch.inference_mode()` Over `torch.no_grad()`

Both turn off gradient recording, but `inference_mode` also skips the bookkeeping autograd would need later: it
does not bump version counters on in-place writes and does not track views. A worker never calls `backward()`, so
that is a pure saving in time and memory, and it matters most in many small operations like per-frame scoring loops.
It also says clearly that this code only infers.

What it means for the code:

* Wrap every forward pass in `with torch.inference_mode():`, and call `model.eval()` too, since that is a separate
  switch for dropout and normalisation layers.
* Use the outputs as values: to the CPU, into numpy, into JSON.
* An output you must change in place outside the block, or use in a gradient, needs a `.clone()` first. PyTorch
  raises an error otherwise.
* Training code keeps normal gradients. Its evaluation passes can use `inference_mode` when the results are only
  measured and logged.

# Batching

* Many items go through a `Dataset` and a `DataLoader` with `loader(batch)`: one forward per batch, and each result is
  written to its input index, so the order is kept.
* Results move to the CPU once per batch. No `.item()` or `.cpu()` per item, since each one waits for the GPU.
* Workers with a single input (one still, one clip) stay plain.

Measured on an Apple GPU with equal outputs: embeddings for 140 stills went from 25.8 s to 5.3 s, and a likeness check
of 30 stills from 44.5 s to 9.9 s.

# Precision, Attention And Memory

* We use `HALF` where the outputs stay within tolerance of fp32. A worker whose scores must stay identical keeps fp32.
* SDPA attention with `attn_implementation="sdpa"`.
* `free()` between heavy stages, for example between two expert models and before the video decode.
* A fixed seed for anything sampled, so old and new runs compare.

# Memory And Serving

The Mac has one pool of memory for every model, so a model that starts next to another swaps both in and out. A Wan
take that started that way swapped out 78 GB and spent 149 s a step!

* **Admission**: before Wan, Qwen-Image-Edit or FLUX starts, `adapters/project/memory.admit` checks the free memory
  against the model's peak (`config.MODEL_MEMORY`) plus 3 GB. If it does not fit, the warm vision model is unloaded
  and the job waits until it fits. A model larger than the machine starts with everything else unloaded.
* **Warm vision model**: Ollama keeps qwen3-vl loaded between the agent's calls, and admission only unloads it when
  a heavy model needs the room.
* **Measured per call**: every trace span records `swap_out_gb`, the swap that call cost.

To see the median seconds, load, compute stages and swap per kind of call:

```bash
just perf
```

# Where The Time Goes

Every model call is a span in `logs/traces.jsonl` with its total `seconds` and its `stages`. For the vision model
these are Ollama's own `load`, `prompt_eval` and `eval` times. For an image edit it is the denoise time from mflux's
progress bar, and the rest of `seconds` is loading and saving. Please read them before you change how a model is
kept loaded or batched.

# Changing A Worker

Run the old and the new worker on the same real inputs, compare the outputs within a stated tolerance, and time
both. Put that table in the PR.
