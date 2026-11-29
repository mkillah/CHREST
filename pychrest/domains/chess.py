"""Chess. White (upper case) starts on rows 6-7, and black on rows 0-1."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..patterns import ItemSquare, Pattern, Primitive
from ..scene import Scene, Square
from .base import Domain

if TYPE_CHECKING:
    from ..model import Chrest

_PIECE_ORDER = {piece: order for order, piece in enumerate("PpKkBbNnQqRr")}

_STRAIGHT = [(-1, 0), (1, 0), (0, -1), (0, 1)]
_DIAGONAL = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
_KNIGHT = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]

# piece -> (directions, whether it can move more than one step)
_MOVES = {
    "K": (_STRAIGHT + _DIAGONAL, False),
    "N": (_KNIGHT, False),
    "Q": (_STRAIGHT + _DIAGONAL, True),
    "R": (_STRAIGHT, True),
    "B": (_DIAGONAL, True),
}


def _sort_key(primitive: Primitive) -> tuple[int, int, int]:
    if not isinstance(primitive, ItemSquare) or primitive.item not in _PIECE_ORDER:
        raise ValueError(f"not a chess piece on a square: {primitive!r}")
    return _PIECE_ORDER[primitive.item], primitive.column, primitive.row


class ChessDomain(Domain):
    name = "chess"

    def normalise(self, pattern: Pattern) -> Pattern:
        """Remove duplicates, and sort by piece, column and row.

        As in jchrest, this also removes any end marker.
        """
        items = sorted(set(pattern.items), key=_sort_key)
        return Pattern(tuple(items), pattern.modality)

    def salient_squares(self, scene: Scene, model: Chrest) -> list[Square]:
        """Novices look at the larger pieces, and experts at the attacking ones."""
        if model.is_experienced:
            return self.attacking_pieces(scene)
        return self.large_pieces(scene)

    def large_pieces(self, scene: Scene) -> list[Square]:
        return [square for square in scene.squares()
                if not scene.is_empty(square) and scene.get(square) not in "Pp"]

    def attacking_pieces(self, scene: Scene) -> list[Square]:
        """Pieces that are on the opponent's half of the board."""
        half = scene.height // 2
        return [square for square in scene.squares()
                if (scene.get(square).islower() and square.row >= half)
                or (scene.get(square).isupper() and square.row < half)]

    def movement_squares(self, scene: Scene, square: Square) -> list[Square]:
        """Where a piece could go, ignoring check, castling and en passant."""
        piece = scene.get(square)
        if piece in ("P", "p"):
            return self._pawn_squares(scene, square)
        if piece.upper() not in _MOVES:
            return []

        directions, repeats = _MOVES[piece.upper()]
        squares = []
        for row_step, column_step in directions:
            target = Square(square.row + row_step, square.column + column_step)
            while target in scene:
                if not scene.is_empty(target):
                    if self._are_opponents(piece, scene.get(target)):
                        squares.append(target)
                    break
                squares.append(target)
                if not repeats:
                    break
                target = Square(target.row + row_step, target.column + column_step)
        return squares

    def _pawn_squares(self, scene: Scene, square: Square) -> list[Square]:
        pawn = scene.get(square)
        step, start_row = (-1, scene.height - 2) if pawn == "P" else (1, 1)

        squares = []
        ahead = Square(square.row + step, square.column)
        if ahead in scene and scene.is_empty(ahead):
            squares.append(ahead)
            two_ahead = Square(ahead.row + step, square.column)
            if (square.row == start_row and two_ahead in scene
                    and scene.is_empty(two_ahead)):
                squares.append(two_ahead)
        for column in (square.column - 1, square.column + 1):
            target = Square(square.row + step, column)
            if self._are_opponents(pawn, scene.get(target)):
                squares.append(target)
        return squares

    @staticmethod
    def _are_opponents(piece: str, other: str) -> bool:
        return (piece.isupper() and other.islower()) or (
            piece.islower() and other.isupper())
