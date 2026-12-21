"""Compare two chess positions through the chunks a trained CHREST model sees.

    1. TRAIN       pychrest learns positions (once; saved to MODEL_FILE)
    2. PRESENT     position A and position B, as FEN
    3. SCAN        the model scans A, then B, without learning
    4. PAIR        chunks of A are paired with chunks of B
    5. MAP         each pair -> data/pairs/pair_NN/{a.pl, b.pl, info.json}
    6. GENERALIZE  generalization(pair) -> schema + differences

Run with ordinary Python:

    python scripts/compare_positions.py                 # the two FENs below
    python scripts/compare_positions.py "<FEN A>" "<FEN B>"
"""

from __future__ import annotations

import random
import shutil
import sys
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

import chess
from pychrest import ChessDomain, Chrest, Scene, load_model, read_scenes, save_model

from fen_layer import EMPTY_BOARD, recall_stm_fens
from generalization import generalization
from pair_mapping import write_pair

PROJECT = Path(__file__).resolve().parents[1]
MODEL_FILE = PROJECT / "models" / "chess_model.json"
TRAIN_FILE = PROJECT / "data" / "positions" / "lichess_games_chrest10k.txt"
TRAIN_POSITIONS = 2000
PAIRS_DIR = PROJECT / "data" / "pairs"

CHUNKS = "final_stm"   # "final_stm": the chunks in STM after the scan
                       # "all": every chunk that went through STM during the scan
FIXATIONS = 20
SEED = 1               # scans are repeatable with the same seed
SIMILARITY = 0.5       # pair different chunks only if this much alike (0..1)
MIN_SHARED_PIECES = 2

FEN_A = "r4rk1/pp3ppp/2n1b3/3q4/3P4/2N2N2/PP3PPP/R2Q1RK1 w - - 0 1"
FEN_B = "r2q1rk1/pp2bppp/2n5/3p4/3P4/2NB1N2/PP3PPP/R2Q1RK1 w - - 0 1"


@dataclass
class PerceivedChunk:
    node_id: int
    fen: str
    first_fixation: int


@dataclass
class ChunkPair:
    kind: str            # "same_node" or "similar"
    similarity: float
    a: PerceivedChunk
    b: PerceivedChunk


# -- 1. Train

def get_model() -> Chrest:
    if MODEL_FILE.exists():
        return load_model(MODEL_FILE, domain=ChessDomain())
    print(f"No model at {MODEL_FILE}: training on {TRAIN_POSITIONS} positions ...")
    model = Chrest(domain=ChessDomain(), rng=random.Random(SEED))
    for scene in islice(read_scenes(TRAIN_FILE), TRAIN_POSITIONS):
        model.learn_scene(scene, FIXATIONS)
    model.construct_templates()
    MODEL_FILE.parent.mkdir(exist_ok=True)
    save_model(model, MODEL_FILE)
    return model


# -- 2. Present

def fen_to_scene(name: str, fen: str) -> Scene:
    """A pychrest scene: row 1 is rank 8, '.' is an empty square."""
    board = chess.BaseBoard(fen.split()[0])
    rows = []
    for rank in range(7, -1, -1):
        row = ""
        for file in range(8):
            piece = board.piece_at(chess.square(file, rank))
            row += piece.symbol() if piece else "."
        rows.append(row)
    return Scene.from_rows(name, rows)


# -- 3. Scan

def scan_chunks(model: Chrest, scene: Scene, mode: str | None = None) -> list[PerceivedChunk]:
    """Chunks the model sees in a scene: final STM, or all that went through STM."""
    mode = mode or CHUNKS
    seen: dict[int, PerceivedChunk] = {}
    last = []
    for snapshot in recall_stm_fens(model, scene, FIXATIONS):
        last = snapshot.chunks
        for chunk in snapshot.chunks:
            if chunk.fen != EMPTY_BOARD and chunk.node_id not in seen:
                seen[chunk.node_id] = PerceivedChunk(
                    chunk.node_id, chunk.fen, snapshot.fixation_index)
    if mode == "final_stm":
        return [seen[c.node_id] for c in last if c.node_id in seen]
    if mode == "all":
        return list(seen.values())
    raise ValueError(f"CHUNKS must be 'final_stm' or 'all', not {mode!r}")


# -- 4. Pair

def _pieces(fen: str) -> Counter:
    return Counter(p.symbol() for p in chess.BaseBoard(fen).piece_map().values())


def pair_chunks(chunks_a, chunks_b) -> list[ChunkPair]:
    """Same node in A and B first; then different chunks with alike pieces."""
    pairs = []
    for a in chunks_a:
        for b in chunks_b:
            if a.node_id == b.node_id:
                pairs.append(ChunkPair("same_node", 1.0, a, b))
                continue
            pa, pb = _pieces(a.fen), _pieces(b.fen)
            shared = sum((pa & pb).values())
            similarity = shared / max(sum(pa.values()), sum(pb.values()))
            if shared >= MIN_SHARED_PIECES and similarity >= SIMILARITY:
                pairs.append(ChunkPair("similar", round(similarity, 2), a, b))
    pairs.sort(key=lambda p: (p.kind != "same_node", -p.similarity))
    return pairs


# -- 5. and 6. Map and generalise

def compare(fen_a: str, fen_b: str) -> list:
    model = get_model()
    model.rng.seed(SEED)
    chunks_a = scan_chunks(model, fen_to_scene("A", fen_a))
    chunks_b = scan_chunks(model, fen_to_scene("B", fen_b))
    pairs = pair_chunks(chunks_a, chunks_b)

    print(f"CHUNKS = {CHUNKS!r}: {len(chunks_a)} chunks in A, {len(chunks_b)} in B, "
          f"{len(pairs)} pairs")
    shutil.rmtree(PAIRS_DIR, ignore_errors=True)
    results = []
    for i, pair in enumerate(pairs, 1):
        pair_dir = PAIRS_DIR / f"pair_{i:02}"
        info = {"pair": i, "kind": pair.kind, "similarity": pair.similarity,
                "chunks": CHUNKS,
                "a": {"node_id": pair.a.node_id, "first_fixation": pair.a.first_fixation},
                "b": {"node_id": pair.b.node_id, "first_fixation": pair.b.first_fixation}}
        write_pair(pair_dir, info, fen_a, pair.a.fen, fen_b, pair.b.fen)
        result = generalization(pair_dir)
        results.append(result)

        print(f"\n{pair_dir.name}  {pair.kind} ({pair.similarity})  "
              f"A node {pair.a.node_id} {pair.a.fen}  |  B node {pair.b.node_id} {pair.b.fen}")
        print(result.schema or "  no schema (too little shared)")
        if result.only_a or result.only_b:
            print(f"  only in A: {len(result.only_a)} facts, only in B: {len(result.only_b)} facts")
    return results


if __name__ == "__main__":
    a, b = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else (FEN_A, FEN_B)
    compare(a, b)
