"""One look per Short: each still's palette (saturation, warmth, line density) against the owner's look shots.

Fitted on 9 owner-judged stills: the 2 look shots sit at saturation 89-100, warmth 40-51 and line density
0.062-0.069; each of the 7 off-look stills falls outside the band below on at least one measure (oversaturated,
thick outlines or grey). CLIP and VGG style features did not separate them: they carry the scene more than the style.
"""

Palette = tuple[float, float, float]  # mean saturation (0-255), warmth (red minus blue), share of edge pixels
MARGIN = 0.1
LADDER = ("match", "redraw")  # cheapest first: colours only, then the scene redrawn from a look shot
REDRAW_SEEDS = 3  # a redraw can bring a new subject fault: keep the seed whose traits and look pass
SUBJECT_EDITS = 2  # failed subject edits before the scene is redrawn (four blended edits never fixed a long tail)
REDRAWS = 2  # a scene fault after a redraw (a wrong-era explosion) needs a new scene: a blended edit keeps it


def off_look(p: Palette, looks: list[Palette]) -> str:
    """Why this palette is off the look shots' band, or "" when it is on it. Fewer lines than the look are fine."""
    reasons = []
    for name, value, column in (("saturation", p[0], 0), ("warmth", p[1], 1)):
        low, high = min(lk[column] for lk in looks), max(lk[column] for lk in looks)
        if not low * (1 - MARGIN) <= value <= high * (1 + MARGIN):
            reasons.append(f"{name} {value:.0f}, look {low:.0f}-{high:.0f}")
    if p[2] > max(lk[2] for lk in looks) * (1 + MARGIN):
        reasons.append(f"lines {p[2]:.3f}, look up to {max(lk[2] for lk in looks):.3f}")
    return "; ".join(reasons)


def strategy(tries: int) -> str:
    """The next way to bring a still into the look; "" once every rung is spent (the look is then reported only)."""
    return LADDER[tries] if tries < len(LADDER) else ""
