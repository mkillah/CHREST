"""Memory structures: nodes (chunks), long-term memory and short-term memory.

These classes store and retrieve. Deciding what to learn is in ``learning``.
"""

from __future__ import annotations

from typing import Iterator, NamedTuple

from .patterns import ItemSquare, Modality, Pattern, Primitive


class Link(NamedTuple):
    """A test link: followed when ``test`` matches the pattern being sorted."""

    test: Pattern
    child: Node


class Node:
    """A chunk in long-term memory.

    contents -- the tests leading to this node (fixed)
    image    -- what the model knows about the chunk (grows by familiarisation)
    """

    # Nodes are compared by identity, and there can be very many of them.
    __slots__ = (
        "id", "contents", "image", "children", "_links_by_first_item",
        "semantic_links", "associated_node", "named_by", "action_links",
        "item_slots", "position_slots", "filled_slots",
    )

    def __init__(self, node_id: int, contents: Pattern, image: Pattern):
        self.id = node_id
        self.contents = contents
        self.image = image

        # Test links, newest first. The index holds the same links, in the
        # same order, grouped by the first item of the test (None if empty).
        self.children: list[Link] = []
        self._links_by_first_item: dict[Primitive | None, list[Link]] = {}

        # Lateral links
        self.semantic_links: list[Node] = []
        self.associated_node: Node | None = None
        self.named_by: Node | None = None
        self.action_links: list[Node] = []

        # Template slots: items of unknown location, and (column, row)
        # locations of unknown item. Filled only while the node is in STM.
        self.item_slots: set[str] = set()
        self.position_slots: set[tuple[int, int]] = set()
        self.filled_slots: list[ItemSquare] = []

    def __repr__(self) -> str:
        return f"Node({self.id}, contents={self.contents}, image={self.image})"

    @property
    def is_root(self) -> bool:
        return self.id == 0

    @property
    def is_template(self) -> bool:
        return bool(self.item_slots or self.position_slots)

    @property
    def information(self) -> int:
        """How much the node holds; used to pick the STM hypothesis."""
        if self.is_root:
            return 0
        return len(self.image) + len(self.item_slots) + len(self.position_slots)

    def add_child(self, test: Pattern, child: Node) -> None:
        link = Link(test, child)
        self.children.insert(0, link)
        first = test.items[0] if test.items else None
        self._links_by_first_item.setdefault(first, []).insert(0, link)

    def find_link(self, pattern: Pattern) -> Link | None:
        """The newest link whose test matches ``pattern``.

        A test can only match if it has the same first item as the pattern,
        so the index gives the same answer as trying every child in turn.
        """
        first = pattern.items[0] if pattern.items else None
        for link in self._links_by_first_item.get(first, ()):
            if link.test.matches(pattern):
                return link
        return None

    def add_semantic_link(self, node: Node) -> None:
        if node not in self.semantic_links:
            self.semantic_links.append(node)

    def add_action_link(self, node: Node) -> None:
        if node not in self.action_links:
            self.action_links.append(node)


class LongTermMemory:
    """One discrimination network per modality."""

    def __init__(self) -> None:
        self.size = 0  # number of nodes, not counting the roots
        self.roots: dict[Modality, Node] = {}
        for modality in Modality:
            # As in jchrest, roots hold a placeholder. If they were empty, they
            # would match every pattern.
            placeholder = Pattern(("Root",), modality)
            self.roots[modality] = Node(0, placeholder, placeholder)

    def root(self, pattern: Pattern) -> Node:
        return self.roots[pattern.modality]

    def new_node(self, contents: Pattern, image: Pattern) -> Node:
        self.size += 1
        return Node(self.size, contents, image)

    def sort(self, pattern: Pattern) -> Node:
        """Sort a pattern through the network. Has no side effects."""
        node = self.root(pattern)
        remaining = pattern
        while (link := node.find_link(remaining)) is not None:
            node = link.child
            remaining = remaining.remove(link.test)

        # When nothing is left, follow an end-marker test if there is one. A
        # node can have several; as in jchrest, the oldest is used here.
        if not remaining.items:
            for link in reversed(node.children):
                if link.test.finished and not link.test.items:
                    return link.child
        return node

    def nodes(self, modality: Modality | None = None) -> Iterator[Node]:
        """Every node, roots included, each one before its children."""
        roots = [self.roots[modality]] if modality else list(self.roots.values())
        for root in roots:
            stack = [root]
            while stack:
                node = stack.pop()
                yield node
                stack.extend(link.child for link in reversed(node.children))


class ShortTermMemory:
    """A limited-capacity queue of nodes. The first one is the hypothesis."""

    def __init__(self, capacity: int):
        if capacity < 1:
            raise ValueError("STM capacity must be at least 1")
        self.capacity = capacity
        self._nodes: list[Node] = []

    def __len__(self) -> int:
        return len(self._nodes)

    def __iter__(self) -> Iterator[Node]:
        return iter(self._nodes)

    @property
    def hypothesis(self) -> Node | None:
        return self._nodes[0] if self._nodes else None

    def add(self, node: Node) -> None:
        """Put a node at the front, without losing the most informative match."""
        best = node
        for other in self._nodes:
            if (best.contents.matches(other.contents)
                    and other.information > best.information):
                best = other

        if node in self._nodes:
            self._nodes.remove(node)
        self._nodes.insert(0, node)
        del self._nodes[self.capacity:]

        if best not in self._nodes:
            self._nodes.pop()
            self._nodes.insert(0, best)

    def replace_hypothesis(self, node: Node) -> None:
        rest = [other for other in self._nodes[1:] if other is not node]
        self._nodes = [node, *rest]

    def clear(self) -> None:
        self._nodes.clear()
