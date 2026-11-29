"""Templates: chunks with slots for the parts that vary."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from .memory import Node
from .patterns import ItemSquare, Modality, Pattern
from .scene import Scene, to_square

if TYPE_CHECKING:
    from .model import Chrest


def construct_templates(model: Chrest) -> int:
    """(Re)build the slots of all visual nodes; returns the number of templates.

    Call this once training is complete.
    """
    for node in model.ltm.nodes(Modality.VISUAL):
        _construct_slots(node, model)
    return sum(node.is_template for node in model.ltm.nodes(Modality.VISUAL))


def _construct_slots(node: Node, model: Chrest) -> None:
    node.item_slots = set()
    node.position_slots = set()
    if len(node.contents) <= model.config.min_template_level:
        return

    related = [node, *(link.child for link in node.children), *node.semantic_links]
    items: Counter[str] = Counter()
    positions: Counter[tuple[int, int]] = Counter()
    for other in related:
        for primitive in other.image.remove(node.contents):
            if isinstance(primitive, ItemSquare):
                items[primitive.item] += 1
                positions[primitive.column, primitive.row] += 1

    minimum = model.config.min_template_occurrences
    node.item_slots = {item for item, n in items.items() if n >= minimum}
    node.position_slots = {square for square, n in positions.items() if n >= minimum}


def fill_slots(node: Node, pattern: Pattern) -> None:
    """Keep any items in ``pattern`` that the node does not know but has slots for."""
    if not node.is_template:
        return
    for primitive in pattern:
        if (isinstance(primitive, ItemSquare)
                and primitive not in node.image.items
                and primitive not in node.filled_slots
                and (primitive.item in node.item_slots
                     or (primitive.column, primitive.row) in node.position_slots)):
            node.filled_slots.append(primitive)


def reconstruct_scene(model: Chrest, original: Scene) -> Scene:
    """Rebuild a scene from the images and filled slots in visual STM."""
    recalled = Scene(f"Recalled {original.name}", original.height, original.width)
    for node in model.stm[Modality.VISUAL]:
        known = list(node.image)
        if model.config.create_templates:
            known += node.filled_slots
        for primitive in known:
            if isinstance(primitive, ItemSquare) and to_square(primitive) in recalled:
                recalled.set(to_square(primitive), primitive.item)
    return recalled
