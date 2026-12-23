"""Compare two chess positions by the chunks a CHREST model perceives in each.

compare(model, fen_a, fen_b) returns:

- score: weighted Jaccard over the perceived chunks. A chunk's weight is the
  number of pieces in it. Chunks are matched by node id, so the same learned
  pattern counts as shared.

    score = weight(shared chunks) / weight(chunks in A or B)

- squares_a, squares_b: the squares covered by the shared chunks, in each
  position, in algebraic notation (e.g. "e4"). A shared chunk is the same node
  in both positions, so it covers the same squares in both.

The model is used as it is, but its random generator is reseeded and its visual
STM is cleared on every call, as in scripts/compare_positions.py.
"""

from __future__ import annotations

from typing import NamedTuple

from .patterns import ItemSquare, Modality
from .scene import Scene

FIXATIONS = 20
SEED = 1
_FILES = "abcdefgh"


class Comparison(NamedTuple):
    score: float
    squares_a: list[str]
    squares_b: list[str]


def fen_to_scene(name: str, fen: str) -> Scene:
    """Piece placement of a FEN as a pychrest Scene. Row 1 is rank 8."""
    rows = []
    for rank in fen.split()[0].split("/"):
        row = ""
        for ch in rank:
            row += "." * int(ch) if ch.isdigit() else ch
        rows.append(row)
    return Scene.from_rows(name, rows)


def _perceive(model, fen: str) -> dict[int, list]:
    """node id -> image (ItemSquare primitives) of every chunk seen during the scan."""
    model.rng.seed(SEED)
    perceiver = model.perceiver
    stm = model.stm[Modality.VISUAL]
    stm.clear()
    perceiver.start(fen_to_scene("position", fen), FIXATIONS)
    chunks: dict[int, list] = {}
    for _ in range(FIXATIONS):
        perceiver.move_eye_and_recognise()
        for node in stm:
            if node.id not in chunks and node.image:
                chunks[node.id] = [p for p in node.image if isinstance(p, ItemSquare)]
    return {node_id: image for node_id, image in chunks.items() if image}


def _weights(chunks: dict[int, list]) -> dict[int, int]:
    return {node_id: len(image) for node_id, image in chunks.items()}


def _squares(chunks: dict[int, list], node_ids) -> list[str]:
    squares = {
        f"{_FILES[p.column - 1]}{9 - p.row}"   # row 1 is rank 8
        for node_id in node_ids for p in chunks[node_id]
    }
    return sorted(squares)


def compare(model, fen_a: str, fen_b: str) -> Comparison:
    chunks_a = _perceive(model, fen_a)
    chunks_b = _perceive(model, fen_b)
    wa, wb = _weights(chunks_a), _weights(chunks_b)

    union = wa.keys() | wb.keys()
    shared = wa.keys() & wb.keys()
    weight_union = sum(wa.get(k, wb.get(k)) for k in union)
    score = sum(wa[k] for k in shared) / weight_union if weight_union else 0.0

    return Comparison(score, _squares(chunks_a, shared), _squares(chunks_b, shared))
