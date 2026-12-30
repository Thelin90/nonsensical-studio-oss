# Inference A/B: Faster Wan Takes

![How a profile is compared](media/diagrams/inference-ab-overview.png)

Here I compare ways to make Wan takes faster on one animal shot, locally first. Every row uses the same still (an
animal running at the camera through a smoky scene), the same motion prompt, and the same gate and judge. The
profiles live in `config.ANIMATE_PROFILES`, and you run one like this:

```bash
just animate <topic> 5 --profile <name>
```

| Profile | What | Steps × passes | Size / fps | Minutes per take | Gate | Judge | Owner |
|---|---|---|---|---|---|---|---|
| base | Wan2.2 TI2V-5B, FirstBlockCache 0.05 | 40 × 2 (CFG) | 704×1280 / 24 | **55.7** (3,339 s, swap 14 of 15 GB) | gate pass (restyle 0.28, drift 0.905, aesthetic 6.31, sharpness 0.50) | **judge fail**: ears grow wider and stick out, coat more saturated by the last frame; by eye the animal reads the same, so owner to rule | |
| fastwan | FastWan2.2-TI2V-5B (DMD), our DMD sampler | 3 × 1 | 704×1280 / 24 | **6.2** (372 s) | pass with run-at-camera limits | **fail both**: the animal becomes another animal from frame 2 | motion liked; "does not look terrible" |
| fastwan-anchor | FastWan from the still noised to t=757 (one-frame latent repeated) | 2 × 1 | 704×1280 / 24 | 5.3 with memory free (seed 1: ~33, swap-bound) | gate **fail** both: restyle 23.1, 33.2 | by eye: still repainted glossy, animal redrawn with new markings | |
| fastwan-anchor-video | same, start latent = still VAE-encoded as a frozen clip | 2 × 1 | 704×1280 / 24 | 5.8 | restyle **20.1** fail | repainted, motion mostly gone | |
| fastwan-anchor-low | 1 step from the frozen-clip latent at t=522 | 1 × 1 | 704×1280 / 24 | 5.2 | restyle 13.1 ok, **motion 0.03 fail** | frozen; still the redrawn animal from frame 1 | |
| a14b | Wan2.2 I2V-A14B Q4_K_M GGUF + Lightning 4-step I2V LoRA, ffmpeg upscale + interpolate | 4 × 1 | 480×832 / 16 → 704×1280 / 24 | **10.4** (624 s) + 1.7 scoring | grow 2.16 (run-at-camera limit 12 ok), restyle 0.02, sharpness 0.32 (upscaled) | **fail**: animal grows leggier with a longer muzzle by the last frames; intruder | |

# What I Found

* **FastWan is 7–10x faster, but it does not hold the still.** It was distilled for text-to-video, so given the
  still it keeps the layout and redraws the subject. I tried five ways to start it (noise, the noised still at t=757
  or 522, a one-frame or a frozen-clip latent) and every one redraws the animal with new markings from frame 1. Less
  noise only trades the repaint for no motion. The bias sits in the distilled weights, so FastWan is out for shots
  with a recurring subject, unless we fine-tune it on our own approved takes later. It may still work for shots
  without a subject (sky, smoke, a flag).
* **The gate catches a repaint by itself now.** `restyle` is the saturation change over frames 0–6: FastWan scored
  +30, the base takes 0.3–5.8, and both anchored takes failed on it (23.1 and 33.2) before the judge even ran.
* **The gate needed limits per shot.** A subject running at the camera grows 6–8x, and a red-brown animal trips the
  red regrowth check meant for a missing head. So `animate.json` "gate" takes `max_grow`, `max_regrowth` and
  `min_shrink` per shot.
* **A14B + Lightning is the fast path.** The GGUF Q4_K_M loads fine on diffusers 0.43, and a take is 10.4 min at
  480p, 5.3x faster than base. It keeps the watercolour and the colours (restyle 0.02) and the animal's face for most
  of the clip. The owner said "the videos look great" for both the base and the A14B take (2026-12-13), and the judge
  was too strict on perspective (lesson approach-is-not-shape-change). So A14B + Lightning became the default.
* **576x1024 beats 480p** (`a14b-576`, 2026-12-25). At 480p a walking figure's free hand changed shape frame to frame.
  With the same still, prompt and seed, 576x1024 scored sharpness 167 vs 124 and body jitter 157 vs 166, with a
  calmer hand. 8 steps at 480p was worse (188). It takes 15 min of sampling a take, on one seed so far.
* `NOTE!` Speed numbers need a quiet machine. `fastwan-anchor` took 33 min when it was swapping, against 6.2 for plain
  FastWan with free memory.

# Next To Measure

Each A/B uses the same shot, still, prompt and seeds 1–3, on a quiet machine with no other model loaded. We compare
`just wan-profile` (median seconds per step and phase, peak swap, GB swapped out), the gate scores, the judge and
the owner's eye. Every take logs its profile to `logs/wan_profile.jsonl`, failed ones too.

1. **One expert in memory** (`--profile a14b-576-1x` vs `a14b-576`): about 10 GB of weights instead of 19 GB. I
   expect less swap and faster steps with frames close to the baseline.
2. **Fewer frames and interpolation**: generate at 12 fps and interpolate to 24, then check the motion by eye.
3. **CFG only on early steps, or another distilled LoRA**: fewer model calls per step, watching identity and motion.
4. **Step caching** (TeaCache, PAB, FasterCache): skip near-identical transformer work between steps, watching detail.
5. **A long-lived worker**: load the weights once for all of a shot's takes, and compare `load` seconds per take.
