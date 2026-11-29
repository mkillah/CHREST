"""Simulated eye movements over a scene.

Where to look next is decided by an ordered list of heuristics: functions that
take the perceiver and return a ``Fixation``, or None to let the next one try.
Pass your own list to ``Chrest(heuristics=...)``. If none of them returns a
fixation, ``random_place`` is used.
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Callable, NamedTuple, Optional, Sequence

from .memory import Node
from .patterns import ItemSquare, Modality, Pattern
from .scene import Scene, Square, to_item_square, to_square
from .templates import fill_slots

if TYPE_CHECKING:
    from .model import Chrest


class FixationType(Enum):
    START = "start"
    SALIENT = "salient square"
    LTM = "guided by long-term memory"
    MOVEMENT = "proposed movement"
    RANDOM_ITEM = "random item"
    RANDOM_PLACE = "random place"
    GLOBAL = "global strategy"  # for your own heuristics; none here uses it


class Fixation(NamedTuple):
    type: FixationType
    square: Square


Heuristic = Callable[["Perceiver"], Optional[Fixation]]


class Perceiver:
    def __init__(self, model: Chrest, heuristics: Sequence[Heuristic] | None = None):
        self.model = model
        self.heuristics = list(DEFAULT_HEURISTICS if heuristics is None else heuristics)
        self.scene = Scene("empty", 1, 1)
        self.fixations: list[Fixation] = []
        self.recognised_nodes: list[Node] = []
        self._learn_from = 0  # index of the first fixation not yet learnt from
        self._target = 0

    @property
    def square(self) -> Square:
        """The square currently fixated."""
        return self.fixations[-1].square

    def view(self) -> Pattern:
        """The items currently within the field of view."""
        return self.scene.view(self.square, self.model.config.field_of_view)

    def start(self, scene: Scene, num_fixations: int) -> None:
        self.scene = scene
        centre = Square(scene.height // 2, scene.width // 2)
        self.fixations = [Fixation(FixationType.START, centre)]
        self.recognised_nodes = []
        self._learn_from = 0
        self._target = num_fixations

    def move_eye(self) -> Fixation:
        for heuristic in self.heuristics:
            fixation = heuristic(self)
            if fixation is not None:
                break
        else:
            fixation = random_place(self)
        if fixation.square not in self.scene:
            raise ValueError(f"{fixation} is outside scene {self.scene.name!r}")
        self.fixations.append(fixation)
        return fixation

    def move_eye_and_recognise(self) -> Node:
        """One fixation of a recall task: recognise a chunk and fill its slots."""
        fixation = self.move_eye()
        stm = self.model.stm[Modality.VISUAL]
        if fixation.type is FixationType.LTM and stm.hypothesis is not None:
            node = stm.hypothesis  # the heuristic has already updated it
        else:
            node = self.model.recognise(self.model.domain.normalise(self.view()))
        self.recognised_nodes.append(node)
        if stm.hypothesis is not None:
            fill_slots(stm.hypothesis, self.view())
        return node

    def move_eye_and_learn(self) -> None:
        """One fixation of training: learn once a sequence of fixations ends."""
        self.move_eye()
        if self._sequence_has_ended():
            self._learn_sequence()

    def _sequence_has_ended(self) -> bool:
        last = self.fixations[-1]
        return (
            self.scene.is_empty(last.square)
            or last.type in (FixationType.GLOBAL, FixationType.RANDOM_ITEM)
            or len(self.fixations) - 1 == self._target
            or any(last.square == earlier.square for earlier in self.fixations[:-1])
        )

    def _learn_sequence(self) -> None:
        squares = [fixation.square for fixation in self.fixations[self._learn_from:-1]]
        fixated = Pattern.visual(
            to_item_square(self.scene.get(square), square)
            for square in squares
            if not self.scene.is_empty(square)
        )
        pattern = self.model.domain.normalise(fixated.append(self.view()))
        self.model.recognise_and_learn(pattern)
        self._learn_from = len(self.fixations) - 1


# -- Heuristics


def salient_square(perceiver: Perceiver) -> Fixation | None:
    """For the first few fixations, look where the domain suggests."""
    model = perceiver.model
    if len(perceiver.fixations) > model.config.initial_fixations:
        return None
    squares = model.domain.salient_squares(perceiver.scene, model)
    if not squares:
        return None
    return Fixation(FixationType.SALIENT, model.rng.choice(squares))


def ltm_guided(perceiver: Perceiver) -> Fixation | None:
    """Look where the hypothesis's newest test expects to find an item.

    If one of the hypothesis's tests for that square passes, the child that it
    leads to becomes the new hypothesis.
    """
    stm = perceiver.model.stm[Modality.VISUAL]
    if stm.hypothesis is None or not stm.hypothesis.children:
        return None
    children = stm.hypothesis.children
    test = children[0].test
    if not test.items or not isinstance(test.items[0], ItemSquare):
        return None
    square = to_square(test.items[0])
    if square == perceiver.square or square not in perceiver.scene:
        return None

    seen = to_item_square(perceiver.scene.get(square), square)
    for link in children:
        if link.test.items == (seen,):
            stm.replace_hypothesis(link.child)
            break
    return Fixation(FixationType.LTM, square)


def movement_or_random_item(perceiver: Perceiver) -> Fixation | None:
    """One third of the time each: follow a movement, find an item, or neither."""
    rng = perceiver.model.rng
    choice = rng.randrange(3)
    if choice == 0:
        squares = perceiver.model.domain.movement_squares(
            perceiver.scene, perceiver.square)
        if squares:
            return Fixation(FixationType.MOVEMENT, rng.choice(squares))
    elif choice == 1:
        for _ in range(3):
            square = _nearby_square(perceiver)
            if not perceiver.scene.is_empty(square):
                return Fixation(FixationType.RANDOM_ITEM, square)
    return None


def random_place(perceiver: Perceiver) -> Fixation:
    """Look at a random nearby square, or at the next one along. Never fails."""
    scene, current = perceiver.scene, perceiver.square
    square = _nearby_square(perceiver)
    if square == current or square not in scene:
        index = current.row * scene.width + current.column + 1
        square = Square(*divmod(index % (scene.height * scene.width), scene.width))
    return Fixation(FixationType.RANDOM_PLACE, square)


def _nearby_square(perceiver: Perceiver) -> Square:
    size = perceiver.model.config.field_of_view
    rng = perceiver.model.rng
    return Square(
        perceiver.square.row + rng.randint(-size, size),
        perceiver.square.column + rng.randint(-size, size),
    )


DEFAULT_HEURISTICS: tuple[Heuristic, ...] = (
    salient_square,
    ltm_guided,
    movement_or_random_item,
)
