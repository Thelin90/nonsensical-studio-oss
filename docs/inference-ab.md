# Inference A/B: faster Wan takes (one animal shot)

![How a profile is compared](media/diagrams/inference-ab-overview.png)

Owner asks: optimise inference time, run local first, then judge free Google compute (Kaggle T4/TPU).
Same still (an animal running at the camera through a smoky scene), same motion prompt, same gate + judge.
Profiles live in `config.ANIMATE_PROFILES`; run one with `just animate <topic> 5 --profile <name>`.

| Profile | What | Steps × passes | Size / fps | Minutes per take | Gate | Judge | Owner |
|---|---|---|---|---|---|---|---|
| base | Wan2.2 TI2V-5B, FirstBlockCache 0.05 | 40 × 2 (CFG) | 704×1280 / 24 | **55.7** (3,339 s, swap 14 of 15 GB) | gate pass (restyle 0.28, drift 0.905, aesthetic 6.31, sharpness 0.50) | **judge fail**: ears grow wider and stick out, coat more saturated by the last frame; by eye the animal reads the same, so owner to rule | |
| fastwan | FastWan2.2-TI2V-5B (DMD), our DMD sampler | 3 × 1 | 704×1280 / 24 | **6.2** (372 s) | pass with run-at-camera limits | **fail both**: the animal becomes another animal from frame 2 | motion liked; "does not look terrible" |
| fastwan-anchor | FastWan from the still noised to t=757 (one-frame latent repeated) | 2 × 1 | 704×1280 / 24 | 5.3 with memory free (seed 1: ~33, swap-bound) | gate **fail** both: restyle 23.1, 33.2 | by eye: still repainted glossy, animal redrawn with new markings | |
| fastwan-anchor-video | same, start latent = still VAE-encoded as a frozen clip | 2 × 1 | 704×1280 / 24 | 5.8 | restyle **20.1** fail | repainted, motion mostly gone | |
| fastwan-anchor-low | 1 step from the frozen-clip latent at t=522 | 1 × 1 | 704×1280 / 24 | 5.2 | restyle 13.1 ok, **motion 0.03 fail** | frozen; still the redrawn animal from frame 1 | |
| a14b | Wan2.2 I2V-A14B Q4_K_M GGUF + Lightning 4-step I2V LoRA, ffmpeg upscale + interpolate | 4 × 1 | 480×832 / 16 → 704×1280 / 24 | **10.4** (624 s) + 1.7 scoring | grow 2.16 (run-at-camera limit 12 ok), restyle 0.02, sharpness 0.32 (upscaled) | **fail**: animal grows leggier with a longer muzzle by the last frames; intruder | |

## Findings
- **FastWan is 7–10× faster but does not hold the still.** It was distilled for text-to-video; given the still as the
  first latent frame it keeps the layout but re-draws the subject (frames 0→5 morph into a brighter, more saturated
  picture, and the judge sees a different animal by the last frame on both seeds). Not usable for paint-first shots.
  It could still serve shots without a recurring subject (sky, smoke, a flag), untested.
- **Gate:** a subject running at the camera grows 6–8×, and a red-brown animal trips the red "regrowth" check meant for
  a missing head. `animate.json` "gate" now takes `max_grow`, `max_regrowth` and `min_shrink` per shot.
- **Owner (2026-12-13):** FastWan's motion is good, and its speed could allow longer videos. Next: image-anchored
  variants. The gate now fails a repaint itself (`restyle`: saturation change over frames 0-6;
  FastWan +30, base takes 0.3-5.8), instead of relying on the judge alone.
- **A14B + Lightning (2026-12-13):** GGUF Q4_K_M loads fine on diffusers 0.43 (no meta-tensor error), 10.4 min a
  take at 480p, 5.3x faster than base. It keeps the watercolour and colours (restyle 0.02) and the animal's face for
  most of the clip, but stretches it into a leggier, longer-muzzled animal by the end, and the upscale is soft
  (sharpness 0.32 vs the still). Closer than FastWan, not yet a replacement for base on the subject shots.
- **A14B at 576x1024 (2026-12-25, `a14b-576`):** a walking figure's free hand changed shape frame to frame at 480p.
  Same still, prompt and seed: 576x1024 scored sharpness 167 vs 124 and body jitter (p99 second difference) 157 vs
  166, with a calmer hand; 8 steps at 480p was worse (188). 15 min of sampling a take. One seed: confirm on more.
- **fastwan-anchor (one-frame latent repeated, t=757):** still repainted (restyle 22, glossy, another animal), so the
  start latent alone does not hold the style at 2 steps. Next: `fastwan-anchor-video`, the still VAE-encoded as a
  frozen clip (the latent the video VAE gives a static scene), queued. Its time was swap-bound (33 min vs 6.2 for
  plain FastWan when memory was free), so speed numbers need a quiet machine.
- **Gate now catches the repaint itself:** both anchored takes failed on restyle (23.1, 33.2) before the judge ran.
- **The judge also failed the base take** (ears widen, coat more saturated). No profile has passed the judge on this
  shot yet; by eye base keeps the animal. Owner to rule whether the judge is too strict on ears (a label either way
  calibrates it).
- **FastWan verdict (2026-12-13, 5 variants):** however it starts (noise, the noised still at t=757 or 522, one-frame
  or frozen-clip latent) it redraws the animal with new markings from frame 1; less noise only trades the repaint for no
  motion. The bias is in the distilled weights, so it is out for shots with a recurring subject unless fine-tuned on
  our own approved takes (later, with the preference data). It may still serve subject-free shots.
- **A14B + Lightning is the fast path to pursue:** it keeps the painting; next tests are native 704x1280 (fix the
  softness) and more seeds for identity, with the gate + judge + owner's eye. Owner (2026-12-13): "promising in
  terms of motion".
- **Owner verdict (2026-12-13): "the videos look great"** for both the base and the A14B take (labelled `good` in
  the manifest). The judge was too strict on perspective (lesson approach-is-not-shape-change). With the owner's
  OK on its motion and 5.3x the speed, A14B + Lightning is the candidate default for v3; its softness at 480p is the
  next thing to fix (native 704x1280 test).

## Next to measure

Each A/B: same shot, still, prompt and seeds 1-3, on a quiet machine (no other model loaded). Compare
`just wan-profile` (median seconds per step and phase, peak swap, GB swapped out), the gate scores, the judge and the
owner's eye. Every take logs its profile to `logs/wan_profile.jsonl`, failed ones too.

1. **One expert in memory** (`--profile a14b-576-1x` vs `a14b-576`): ~10 GB of weights instead of ~19 GB. Expect
   less swap and faster steps with frames that match the baseline closely (same weights, seeds and schedule).
2. **Fewer frames + interpolation:** generate at 12 fps and interpolate to 24; check motion smoothness by eye.
3. **CFG only on early steps, or another distilled LoRA:** fewer model calls per step; watch identity and motion.
4. **Step caching** (TeaCache, PAB, FasterCache): skip near-identical transformer work between steps; watch detail.
5. **A long-lived worker:** load the weights once per shot's takes; compare `load` seconds per take.
