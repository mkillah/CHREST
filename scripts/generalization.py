"""Generalise a pair of chunks into a schema (a Prolog rule).

``generalization(pair_dir)`` reads ``a.pl`` and ``b.pl`` (written by
pair_mapping.py) separately, and:

1. tries every way of matching A's pieces to B's pieces of the same type and
   colour (or improves a first guess step by step, if there are too many),
2. keeps the matching under which most facts hold in both,
3. replaces matched pieces with variables: the facts both share become the
   body of a schema rule.

What only holds in A or only in B is returned too: for a pair of the same
chunk, that is where the two positions differ.

The result goes to ``pair_dir/generalization.json``; a new schema is added to
``data/schemas.pl``.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import chess

PROJECT = Path(__file__).resolve().parents[1]
SCHEMAS_FILE = PROJECT / "data" / "schemas.pl"

# How much a shared fact counts when choosing the matching.
WEIGHTS = {"attacks": 3, "defends": 3, "check": 3}  # all others count 1
RELATIONS = set(WEIGHTS)       # relations between pieces
ROLES = {"chunk_piece", "context_piece", "piece"}
MIN_RELATIONS = 1              # fewer shared relations than this: no schema
MAX_MATCHINGS = 20000          # more than this: improve a first guess instead
PREDICATES = ["piece", "chunk_piece", "context_piece", "at",
              "attacks", "defends", "check", "attacks_sq"]

FACT = re.compile(r"^(\w+)\((.*)\)\.\s*$")

Fact = tuple  # (predicate, arg, arg, ...)


@dataclass
class Generalization:
    pair: str
    schema: str | None          # the Prolog rule, or None if too little is shared
    schema_name: str | None
    score: float
    mapping: dict = field(default_factory=dict)   # A piece -> B piece
    shared: list = field(default_factory=list)    # facts in both (A's names)
    only_a: list = field(default_factory=list)
    only_b: list = field(default_factory=list)


# -- Reading facts

def read_facts(path: Path) -> tuple[set[Fact], dict[str, tuple[str, str]]]:
    """Facts of one file, and its pieces as name -> (type, colour)."""
    facts = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = FACT.match(line.strip())
        if match:
            args = tuple(a.strip() for a in match.group(2).split(","))
            facts.add((match.group(1), *args))
    pieces = {f[1]: (f[2], f[3]) for f in facts if f[0] == "piece"}
    return facts, pieces


def fact_text(fact: Fact) -> str:
    return f"{fact[0]}({', '.join(fact[1:])})"


# -- Matching

def _translate(fact: Fact, mapping: dict, pieces: dict) -> Fact | None:
    """A's fact in B's names, or None if one of its pieces is not matched."""
    args = []
    for arg in fact[1:]:
        if arg in pieces:
            if arg not in mapping:
                return None
            args.append(mapping[arg])
        else:
            args.append(arg)
    return (fact[0], *args)


def _score(mapping, facts_a, facts_b, pieces_a) -> float:
    score = 0.0
    for fact in facts_a:
        if fact[0] == "piece":
            continue
        moved = _translate(fact, mapping, pieces_a)
        if moved is not None and moved in facts_b:
            score += WEIGHTS.get(fact[0], 1)
    return score


def _groups(pieces_a, pieces_b):
    """Pieces of A and B, grouped by (type, colour)."""
    kinds = sorted(set(pieces_a.values()) & set(pieces_b.values()))
    return [([p for p, k in sorted(pieces_a.items()) if k == kind],
             [p for p, k in sorted(pieces_b.items()) if k == kind]) for kind in kinds]


def _group_options(a, b):
    """All one-to-one matchings of two lists (as many pairs as the shorter one)."""
    if len(a) <= len(b):
        return [dict(zip(a, perm)) for perm in itertools.permutations(b, len(a))]
    return [dict(zip(perm, b)) for perm in itertools.permutations(a, len(b))]


def _count_options(groups) -> int:
    total = 1
    for a, b in groups:
        n, k = max(len(a), len(b)), min(len(a), len(b))
        for i in range(k):
            total *= n - i
    return total


def _square_of(piece, facts):
    for fact in facts:
        if fact[0] == "at" and fact[1] == piece:
            return chess.parse_square(f"{fact[2]}{fact[3]}")
    return 0


def _improve(groups, facts_a, facts_b, pieces_a) -> dict:
    """Start from nearest squares, then swap matches while that helps."""
    mapping = {}
    for a, b in groups:
        free = list(b)
        for piece in a:
            if not free:
                break
            here = _square_of(piece, facts_a)
            best = min(free, key=lambda p: chess.square_distance(here, _square_of(p, facts_b)))
            mapping[piece] = best
            free.remove(best)
    best_score = _score(mapping, facts_a, facts_b, pieces_a)
    improved = True
    while improved:
        improved = False
        for a, b in groups:
            for x, y in itertools.combinations(a, 2):
                trial = dict(mapping)
                if x in trial and y in trial:
                    trial[x], trial[y] = trial[y], trial[x]
                elif x in trial or y in trial:
                    has, hasnt = (x, y) if x in trial else (y, x)
                    trial[hasnt] = trial.pop(has)
                else:
                    continue
                score = _score(trial, facts_a, facts_b, pieces_a)
                if score > best_score:
                    mapping, best_score, improved = trial, score, True
            used = set(mapping.values())
            for x in a:
                for y in b:
                    if y in used or x not in mapping:
                        continue
                    trial = {**mapping, x: y}
                    score = _score(trial, facts_a, facts_b, pieces_a)
                    if score > best_score:
                        mapping, best_score, improved = trial, score, True
                        used = set(mapping.values())
    return mapping


def best_matching(facts_a, facts_b, pieces_a, pieces_b) -> tuple[dict, float]:
    groups = _groups(pieces_a, pieces_b)
    if _count_options(groups) > MAX_MATCHINGS:
        mapping = _improve(groups, facts_a, facts_b, pieces_a)
        return mapping, _score(mapping, facts_a, facts_b, pieces_a)
    best, best_score = {}, -1.0
    for parts in itertools.product(*(_group_options(a, b) for a, b in groups)):
        mapping = {k: v for part in parts for k, v in part.items()}
        score = _score(mapping, facts_a, facts_b, pieces_a)
        if score > best_score:
            best, best_score = mapping, score
    return best, max(best_score, 0.0)


# -- Schema

def build_schema(shared: list[Fact], pieces_a: dict) -> tuple[str, str] | None:
    """The shared facts as a rule with variables; None if too little is shared."""
    if sum(f[0] in RELATIONS for f in shared) < MIN_RELATIONS:
        return None
    # Keep pieces that take part in something besides being a piece.
    used = {a for f in shared if f[0] not in ROLES for a in f[1:] if a in pieces_a}
    body = [f for f in shared if f[0] != "piece"
            and all(a in used for a in f[1:] if a in pieces_a)]
    body += [("piece", p, *pieces_a[p]) for p in used]

    # Name variables in a fixed order, so that the same schema gets the same text.
    order = {p: i for i, p in enumerate(PREDICATES)}
    blank = lambda f: tuple("_" if a in pieces_a else a for a in f)
    body.sort(key=lambda f: (order.get(f[0], 99), blank(f)))
    names, counts = {}, {}
    for fact in body:
        for arg in fact[1:]:
            if arg in pieces_a and arg not in names:
                kind = arg[:2].upper()                       # e.g. WK, BP
                counts[kind] = counts.get(kind, 0) + 1
                names[arg] = f"{kind}{counts[kind]}"
    body = [(f[0], *(names.get(a, a) for a in f[1:])) for f in body]
    text = ",\n    ".join(fact_text(f) for f in body)
    name = "schema_" + hashlib.sha1(text.encode()).hexdigest()[:8]
    head = f"{name}({', '.join(sorted(names.values()))})"
    return name, f"{head} :-\n    {text}."


def save_schema(name: str, rule: str, source: str) -> bool:
    """Add the schema to schemas.pl unless it is there already."""
    SCHEMAS_FILE.parent.mkdir(parents=True, exist_ok=True)
    existing = SCHEMAS_FILE.read_text(encoding="utf-8") if SCHEMAS_FILE.exists() else ""
    if f"{name}(" in existing:
        return False
    with open(SCHEMAS_FILE, "a", encoding="utf-8") as file:
        file.write(f"% from {source}\n{rule}\n\n")
    return True


# -- Main function

def generalization(pair_dir: str | Path, save: bool = True) -> Generalization:
    pair_dir = Path(pair_dir)
    facts_a, pieces_a = read_facts(pair_dir / "a.pl")
    facts_b, pieces_b = read_facts(pair_dir / "b.pl")

    mapping, score = best_matching(facts_a, facts_b, pieces_a, pieces_b)

    shared, only_a, matched_b = [], [], set()
    for fact in sorted(facts_a):
        moved = _translate(fact, mapping, pieces_a)
        if moved is not None and moved in facts_b:
            shared.append(fact)
            matched_b.add(moved)
        else:
            only_a.append(fact)
    only_b = sorted(facts_b - matched_b)

    built = build_schema(shared, pieces_a)
    name, rule = built if built else (None, None)
    result = Generalization(
        pair=pair_dir.name, schema=rule, schema_name=name, score=score,
        mapping=mapping,
        shared=[fact_text(f) for f in shared],
        only_a=[fact_text(f) for f in only_a],
        only_b=[fact_text(f) for f in only_b])

    if save:
        (pair_dir / "generalization.json").write_text(
            json.dumps(asdict(result), indent=1), encoding="utf-8")
        if rule:
            save_schema(name, rule, pair_dir.name)
    return result


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        r = generalization(path)
        print(r.schema or f"{path}: no schema")
