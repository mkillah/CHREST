"""Export long-term memory, so that it can be drawn with Graphviz."""

from __future__ import annotations

import os

from .memory import Node
from .model import Chrest
from .patterns import Modality

_ROOT_NAMES = {Modality.VISUAL: "vis", Modality.VERBAL: "ver", Modality.ACTION: "act"}


def write_dot(model: Chrest, path: str | os.PathLike) -> None:
    """Write LTM as a Graphviz file, in the same style as jchrest.

    Solid lines are test links. Dashed lines are lateral links: A (association),
    N (name), S (semantic) and M (move or other action).
    """
    with open(path, "w", encoding="utf-8") as file:
        file.write("digraph G {\n")
        file.write("  n0 [shape=circle,style=filled,color=black]\n")
        for modality in _ROOT_NAMES:
            file.write(f"  n0 -> {_ROOT_NAMES[modality]}\n")
            for node in model.ltm.nodes(modality):
                file.writelines(f"  {line}\n" for line in _node_lines(node))
        file.write("}\n")


def _node_lines(node: Node) -> list[str]:
    name = _name(node)
    if node.is_root:
        lines = [f'{name}  [shape=box,label="{node.contents.modality.name}"]']
    else:
        lines = [f"{name} [label={_quote(node.image)}]"]

    for link in node.children:
        lines.append(f"{name} -> {_name(link.child)} [label={_quote(link.test)}]")
    if node.associated_node is not None:
        lines.append(f"{name} -> {_name(node.associated_node)} "
                     '[label="A",color=cornflowerblue,style=dashed]')
    if node.named_by is not None:
        lines.append(f"{name} -> {_name(node.named_by)} "
                     '[label="N",color=darkgreen,style=dashed]')
    for other in node.semantic_links:
        if node.id < other.id:  # these go both ways, so draw them once
            lines.append(f"{name} -> {_name(other)} "
                         '[dir=none,label="S",color=brown,style=dashed]')
    for action in node.action_links:
        lines.append(f'{name} -> {_name(action)} [label="M",color=red,style=dashed]')
    return lines


def _name(node: Node) -> str:
    return _ROOT_NAMES[node.contents.modality] if node.is_root else f"n{node.id}"


def _quote(value: object) -> str:
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'
