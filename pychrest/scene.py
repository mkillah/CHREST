"""Two-dimensional scenes, and a reader for 'visual-search' data files.

Convention: a ``Square`` is always (row, column), counting from 0. Only
``ItemSquare`` counts from 1; convert with ``to_item_square``/``to_square``.
"""

from __future__ import annotations

import os
import warnings
from typing import Iterator, NamedTuple, Sequence

from .patterns import ItemSquare, Pattern

EMPTY = "."


class Square(NamedTuple):
    row: int
    column: int


def to_item_square(item: str, square: Square) -> ItemSquare:
    return ItemSquare(item, square.column + 1, square.row + 1)


def to_square(item: ItemSquare) -> Square:
    return Square(item.row - 1, item.column - 1)


class Scene:
    def __init__(self, name: str, height: int, width: int):
        self.name = name
        self.height = height
        self.width = width
        self._grid = [[EMPTY] * width for _ in range(height)]

    @classmethod
    def from_rows(cls, name: str, rows: Sequence[str]) -> Scene:
        if not rows or any(len(row) != len(rows[0]) for row in rows):
            raise ValueError(f"{name}: rows must be non-empty and of equal length")
        scene = cls(name, len(rows), len(rows[0]))
        scene._grid = [list(row) for row in rows]
        return scene

    def rows(self) -> list[str]:
        return ["".join(row) for row in self._grid]

    def __contains__(self, square: Square) -> bool:
        return 0 <= square.row < self.height and 0 <= square.column < self.width

    def get(self, square: Square) -> str:
        """The item on a square; squares outside the scene are empty."""
        return self._grid[square.row][square.column] if square in self else EMPTY

    def set(self, square: Square, item: str) -> None:
        if square not in self:
            raise IndexError(f"{square} is outside scene {self.name!r}")
        self._grid[square.row][square.column] = item

    def is_empty(self, square: Square) -> bool:
        return self.get(square) == EMPTY

    def squares(self) -> Iterator[Square]:
        for row in range(self.height):
            for column in range(self.width):
                yield Square(row, column)

    def view(self, centre: Square, size: int) -> Pattern:
        """Items within ``size`` squares of ``centre``, column by column."""
        items = []
        for column in range(centre.column - size, centre.column + size + 1):
            for row in range(centre.row - size, centre.row + size + 1):
                square = Square(row, column)
                if not self.is_empty(square):
                    items.append(to_item_square(self.get(square), square))
        return Pattern.visual(items)

    # -- Comparing this (original) scene with a recalled one

    def count_items(self) -> int:
        return sum(not self.is_empty(square) for square in self.squares())

    def count_shared(self, recalled: Scene) -> int:
        return sum(
            not self.is_empty(square) and self.get(square) == recalled.get(square)
            for square in self.squares()
        )

    def precision(self, recalled: Scene) -> float:
        """Proportion of the recalled items that are correct."""
        total = recalled.count_items()
        return self.count_shared(recalled) / total if total else 0.0

    def recall(self, recalled: Scene) -> float:
        """Proportion of this scene's items that were recalled."""
        total = self.count_items()
        return self.count_shared(recalled) / total if total else 0.0

    def errors_of_omission(self, recalled: Scene) -> int:
        return self.count_items() - self.count_shared(recalled)

    def errors_of_commission(self, recalled: Scene) -> int:
        return recalled.count_items() - self.count_shared(recalled)


def read_scenes(path: str | os.PathLike) -> Iterator[Scene]:
    """Yield the scenes of a 'visual-search' file one at a time.

    The file is streamed, so large files do not have to fit in memory; use
    ``itertools.islice`` to take or skip some of the scenes. If the file is
    cut off part way through its last scene, that scene is skipped with a
    warning. A bad row anywhere else is an error.
    """
    with open(path, encoding="utf-8") as file:
        lines = (line.strip() for line in file)
        lines = (line for line in lines if line)
        if next(lines, None) != "visual-search":
            raise ValueError(f"{path}: expected 'visual-search' on the first line")
        try:
            height, width = map(int, next(lines, "").split())
        except ValueError:
            raise ValueError(f"{path}: expected 'height width' on the second line") from None

        rows: list[str] = []
        count = 0
        for line in lines:
            if len(line) != width:
                if len(line) < width and next(lines, None) is None:
                    rows.append(line)  # the file ends here, so it was cut off
                    break
                raise ValueError(f"{path}: scene {count + 1} has a bad row: {line!r}")
            rows.append(line)
            if len(rows) == height:
                count += 1
                yield Scene.from_rows(f"scene-{count}", rows)
                rows = []
        if rows:
            warnings.warn(f"{path}: skipped scene {count + 1}, which is incomplete")
