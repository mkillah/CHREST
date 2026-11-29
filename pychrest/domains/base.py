"""What the model knows about the kind of scene it is looking at."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..patterns import Pattern
from ..scene import Scene, Square

if TYPE_CHECKING:
    from ..model import Chrest


class Domain:
    """A domain with no special knowledge. Subclass it to add some."""

    # Stored in saved models, to check that they are loaded with the same domain.
    name = "generic"

    def normalise(self, pattern: Pattern) -> Pattern:
        """Put a pattern into a standard form before it is sorted or stored."""
        return pattern

    def salient_squares(self, scene: Scene, model: Chrest) -> list[Square]:
        """Squares that attract the first few fixations."""
        return list(scene.squares())

    def movement_squares(self, scene: Scene, square: Square) -> list[Square]:
        """Squares that the item on ``square`` could move to."""
        return []
