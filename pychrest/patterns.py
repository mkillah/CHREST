"""Patterns: the only kind of data that CHREST perceives, stores and compares."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import Iterable, Iterator, NamedTuple, Union


class Modality(Enum):
    VISUAL = "visual"
    VERBAL = "verbal"
    ACTION = "action"


class ItemSquare(NamedTuple):
    """An item at a location. Column and row count from 1 (as in jchrest)."""

    item: str
    column: int
    row: int

    def __str__(self) -> str:
        return f"[{self.item} {self.column} {self.row}]"


Primitive = Union[str, int, ItemSquare]


@dataclass(frozen=True)
class Pattern:
    """An immutable, ordered list of primitives.

    ``finished`` is the end marker, shown as ``$``. A finished pattern only
    matches a pattern that is identical to it; an unfinished one matches any
    pattern that it is a prefix of.
    """

    items: tuple[Primitive, ...] = ()
    modality: Modality = Modality.VISUAL
    finished: bool = False

    @classmethod
    def visual(cls, items: Iterable[Primitive], finished: bool = False) -> Pattern:
        return cls(tuple(items), Modality.VISUAL, finished)

    @classmethod
    def verbal(cls, items: Iterable[Primitive], finished: bool = False) -> Pattern:
        return cls(tuple(items), Modality.VERBAL, finished)

    @classmethod
    def action(cls, items: Iterable[Primitive], finished: bool = False) -> Pattern:
        return cls(tuple(items), Modality.ACTION, finished)

    def __len__(self) -> int:
        return len(self.items)

    def __iter__(self) -> Iterator[Primitive]:
        return iter(self.items)

    def __str__(self) -> str:
        parts = [str(item) for item in self.items]
        if self.finished:
            parts.append("$")
        return " ".join(["<", *parts, ">"])

    def with_finished(self, finished: bool) -> Pattern:
        return replace(self, finished=finished)

    def first_item(self) -> Pattern:
        """The first primitive alone (or nothing, if empty), unfinished."""
        return Pattern(self.items[:1], self.modality)

    def matches(self, other: Pattern) -> bool:
        """True if this pattern is a prefix of ``other`` (see class docs)."""
        if self.modality is not other.modality:
            return False
        if self.finished:
            return other.finished and self.items == other.items
        return self.items == other.items[: len(self.items)]

    def remove(self, prefix: Pattern) -> Pattern:
        """What is left of this pattern after the part it shares with ``prefix``."""
        shared = 0
        for mine, theirs in zip(self.items, prefix.items):
            if mine != theirs:
                break
            shared += 1
        rest = self.items[shared:]
        finished = self.finished and (bool(rest) or not prefix.finished)
        return Pattern(rest, self.modality, finished)

    def append(self, other: Pattern) -> Pattern:
        return Pattern(self.items + other.items, self.modality, other.finished)

    def is_similar_to(self, other: Pattern, threshold: int) -> bool:
        """True if at least ``threshold`` of this pattern's items are in ``other``."""
        shared = 0
        for item in self.items:
            if item in other.items:
                shared += 1
                # As in jchrest, only a *leading* match is used up.
                other = other.remove(Pattern((item,), self.modality))
            if shared >= threshold:
                return True
        return False
