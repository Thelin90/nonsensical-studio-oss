"""The metric gate: thresholds that reject a take, and the ranking of those that pass."""

from nonsensical_studio.models.animation.clip_score import ClipScore

# Measured on 19 owner-labelled takes of a subject missing its head, labels "SUBJECT with its PART" vs "missing its
# PART": good takes 0.00-0.12, the part growing back 0.16-0.28 (3 of 4; one stays at 0.01); regrowth up to 0.011.
# Drift alone cannot tell "it turned around" (0.849) from "a part grew" (0.840), so it only guards against melting.
MAX_REGROWTH = 0.002
MAX_HEAD = 0.14
MIN_DRIFT = 0.78
MIN_MOTION = 0.05  # below this it is a still with noise; calm scenes (a crowd, a person shifting) score 0.06-0.1
MAX_MOTION = 3.0  # above this things melt
# Subject tracked with OWLv2 + SAM 2: body morphing while patted -> grow 1.81,
# sinking into its container -> shrink 0.14; a real wing flap spreads to 1.50, a walk stays within 0.92-1.12.
MAX_GROW = 1.6
MIN_SHRINK = 0.6
# Peak motion = 99th percentile of the flow: a frozen shot scored 0.25 while calm but
# living shots (a person counting money, a couple searching a box, a person shrugging) scored 0.58-0.87.
MIN_PEAK_MOTION = 0.3
# Restyle = saturation change over the first 6 frames: FastWan (distilled for text-to-video) repaints the
# watercolour still into a glossy picture with another animal by frame 5 (+30.4, +31.6);
# 16 base-Wan takes on two subjects stay within 0.3-5.8. CLIP drift missed it (same scene, same meaning).
MAX_RESTYLE = 15.0
# Identity drop = fall in DINOv2 similarity of the subject's crop to the reference from frame 1:
# the take where the animal's ears changed shape and grew dropped 0.36; the other 7 picked takes 0.00-0.15.
# Mask-area jitter did not separate them (a good running animal 0.99, a calm good shot 1.3), so it is only reported.
# Measured only for projects with refs/subject.png: on a subject missing a body part, good takes fell 0.32-0.51.
MAX_IDENTITY_DROP = 0.25
# Limb loss in crowds is NOT measured here: tracking people by mask area missed a crowd shot's missing arm
# (people near the camera touch the frame edge, and an arm is a small share of a body). The judge checks it.


def problems(score: ClipScore, limits: dict[str, float] | None = None) -> list[str]:
    """Why a clip must not be used (empty list = usable). limits: per-shot overrides from animate.json "gate"
    (min_motion, min_peak_motion, max_head) for shots whose action is small and precise (a drop from a dropper:
    the owner's good take scored motion 0.04, peak 0.19, CLIP head 0.43 with no head in it)."""
    lim = limits or {}
    max_head, min_motion = lim.get("max_head", MAX_HEAD), lim.get("min_motion", MIN_MOTION)
    min_peak = lim.get("min_peak_motion", MIN_PEAK_MOTION)
    # max_grow: a subject running at the camera grows by design (6-8x); max_regrowth: the red-shape check is for
    # a missing head, a red-brown animal with a tongue trips it; min_shrink: a subject that goes partly
    # behind someone (an animal tugging a person's trousers) loses outline without changing shape
    max_grow, max_regrowth = lim.get("max_grow", MAX_GROW), lim.get("max_regrowth", MAX_REGROWTH)
    found = []
    if score.restyle > lim.get("max_restyle", MAX_RESTYLE):
        found.append(f"repainted the still in the first frames (saturation change {score.restyle:.1f})")
    if score.regrowth > max_regrowth:
        found.append(f"the missing part or red shapes appeared (regrowth {score.regrowth:.4f})")
    if score.head > max_head:
        found.append(f"the missing part appeared (CLIP {score.head:.2f})")
    if score.drift < MIN_DRIFT:
        found.append(f"drifted from the picture (similarity {score.drift:.3f})")
    if score.motion < min_motion:
        found.append(f"barely moves (motion {score.motion:.2f})")
    if score.motion > MAX_MOTION:
        found.append(f"too chaotic (motion {score.motion:.2f})")
    if score.grow > max_grow:
        found.append(f"the subject changed shape (grew to {score.grow:.2f}x)")
    if score.shrink < lim.get("min_shrink", MIN_SHRINK):
        found.append(f"the subject changed shape (shrank to {score.shrink:.2f}x)")
    if score.peak_motion < min_peak:
        found.append(f"nothing really moves (peak motion {score.peak_motion:.2f})")
    if score.identity_drop > lim.get("max_identity_drop", MAX_IDENTITY_DROP):
        found.append(f"the subject turned into another look (identity fell {score.identity_drop:.2f})")
    return found


def quality(score: ClipScore) -> float:
    """Ranking among usable clips: beauty first, then detail and faithfulness."""
    return score.aesthetic + 2 * min(score.sharpness, 1.0) + 2 * score.drift


def best(scores: list[ClipScore], limits: dict[str, float] | None = None) -> int | None:
    """Index of the best usable clip, or None if every candidate has a problem."""
    usable = [i for i, s in enumerate(scores) if not problems(s, limits)]
    return max(usable, key=lambda i: quality(scores[i])) if usable else None
