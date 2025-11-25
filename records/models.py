"""Data models for CSV-based student answer records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass(slots=True)
class StudentRecord:
    question_id: str
    study_session_id: str
    subject_name: str = ""
    phase_name: str = ""
    image_urls: List[str] = field(default_factory=list)
    text_answer: str = ""
    answer_record_id: str | None = None
    sub_question_index: int | None = None
    space_index: int | None = None
    raw: Dict[str, str] = field(default_factory=dict)

    def record_key(self) -> str:
        parts = [
            self.question_id or "unknown_qid",
            self.study_session_id or "unknown_session",
        ]
        if self.sub_question_index is not None:
            parts.append(f"sub{self.sub_question_index}")
        if self.space_index is not None:
            parts.append(f"space{self.space_index}")
        return "__".join(parts)
