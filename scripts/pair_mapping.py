"""Map a CHREST chunk to Prolog facts, as it stands in its position.

A chunk alone says only where some pieces are. Here its pieces are looked at
on the full board, so the facts also say what they attack and defend, and
which pieces outside the chunk they are related to.

One pair of chunks (one from position A, one from position B) is written to
its own folder:

    pair_dir/a.pl       facts of the chunk from A, on A's board
    pair_dir/b.pl       facts of the chunk from B, on B's board
    pair_dir/info.json  node ids, chunk FENs, position FENs, mismatches

Facts (piece names are atoms like wk1, bp2, made per file):

    chunk_piece(X)          X is in the chunk
    context_piece(X)        X is not in the chunk, but related to a piece in it
    piece(X, Type, Colour)  piece(wk1, king, white)
    at(X, File, Rank)       at(wk1, g, 1)
    attacks(X, Y)           X attacks the enemy piece Y
    defends(X, Y)           X protects its own piece Y
    attacks_sq(X, F, R)     X attacks the empty square F R   (X in chunk)
    check(X)                X gives check                    (X in chunk)

Every relation has at least one chunk piece in it.
"""

from __future__ import annotations

import json
from pathlib import Path

import chess

# Order in which predicates are written, so that each is grouped together.
PREDICATES = ["chunk_piece", "context_piece", "piece", "at",
              "attacks", "defends", "check", "attacks_sq"]


def to_board(fen: str) -> chess.BaseBoard:
    """A board from a full FEN or from piece placement only."""
    return chess.BaseBoard(fen.split()[0])


def _square(square: int) -> tuple[str, int]:
    return chess.FILE_NAMES[chess.square_file(square)], chess.square_rank(square) + 1


def chunk_facts(position_fen: str, chunk_fen: str) -> tuple[list[str], list[str]]:
    """Facts for one chunk in its position.

    Returns the facts and the chunk squares whose piece is not on the board
    (a CHREST image can hold items that were not tested when recognising).
    """
    board = to_board(position_fen)
    chunk = to_board(chunk_fen)

    chunk_squares, mismatches = [], []
    for square, piece in chunk.piece_map().items():
        if board.piece_at(square) == piece:
            chunk_squares.append(square)
        else:
            mismatches.append(f"{piece.symbol()}{chess.square_name(square)}")
    in_chunk = set(chunk_squares)

    # Relations, as (predicate, from square, to square).
    relations: set[tuple[str, int, int]] = set()
    for square in chunk_squares:
        piece = board.piece_at(square)
        for target in board.attacks(square):
            other = board.piece_at(target)
            if other is None:
                relations.add(("attacks_sq", square, target))
            elif other.color == piece.color:
                relations.add(("defends", square, target))
            else:
                relations.add(("attacks", square, target))
                if other.piece_type == chess.KING:
                    relations.add(("check", square, target))
        # Pieces outside the chunk that attack or defend this one.
        for colour in chess.COLORS:
            for attacker in board.attackers(colour, square):
                if attacker not in in_chunk:
                    kind = "defends" if colour == piece.color else "attacks"
                    relations.add((kind, attacker, square))

    context = {s for kind, a, b in relations if kind != "attacks_sq"
               for s in (a, b)} - in_chunk

    # Name pieces: colour + type + number, chunk pieces first, then by square.
    names, counts = {}, {}
    for square in sorted(in_chunk) + sorted(context):
        piece = board.piece_at(square)
        key = ("w" if piece.color else "b") + piece.symbol().lower()
        counts[key] = counts.get(key, 0) + 1
        names[square] = f"{key}{counts[key]}"

    facts = []
    for square, name in names.items():
        piece = board.piece_at(square)
        file, rank = _square(square)
        role = "chunk_piece" if square in in_chunk else "context_piece"
        facts += [
            f"{role}({name}).",
            f"piece({name}, {chess.piece_name(piece.piece_type)}, "
            f"{'white' if piece.color else 'black'}).",
            f"at({name}, {file}, {rank}).",
        ]
    for kind, a, b in relations:
        if kind == "attacks_sq":
            file, rank = _square(b)
            facts.append(f"attacks_sq({names[a]}, {file}, {rank}).")
        elif kind == "check":
            facts.append(f"check({names[a]}).")
        else:
            facts.append(f"{kind}({names[a]}, {names[b]}).")

    order = {p: i for i, p in enumerate(PREDICATES)}
    facts = sorted(set(facts), key=lambda f: (order[f.split("(")[0]], f))
    return facts, mismatches


def write_facts(path: Path, title: str, facts: list[str]) -> None:
    lines = [f"% {title}", ":- discontiguous chunk_piece/1, context_piece/1, piece/3,",
             "   at/3, attacks/2, defends/2, check/1, attacks_sq/3.", ""]
    path.write_text("\n".join(lines + facts) + "\n", encoding="utf-8")


def write_pair(pair_dir: Path, info: dict, fen_a: str, chunk_a: str,
               fen_b: str, chunk_b: str) -> None:
    """Write a.pl, b.pl and info.json for one pair of chunks."""
    pair_dir.mkdir(parents=True, exist_ok=True)
    info = dict(info)
    for side, fen, chunk in (("a", fen_a, chunk_a), ("b", fen_b, chunk_b)):
        facts, mismatches = chunk_facts(fen, chunk)
        node = info.get(side, {}).get("node_id")
        write_facts(pair_dir / f"{side}.pl", f"node {node}, chunk {chunk}", facts)
        info[side] = {**info.get(side, {}), "chunk_fen": chunk,
                      "position_fen": fen, "mismatches": mismatches}
    (pair_dir / "info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
