"""The CHREST model: connects the memories, learning and perception."""

from __future__ import annotations

import random
from collections import Counter
from typing import Any, Sequence

from .config import ChrestConfig
from .domains import Domain
from .learning import Learner
from .memory import LongTermMemory, Node, ShortTermMemory
from .patterns import ItemSquare, Modality, Pattern
from .perception import Heuristic, Perceiver
from .scene import Scene
from .templates import construct_templates, reconstruct_scene


class Chrest:
    """A complete model. Every part can be replaced:

    config     -- numeric parameters
    domain     -- knowledge about the task (a Domain subclass)
    learner    -- how LTM grows (a Learner subclass)
    heuristics -- where to look next (see the perception module)
    rng        -- source of randomness; pass random.Random(seed) for repeatable runs
    """

    def __init__(
        self,
        config: ChrestConfig | None = None,
        domain: Domain | None = None,
        learner: Learner | None = None,
        heuristics: Sequence[Heuristic] | None = None,
        rng: random.Random | None = None,
    ):
        self.config = config or ChrestConfig()
        self.domain = domain or Domain()
        self.learner = learner or Learner()
        self.rng = rng or random.Random()
        self.clock = 0
        # Your own notes, such as training progress. Saved with the model, so
        # it must be valid JSON. The model itself does not use it.
        self.metadata: dict[str, Any] = {}
        self.ltm = LongTermMemory()
        self.stm = {
            Modality.VISUAL: ShortTermMemory(self.config.visual_stm_size),
            Modality.VERBAL: ShortTermMemory(self.config.verbal_stm_size),
            Modality.ACTION: ShortTermMemory(self.config.action_stm_size),
        }
        self.perceiver = Perceiver(self, heuristics)

    @property
    def is_experienced(self) -> bool:
        return self.ltm.size > self.config.experienced_nodes

    def advance_clock(self, milliseconds: int) -> None:
        self.clock += milliseconds

    # -- Recognising and learning single patterns

    def recognise(self, pattern: Pattern) -> Node:
        """Sort a pattern through LTM, and put the node it reaches into STM."""
        node = self.ltm.sort(pattern)
        self._add_to_stm(node)
        return node

    def recognise_and_learn(self, pattern: Pattern, time: int | None = None) -> Node:
        """Recognise a pattern shown at ``time`` (default: now) and learn from it.

        Nothing is learnt if the model is still busy at that time. Each call
        makes one small change, so learning a pattern fully takes several.
        """
        time = self.clock if time is None else time
        node = self.recognise(pattern)
        if self.clock <= time and self.rng.random() < self.config.rho:
            self.clock = time
            if node.image != pattern:
                node = self.learner.learn(self, node, pattern)
                self._add_to_stm(node)
        return node

    def recall(self, pattern: Pattern) -> Pattern:
        """The image of the chunk that a pattern is recognised as."""
        return self.recognise(pattern).image

    def _add_to_stm(self, node: Node) -> None:
        stm = self.stm[node.image.modality]
        hypothesis = stm.hypothesis
        if (self.config.create_semantic_links
                and node.image.modality is Modality.VISUAL
                and hypothesis is not None
                and hypothesis is not node
                and node.image.is_similar_to(
                    hypothesis.image, self.config.similarity_threshold)):
            node.add_semantic_link(hypothesis)
            hypothesis.add_semantic_link(node)
        node.filled_slots.clear()
        stm.add(node)

    # -- Associations: pattern -> pattern of the same modality

    def learn_association(
        self, first: Pattern, second: Pattern, time: int | None = None
    ) -> Node:
        """Learn two patterns and, once both are known, a link between them."""
        if first.modality is not second.modality:
            raise ValueError("associated patterns must have the same modality")
        time = self.clock if time is None else time

        node = self.recognise(first)
        if not node.image.matches(first):
            self.recognise_and_learn(first, time)
            return node

        linked = node.associated_node
        if linked is None:
            if not self._associate_if_known(node, second):
                self.recognise_and_learn(second, time)
                self._associate_if_known(node, second)
        elif linked.image == second:
            self.recognise_and_learn(first, time)
        elif linked.image.matches(second):
            self.recognise_and_learn(second, time)
        else:  # linked to the wrong pattern
            self.recognise_and_learn(second, time)
            self.recognise_and_learn(first, time)
            if self.clock <= time:
                self._associate_if_known(node, second)
        return node

    def _associate_if_known(self, node: Node, second: Pattern) -> bool:
        target = self.recognise(second)
        if not target.image.matches(second):
            return False
        node.associated_node = target
        self.advance_clock(self.config.add_link_time)
        return True

    def recall_association(self, pattern: Pattern) -> Pattern | None:
        node = self.recognise(pattern).associated_node
        return node.image if node else None

    # -- Names: visual pattern -> verbal pattern

    def learn_name(
        self, visual: Pattern, verbal: Pattern, time: int | None = None
    ) -> None:
        """Learn two patterns and, when there is time to, the name link."""
        if visual.modality is not Modality.VISUAL or verbal.modality is not Modality.VERBAL:
            raise ValueError("a name links a visual pattern to a verbal one")
        time = self.clock if time is None else time
        self.recognise_and_learn(visual, time)
        self.recognise_and_learn(verbal, time)
        if self.clock <= time:
            named = self.stm[Modality.VISUAL].hypothesis
            name = self.stm[Modality.VERBAL].hypothesis
            if named is not None and name is not None:
                named.named_by = name
                self.advance_clock(self.config.add_link_time)

    def recall_name(self, visual: Pattern) -> Pattern | None:
        node = self.recognise(visual).named_by
        return node.image if node else None

    # -- Scenes

    def learn_scene(self, scene: Scene, num_fixations: int = 20) -> None:
        """Look around a scene, learning from what is seen."""
        self.perceiver.start(scene, num_fixations)
        for _ in range(num_fixations):
            self.perceiver.move_eye_and_learn()

    def scan_scene(
        self, scene: Scene, num_fixations: int = 20, clear_stm: bool = True
    ) -> Scene:
        """Look around a scene without learning, then return what is recalled."""
        if clear_stm:
            self.stm[Modality.VISUAL].clear()
        self.perceiver.start(scene, num_fixations)
        for _ in range(num_fixations):
            self.perceiver.move_eye_and_recognise()
        return reconstruct_scene(self, scene)

    def construct_templates(self) -> int:
        """Form templates; call after training. Returns how many there are."""
        if not self.config.create_templates:
            return 0
        return construct_templates(self)

    # -- Moves: an item and the square that it moves to

    def learn_scene_and_move(
        self, scene: Scene, move: ItemSquare, num_fixations: int = 20
    ) -> None:
        """Learn a scene, and link the chunks now in visual STM to a move."""
        self.learn_scene(scene, num_fixations)
        self.recognise_and_learn(Pattern.action([move], finished=True))
        action = self.stm[Modality.ACTION].hypothesis
        if action is not None:
            for node in self.stm[Modality.VISUAL]:
                node.add_action_link(action)

    def predict_moves(
        self, scene: Scene, num_fixations: int = 20
    ) -> list[tuple[ItemSquare, int]]:
        """Moves linked to the recognised chunks, as (move, votes), best first.

        Moves are not checked for legality or side to move. A move has to be
        learnt more than once before it can be recalled.
        """
        self.scan_scene(scene, num_fixations)
        votes: Counter[ItemSquare] = Counter()
        for node in self.stm[Modality.VISUAL]:
            for action in node.action_links:
                items = action.image.items
                if len(items) == 1 and isinstance(items[0], ItemSquare):
                    votes[items[0]] += 1
        return votes.most_common()
