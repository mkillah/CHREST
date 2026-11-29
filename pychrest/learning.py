"""How long-term memory grows: discrimination and familiarisation.

To try another learning theory, subclass ``Learner``, override a method, and
pass an instance to ``Chrest(learner=...)``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .memory import Node
from .patterns import Pattern

if TYPE_CHECKING:
    from .model import Chrest


class Learner:
    """Holds no state itself: everything learnt is stored in the model."""

    def learn(self, model: Chrest, node: Node, pattern: Pattern) -> Node:
        """Learn from ``pattern``, which was sorted to ``node``."""
        if node.image == pattern:
            return node
        if node.is_root or node.image.finished or not node.image.matches(pattern):
            return self.discriminate(model, node, pattern)
        return self.familiarise(model, node, pattern)

    def discriminate(self, model: Chrest, node: Node, pattern: Pattern) -> Node:
        """Extend the network, so that ``pattern`` can be told apart."""
        new = pattern.remove(node.contents)

        if not new.items:
            # Only the end of the pattern is new, so use an end marker as test.
            end_marker = new.with_finished(True)
            if model.recognise(end_marker).contents == end_marker:
                return self.add_test(model, node, end_marker)
            child = model.ltm.new_node(end_marker, end_marker)
            model.ltm.root(pattern).add_child(end_marker, child)
            return child  # as in jchrest, this takes no time

        chunk = model.recognise(new)
        if chunk.is_root:
            return self.learn_primitive(model, new.first_item())
        if chunk.contents.matches(new):
            return self.add_test(model, node, chunk.contents)
        return self.add_test(model, node, new.first_item())

    def familiarise(self, model: Chrest, node: Node, pattern: Pattern) -> Node:
        """Add the next unknown item of ``pattern`` to the node's image."""
        new = pattern.remove(node.image).first_item()
        if not new.items:
            return node
        if model.recognise(new).is_root:
            return self.learn_primitive(model, new)
        node.image = model.domain.normalise(node.image.append(new))
        model.advance_clock(model.config.familiarisation_time)
        return node

    def learn_primitive(self, model: Chrest, primitive: Pattern) -> Node:
        """Add a single-item test, with an empty image, below the root."""
        child = model.ltm.new_node(primitive, Pattern((), primitive.modality))
        model.ltm.root(primitive).add_child(primitive, child)
        model.advance_clock(model.config.discrimination_time)
        return child

    def add_test(self, model: Chrest, node: Node, test: Pattern) -> Node:
        """Add a child below ``node``, unless it already has this test."""
        if any(link.test == test for link in node.children):
            return node
        if node.is_root:
            child = model.ltm.new_node(test, test)
        else:
            contents = model.domain.normalise(node.contents.append(test))
            # The new image starts as the parent's contents, as in jchrest.
            child = model.ltm.new_node(contents, node.contents)
        node.add_child(test, child)
        model.advance_clock(model.config.discrimination_time)
        return child
