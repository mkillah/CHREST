"""A FEN layer on top of pychrest. It uses pychrest as it is and changes nothing.

Training and recall run exactly as ``Chrest.learn_scene`` and
``Chrest.scan_scene`` do, but one fixation at a time, so that after every
fixation the contents of visual STM can be handed to your own code as FEN.

Only the first FEN field (piece placement) is produced. Squares a chunk says
nothing about are empty.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator

from pychrest import Chrest, ItemSquare, Modality, Scene
from pychrest.perception import Fixation
from pychrest.templates import reconstruct_scene

EMPTY_BOARD = "8/8/8/8/8/8/8/8"


def to_fen(primitives, height: int = 8, width: int = 8) -> str:
    """Piece placement of some pieces. Row 1 of an ItemSquare is rank 8."""
    grid = [["."] * width for _ in range(height)]
    for primitive in primitives:
        if isinstance(primitive, ItemSquare):
            grid[primitive.row - 1][primitive.column - 1] = primitive.item
    ranks = []
    for row in grid:
        rank, empty = "", 0
        for cell in row:
            if cell == ".":
                empty += 1
            else:
                rank += (str(empty) if empty else "") + cell
                empty = 0
        ranks.append(rank + (str(empty) if empty else ""))
    return "/".join(ranks)


def scene_to_fen(scene: Scene) -> str:
    return to_fen(
        [ItemSquare(scene.get(square), square.column + 1, square.row + 1)
         for square in scene.squares() if not scene.is_empty(square)],
        scene.height, scene.width)


@dataclass
class StmChunk:
    node_id: int
    fen: str             # the chunk's image
    template_fen: str    # image + filled slots (same as fen if not filled)
    is_template: bool
    status: str          # "new", "extended", "entered" or "unchanged"


@dataclass
class StmSnapshot:
    """Visual STM right after one fixation. ``chunks[0]`` is the hypothesis."""

    pass_index: int
    scene_index: int
    fixation_index: int
    fixation: Fixation
    scene_fen: str       # the whole position being looked at
    view_fen: str        # the window around the fixated square
    chunks: list[StmChunk]

    @property
    def changed(self) -> bool:
        return any(chunk.status != "unchanged" for chunk in self.chunks)

    @property
    def fens(self) -> list[str]:
        return [chunk.fen for chunk in self.chunks]


def _snapshot(model, scene, before, size_before, ids) -> StmSnapshot:
    h, w = scene.height, scene.width
    chunks = []
    for node in model.stm[Modality.VISUAL]:
        if node.id > size_before:
            status = "new"
        elif node.id not in before:
            status = "entered"
        elif node.image != before[node.id]:
            status = "extended"
        else:
            status = "unchanged"
        chunks.append(StmChunk(
            node_id=node.id,
            fen=to_fen(node.image, h, w),
            template_fen=to_fen([*node.image, *node.filled_slots], h, w),
            is_template=node.is_template,
            status=status,
        ))
    perceiver = model.perceiver
    return StmSnapshot(*ids, perceiver.fixations[-1], scene_to_fen(scene),
                       to_fen(perceiver.view(), h, w), chunks)


def train_stm_fens(
    model: Chrest, scenes: Iterable[Scene], num_fixations: int = 20,
    passes: int = 1,
) -> Iterator[StmSnapshot]:
    """Train like ``model.learn_scene`` on each scene; yield STM after each fixation.

    The model is trained as if this layer were not there.
    """
    scenes = list(scenes)
    perceiver = model.perceiver
    stm = model.stm[Modality.VISUAL]
    for pass_index in range(passes):
        for scene_index, scene in enumerate(scenes):
            perceiver.start(scene, num_fixations)
            for fixation_index in range(num_fixations):
                size_before = model.ltm.size
                before = {node.id: node.image for node in stm}
                perceiver.move_eye_and_learn()
                yield _snapshot(model, scene, before, size_before,
                                (pass_index, scene_index, fixation_index))


def recall_stm_fens(
    model: Chrest, scene: Scene, num_fixations: int = 20, clear_stm: bool = True,
) -> Iterator[StmSnapshot]:
    """Recall like ``model.scan_scene``; yield STM after each fixation.

    The board recalled so far is ``recalled_fen(model, scene)``.
    """
    perceiver = model.perceiver
    stm = model.stm[Modality.VISUAL]
    if clear_stm:
        stm.clear()
    perceiver.start(scene, num_fixations)
    for fixation_index in range(num_fixations):
        size_before = model.ltm.size
        before = {node.id: node.image for node in stm}
        perceiver.move_eye_and_recognise()
        yield _snapshot(model, scene, before, size_before, (0, 0, fixation_index))


def recalled_fen(model: Chrest, scene: Scene) -> str:
    """The board rebuilt from everything now in visual STM."""
    return scene_to_fen(reconstruct_scene(model, scene))
