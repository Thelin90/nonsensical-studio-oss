"""The embedding map (docs/data-lake.md, "Explore the corpus"): CLIP vectors laid out in 2D with t-SNE, then
grouped with k-means on that layout, so a cluster is a group you can see. Each cluster is named by the text
nearest its centre. Pure numpy and seeded, so the same vectors give the same map. Exact t-SNE is O(n^2), fine up
to a few thousand points."""

from typing import Any

import numpy as np

Row = dict[str, Any]
SEED = 7
PERPLEXITY, ITERATIONS, K_MAX = 30.0, 750, 12
K_MIN = 3
PARAMS = {"method": "tsne", "perplexity": PERPLEXITY, "iterations": ITERATIONS, "cluster_on": "layout",
          "k_min": K_MIN, "k_max": K_MAX, "seed": SEED}  # fmt: skip


def _pca(x: np.ndarray, dims: int) -> np.ndarray:
    x = x - x.mean(0)
    u, s, _ = np.linalg.svd(x, full_matrices=False)
    return np.asarray(u[:, :dims] * s[:dims])


def _affinities(d2: np.ndarray, perplexity: float) -> np.ndarray:
    """Per-point Gaussian widths found by bisection so each row's entropy matches the perplexity."""
    n = d2.shape[0]
    p = np.zeros((n, n))
    target = np.log(perplexity)
    for i in range(n):
        lo, hi, beta = 0.0, np.inf, 1.0
        row = np.delete(d2[i], i)
        for _ in range(64):
            w = np.exp(-(row - row.min()) * beta)
            s = w.sum()
            h = np.log(s) + beta * float((row - row.min()) @ w) / s
            if abs(h - target) < 1e-5:
                break
            if h > target:
                lo, beta = beta, beta * 2 if hi == np.inf else (beta + hi) / 2
            else:
                hi, beta = beta, (beta + lo) / 2
        p[i, np.arange(n) != i] = w / s
    return p


def tsne(x: np.ndarray, perplexity: float = 30, iterations: int = 750, seed: int = SEED) -> np.ndarray:
    """n x 2 layout. PCA start (not random) and a fixed seed, so it is reproducible."""
    n = x.shape[0]
    if n < 4:
        return np.asarray(_pca(x, 2) if n > 1 else np.zeros((n, 2)), dtype=float)
    perplexity = min(perplexity, (n - 1) / 3)
    xs = _pca(x, min(50, x.shape[1], n))
    sq = (xs**2).sum(1)
    d2 = np.maximum(sq[:, None] + sq[None, :] - 2 * xs @ xs.T, 0)
    p = _affinities(d2, perplexity)
    p = np.maximum((p + p.T) / (2 * n), 1e-12)
    y = _pca(xs, 2)
    y = y / (y[:, 0].std() or 1) * 1e-4 + np.random.default_rng(seed).normal(0, 1e-6, (n, 2))
    v, gains, lr = np.zeros_like(y), np.ones_like(y), max(n / 12, 50)
    for it in range(iterations):
        exaggeration, momentum = (12.0, 0.5) if it < 250 else (1.0, 0.8)
        ys = (y**2).sum(1)
        num = 1 / (1 + ys[:, None] + ys[None, :] - 2 * y @ y.T)
        np.fill_diagonal(num, 0)
        q = np.maximum(num / num.sum(), 1e-12)
        pq = (exaggeration * p - q) * num
        grad = 4 * ((np.diag(pq.sum(1)) - pq) @ y)
        gains = np.where(np.sign(grad) != np.sign(v), gains + 0.2, gains * 0.8).clip(0.01)
        v = momentum * v - lr * gains * grad
        y = y + v
        y = y - y.mean(0)
    return y


