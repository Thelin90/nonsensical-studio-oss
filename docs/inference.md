# Inference in workers

![How a worker runs a model](media/diagrams/inference.png)

Every model runs in a worker (`adapters/**/*_worker.py`) in its own virtual environment. Workers only run models;
nothing in them trains. These rules make them fast, light on memory and portable.

## Any hardware

`adapters/project/torch_runtime.py` picks the hardware once per process. The choice itself is pure and tested
(`domain/project/hardware.py`).

| Present | `DEVICE` | `HALF` | DataLoader default |
|---|---|---|---|
| NVIDIA GPU | `cuda` | bf16 (fp16 on older cards) | up to 4 loader processes, pinned memory |
| Apple GPU | `mps` | fp16 | decode in line (`num_workers=0`) |
| CPU only | `cpu` | fp32 | up to 4 loader processes on Linux |

- Override each choice with `STUDIO_DEVICE`, `STUDIO_BATCH`, `STUDIO_LOADER_WORKERS` and `STUDIO_THREADS`.
- The Docker image picks the torch build (CUDA or CPU). Helm values set the variables per machine.
- A worker uses `DEVICE`, `HALF`, `loader()`, `free()` and `sync()`, and names no device itself.

## `torch.inference_mode()` instead of `torch.no_grad()`

Both turn off gradient recording. `inference_mode` also skips the bookkeeping autograd would need later.

| | `no_grad` | `inference_mode` |
|---|---|---|
| Records the graph for backward | no | no |
| Bumps each tensor's version counter on in-place writes | yes | no |
| Tracks views of tensors for autograd | yes | no |
| Tensors it creates can enter autograd later | yes | no: they are inference tensors |
| Cost per operation | small overhead | the least overhead |

Why workers use it:

- A worker never calls `backward()`, so the skipped bookkeeping is pure saving: less time per operation and less
  memory per tensor. It matters most in many small operations, such as per-frame scoring loops.
- It states the intent: this code only infers.

What it means for the code:

- Wrap every forward pass: `with torch.inference_mode(): out = model(**inputs)`.
- Use the outputs as values: to the CPU, into numpy, into JSON.
- An output that must later be changed in place outside the block, or used in a gradient, needs `.clone()` first
  (PyTorch raises an error otherwise).
- Training code keeps normal gradients. Its evaluation passes may use `inference_mode` when the results are only
  measured and logged.
- `model.eval()` is a separate switch: it sets dropout and normalisation layers to inference behaviour. Call both.

## Batching

- Many items go through a `Dataset` and a `DataLoader` with `loader(batch)`: one forward per batch, input order
  kept by writing each result to its input index.
- Results move to the CPU once per batch; no `.item()` or `.cpu()` per item, since each one waits for the GPU.
- Single-input workers (one still, one clip) stay plain.
- Measured on an Apple GPU: embeddings for 140 stills went from 25.8 s to 5.3 s, a likeness check of 30 stills from
  44.5 s to 9.9 s, with equal outputs.

## Precision, attention and memory

- `HALF` where outputs stay within tolerance of fp32; a worker whose scores must stay identical keeps fp32.
- SDPA attention: `attn_implementation="sdpa"`.
- `free()` between heavy stages, such as between two expert models and before the video decode.
- A fixed seed for anything sampled, so old and new runs compare.

## Memory and serving

The Mac has one pool of memory for every model, so a model that starts beside another swaps both in and out. A Wan
take that started that way swapped out 78 GB and spent 149 s a step.

- **Admission:** before Wan, Qwen-Edit or FLUX starts, `adapters/project/memory.admit` checks free memory against
  the model's peak (`config.MODEL_MEMORY`) plus 3 GB. If it does not fit, the warm vision model is unloaded and the
  job waits until it fits. A model larger than the machine starts with everything else unloaded.
- **Warm vision model:** Ollama keeps qwen3-vl loaded between the agent's calls. Admission unloads it only when a
  heavy model needs the room.
- **Measured per call:** every trace span records `swap_out_gb`, the swap that call cost. `just perf` prints the
  median seconds, load, compute stages and swap per kind of call.

## Where the time goes

Every model call is a span in `logs/traces.jsonl` with its total `seconds` and its `stages`. For the vision model,
these are Ollama's own `load`, `prompt_eval` and `eval` times. For an image edit, they are the denoise time from
mflux's progress bar, and the rest of `seconds` is loading and saving. Read them before changing how a model is
kept loaded or batched.

## Changing a worker

Run the old and the new worker on the same real inputs, compare outputs within a stated tolerance and time both.
Put the table in the PR.
