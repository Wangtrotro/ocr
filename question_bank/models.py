"""Data structures describing parsed questions and their parts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(slots=True)
class QuestionPart:
    """Represents a single sub-question/blank for a larger item."""

    index: int
    stem: str
    options: List[str] = field(default_factory=list)
    answer: str = ""
    analysis: str = ""
    title: Optional[str] = None

    def display_name(self) -> str:
        return self.title or f"子题{self.index}"


@dataclass(slots=True)
class Question:
    """Container for an entire question including optional sub-parts."""

    question_id: str
    stem: str
    options: List[str] = field(default_factory=list)
    answer: str = ""
    analysis: str = ""
    parts: List[QuestionPart] = field(default_factory=list)

    def has_parts(self) -> bool:
        return bool(self.parts)
