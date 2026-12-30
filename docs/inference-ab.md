# Inference A/B, Faster Wan Takes

![How a profile is compared](media/diagrams/inference-ab-overview.png)

Here I compare ways to make Wan takes faster on one shot, an animal running at the camera through smoke. Every row
uses the same still, motion prompt, gate and judge. The profiles live in `config.ANIMATE_PROFILES`.

```bash
just animate <topic> 5 --profile <name>
```

| Profile | What | Min per take | Result |
|---|---|---|---|
| base | TI2V-5B, 40 steps with CFG, 704x1280 | 55.7 | gate pass, judge fail on wider ears, the owner liked it |
| fastwan | FastWan DMD, 3 steps | 6.2 | the animal becomes another animal from frame 2 |
| fastwan-anchor | FastWan from the noised still, 2 steps | 5.3 | repainted glossy, restyle 23.1 and 33.2 |
| fastwan-anchor-video | the still encoded as a frozen clip | 5.8 | repainted, restyle 20.1, motion mostly gone |
| fastwan-anchor-low | 1 step from the frozen clip | 5.2 | frozen, motion 0.03 |
| a14b | A14B Q4 GGUF + Lightning, 4 steps, 480p upscaled | 10.4 | keeps the painting, a bit leggier by the end, the owner liked it |

# What I Found

* **FastWan does not hold the still.** It was distilled for text-to-video, and however I start it, it redraws the
  subject from frame 1. Less noise only trades the repaint for no motion, so it is out for shots with a recurring
  subject. It may still work for a sky, smoke or a flag.
* **The gate catches a repaint by itself.** `restyle` is the saturation change over frames 0–6. FastWan scored +30
  and base takes 0.3–5.8.
* **The gate needs limits per shot.** A subject running at the camera grows 6–8x, so `animate.json` takes
  `max_grow`, `max_regrowth` and `min_shrink` per shot.
* **A14B + Lightning won.** It is 5.3x faster than base and keeps the watercolour (restyle 0.02). The owner said "the
  videos look great" for both, so it became the default.
* **576x1024 beats 480p** (`a14b-576`). A walking figure's hand stopped changing shape, with sharpness 167 vs 124.
  8 steps at 480p was worse.
* `NOTE!` Speed numbers need a quiet machine. One FastWan take took 33 min while swapping, against 6.2 with free memory.

# Next To Measure

Same shot, still, prompt and seeds 1–3 on a quiet machine, compared with `just wan-profile`, the gate, the judge and
the owner's eye.

1. One expert in memory (`a14b-576-1x`), about 10 GB of weights instead of 19.
2. 12 fps with interpolation to 24.
3. CFG only on early steps, or another distilled LoRA.
4. Step caching (TeaCache, PAB, FasterCache).
5. A long-lived worker that loads the weights once per shot.
