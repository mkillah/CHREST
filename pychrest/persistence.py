"""Save a trained model to JSON, and load it again without retraining.

Everything that affects later behaviour is saved, so training can be resumed
as if it had never stopped. Code is not saved: pass the same domain, learner
and heuristics to ``load_model`` that the model was created with.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from typing import Any, Sequence

from .config import ChrestConfig
from .domains import Domain
from .learning import Learner
from .memory import Node
from .model import Chrest
from .patterns import ItemSquare, Modality, Pattern
from .perception import Heuristic

FORMAT_VERSION = 1


def save_model(model: Chrest, path: str | os.PathLike) -> None:
    nodes = list(model.ltm.nodes())
    # Every root has the id 0, so refer to nodes by their place in this list.
    index = {node: i for i, node in enumerate(nodes)}

    def encode_node(node: Node) -> dict[str, Any]:
        return {
            "id": node.id,
            "contents": _encode(node.contents),
            "image": _encode(node.image),
            "children": [[_encode(link.test), index[link.child]] for link in node.children],
            "semantic": [index[other] for other in node.semantic_links],
            "associated": index[node.associated_node] if node.associated_node else None,
            "named_by": index[node.named_by] if node.named_by else None,
            "actions": [index[other] for other in node.action_links],
            "item_slots": sorted(node.item_slots),
            "position_slots": sorted(node.position_slots),
            "filled_slots": node.filled_slots,
        }

    data = {
        "version": FORMAT_VERSION,
        "domain": model.domain.name,
        "config": asdict(model.config),
        "metadata": model.metadata,
        "clock": model.clock,
        "rng": model.rng.getstate(),
        "ltm_size": model.ltm.size,
        "roots": {m.value: index[root] for m, root in model.ltm.roots.items()},
        "stm": {m.value: [index[node] for node in stm] for m, stm in model.stm.items()},
        "nodes": [encode_node(node) for node in nodes],
    }

    # Write to a temporary file first: if this is interrupted, any earlier
    # save is left intact.
    temporary = f"{os.fspath(path)}.tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(data, file, separators=(",", ":"))
    os.replace(temporary, path)


def load_model(
    path: str | os.PathLike,
    domain: Domain | None = None,
    learner: Learner | None = None,
    heuristics: Sequence[Heuristic] | None = None,
) -> Chrest:
    with open(path, encoding="utf-8") as file:
        data = json.load(file)
    if data.get("version") != FORMAT_VERSION:
        raise ValueError(f"{path}: unsupported version {data.get('version')!r}")

    model = Chrest(ChrestConfig(**data["config"]), domain, learner, heuristics)
    if model.domain.name != data["domain"]:
        raise ValueError(
            f"{path}: saved with domain {data['domain']!r}, "
            f"but loaded with {model.domain.name!r}")
    model.metadata = data.get("metadata", {})  # not in the earliest saves
    model.clock = data["clock"]
    version, state, gauss_next = data["rng"]
    model.rng.setstate((version, tuple(state), gauss_next))

    # Create all of the nodes before linking them to each other.
    nodes = [
        Node(saved["id"], _decode(saved["contents"]), _decode(saved["image"]))
        for saved in data["nodes"]
    ]
    for node, saved in zip(nodes, data["nodes"]):
        for test, child in reversed(saved["children"]):  # add_child puts newest first
            node.add_child(_decode(test), nodes[child])
        node.semantic_links = [nodes[i] for i in saved["semantic"]]
        if saved["associated"] is not None:
            node.associated_node = nodes[saved["associated"]]
        if saved["named_by"] is not None:
            node.named_by = nodes[saved["named_by"]]
        node.action_links = [nodes[i] for i in saved["actions"]]
        node.item_slots = set(saved["item_slots"])
        node.position_slots = {tuple(square) for square in saved["position_slots"]}
        node.filled_slots = [ItemSquare(*item) for item in saved["filled_slots"]]

    model.ltm.size = data["ltm_size"]
    model.ltm.roots = {m: nodes[data["roots"][m.value]] for m in Modality}
    for modality, stm in model.stm.items():
        # Already in a valid order, so restore it directly instead of using add.
        stm._nodes = [nodes[i] for i in data["stm"][modality.value]]
    return model


def _encode(pattern: Pattern) -> list[Any]:
    # JSON turns an ItemSquare into a list; strings and numbers are unchanged.
    return [pattern.modality.value, pattern.items, pattern.finished]


def _decode(data: list[Any]) -> Pattern:
    modality, items, finished = data
    return Pattern(
        tuple(ItemSquare(*item) if isinstance(item, list) else item for item in items),
        Modality(modality),
        finished,
    )