def kmeans(x: np.ndarray, k: int, seed: int = SEED, iterations: int = 100) -> np.ndarray:
    """Labels 0..k-1; k-means++ start with a fixed seed."""
    rng = np.random.default_rng(seed)
    centres = [x[rng.integers(len(x))]]
    for _ in range(1, k):
        d = np.min([((x - c) ** 2).sum(1) for c in centres], axis=0)
        centres.append(x[rng.choice(len(x), p=d / d.sum())] if d.sum() > 0 else x[rng.integers(len(x))])
    c = np.array(centres)
    labels = np.zeros(len(x), dtype=int)
    for _ in range(iterations):
        new = ((x[:, None, :] - c[None]) ** 2).sum(2).argmin(1)
        if (new == labels).all() and _ > 0:
            break
        labels = new
        c = np.array([x[labels == j].mean(0) if (labels == j).any() else c[j] for j in range(k)])
    return labels


def silhouette(x: np.ndarray, labels: np.ndarray) -> float:
    """Mean silhouette with Euclidean distance."""
    if len(set(labels.tolist())) < 2:
        return -1.0
    sq = (x**2).sum(1)
    d = np.sqrt(np.maximum(sq[:, None] + sq[None, :] - 2 * x @ x.T, 0))
    scores = []
    for i in range(len(x)):
        own = labels == labels[i]
        if own.sum() <= 1:
            scores.append(0.0)
            continue
        a = d[i, own].sum() / (own.sum() - 1)
        b = min(d[i, labels == j].mean() for j in set(labels.tolist()) if j != labels[i])
        scores.append((b - a) / max(a, b))
    return float(np.mean(scores))


def choose_k(x: np.ndarray, k_max: int = 12, k_min: int = 2) -> np.ndarray:
    """k-means labels for the k in k_min..k_max with the best silhouette (one cluster when there are too few points)."""
    if len(x) < 6:
        return np.zeros(len(x), dtype=int)
    best, best_score = np.zeros(len(x), dtype=int), -1.0
    for k in range(min(k_min, len(x) // 3), min(k_max, len(x) // 3) + 1):
        labels = kmeans(x, k)
        score = silhouette(x, labels)
        if score > best_score:
            best, best_score = labels, score
    return best


def build_map(rows: list[Row], names: list[Row]) -> list[Row]:
    """rows: feat_search rows with an embedding. Images and text get separate maps (CLIP puts the two modalities in
    different regions, so one map would only show that gap). names: text rows used to name image clusters."""
    out: list[Row] = []
    for modality in ("image", "text"):
        part = [
            r for r in rows if (r.get("uri") is not None) == (modality == "image") and r.get("embedding") is not None
        ]
        if not part:
            continue
        x = np.array([r["embedding"] for r in part], dtype=float)
        x = x / np.linalg.norm(x, axis=1, keepdims=True)
        xy = tsne(x, PERPLEXITY, ITERATIONS)
        span = np.abs(xy).max() or 1
        xy = xy / span
        labels = choose_k(xy, K_MAX, K_MIN)  # cluster what you see: groups in the 2D layout, not in 768 dims
        named = [n for n in names if n.get("embedding") is not None and n.get("text")]
        nx = np.array([n["embedding"] for n in named], dtype=float) if named else None
        for j in sorted(set(labels.tolist())):
            members = np.where(labels == j)[0]
            centre = x[members].mean(0)  # names come from the 768-dim centre
            if modality == "image" and nx is not None:
                label = named[int((nx @ centre).argmax())]["text"]
            else:
                label = part[int(members[(x[members] @ centre).argmax()])]["text"]
            for i in members:
                r = part[int(i)]
                out.append(
                    {
                        "ref_id": r["ref_id"],
                        "ref_kind": r["ref_kind"],
                        "uri": r.get("uri"),
                        "text": r.get("text"),
                        "modality": modality,
                        "x": round(float(xy[i, 0]), 5),
                        "y": round(float(xy[i, 1]), 5),
                        "cluster": int(j),
                        "cluster_size": len(members),
                        "cluster_label": (label or "")[:120],
                    }
                )
    return out
