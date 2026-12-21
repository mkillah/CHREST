"""Find the training positions most similar to a target position.

1. CACHE   scan every training position once; store its chunk weights (models/train_chunks.json)
2. INDEX   map each chunk node_id to the training positions that contain it
3. SEARCH  for a target, add up shared chunk weight per candidate position,
           then score each candidate with weighted Jaccard and keep the top K

Run:  python scripts/position_similarity.py
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from itertools import islice

from pychrest import read_scenes

from compare_positions import (FEN_A, FEN_B, PROJECT, SEED, TRAIN_FILE,
                               TRAIN_POSITIONS, _pieces, fen_to_scene,
                               get_model, scan_chunks)

CACHE_FILE = PROJECT / "models" / "train_chunks.json"
MODE = "all"   # chunks that went through STM during the scan
K = 10


def chunk_weights(chunks) -> dict[int, int]:
    """node_id -> weight. A chunk's weight is its piece count."""
    return {c.node_id: sum(_pieces(c.fen).values()) for c in chunks}


def build_cache(model) -> list[dict]:
    """One entry per training position: {'id', 'weights': {node_id: size}}."""
    if CACHE_FILE.exists():
        data = json.loads(CACHE_FILE.read_text())
        if data["mode"] == MODE:
            return data["positions"]
    positions = []
    for i, scene in enumerate(islice(read_scenes(TRAIN_FILE), TRAIN_POSITIONS)):
        model.rng.seed(SEED)
        weights = chunk_weights(scan_chunks(model, scene, MODE))
        positions.append({"id": i, "weights": {str(k): v for k, v in weights.items()}})
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps({"mode": MODE, "positions": positions}))
    return positions


def build_index(cache: list[dict]) -> dict[str, list[int]]:
    """node_id -> ids of training positions that contain that chunk."""
    index: dict[str, list[int]] = defaultdict(list)
    for p in cache:
        for node in p["weights"]:
            index[node].append(p["id"])
    return index


def find_neighbours(cache, index, target_weights: dict[int, int], k: int = K):
    """Top-k (jaccard, containment, training id) for a target's chunk weights.

    jaccard     = shared / (weight of neighbour + weight of target - shared)   (symmetric)
    containment = shared / weight of target   (how much of the target the neighbour already has)
    """
    totals = {p["id"]: sum(p["weights"].values()) for p in cache}
    target_total = sum(target_weights.values())

    shared = Counter()
    for node, w in target_weights.items():
        for pid in index.get(str(node), []):
            shared[pid] += w            # the same node has the same weight in both

    scored = []
    for pid, s in shared.items():
        union = totals[pid] + target_total - s
        scored.append((s / union, s / target_total, pid))
    scored.sort(reverse=True)
    return scored[:k]


if __name__ == "__main__":
    model = get_model()
    cache = build_cache(model)
    index = build_index(cache)
    print(f"{len(cache)} training positions, {len(index)} distinct chunks in the index")

    for label, fen in [("A", FEN_A), ("B", FEN_B)]:
        model.rng.seed(SEED)
        tw = chunk_weights(scan_chunks(model, fen_to_scene(label, fen), MODE))
        print(f"\nTarget {label}: {len(tw)} chunks, total weight {sum(tw.values())}")
        print(f"  {'training':>10}  {'jaccard':>8}  {'containment':>11}")
        for jac, cont, pid in find_neighbours(cache, index, tw):
            print(f"  #{pid:<9}  {jac:8.3f}  {cont:11.3f}")
