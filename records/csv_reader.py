"""Utilities for reading CSV evaluation datasets."""

from __future__ import annotations

import csv
import re
import uuid
from pathlib import Path
from typing import Iterator, Sequence

from .models import StudentRecord

URL_SPLIT_PATTERN = re.compile(r"[，,\s]+")


def extract_image_urls(answer_content: str) -> list[str]:
    if not answer_content:
        return []
    parts = URL_SPLIT_PATTERN.split(answer_content.replace("\n", ","))
    return [part.strip() for part in parts if part.strip().startswith("http")]


def iter_student_records(
    csv_path: Path,
    *,
    question_id_fields: Sequence[str] = ("question_id", "题目ID"),
    study_session_field: str = "study_session_id",
    subject_field: str = "subject_name",
    phase_field: str = "study_type_name",
    answer_field: str = "student_answer",
    limit: int | None = None,
    require_images: bool = True,
) -> Iterator[StudentRecord]:
    with csv_path.open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        count = 0
        for row in reader:
            # 区分新老格式：新格式含 space_content 字段
            is_multi = "space_content" in row

            question_id = _pick_first(row, question_id_fields)
            if not question_id:
                continue

            study_session_id = (row.get(study_session_field) or "").strip()
            subject_name = (row.get(subject_field) or "").strip()
            phase_name = (row.get(phase_field) or "").strip()

            if is_multi:
                answer_content = (row.get("space_content") or "").strip()
                image_urls = extract_image_urls(answer_content)
                if require_images and not image_urls:
                    continue
                yield StudentRecord(
                    question_id=question_id,
                    study_session_id=study_session_id,
                    subject_name=subject_name,
                    phase_name=phase_name,
                    image_urls=image_urls,
                    text_answer=answer_content,
                    answer_record_id=(row.get("answer_record_id") or "").strip(),
                    sub_question_index=int(row.get("sub_question_index") or 0),
                    space_index=int(row.get("space_index") or 0),
                    raw=row,
                )
            else:
                answer_content = (row.get(answer_field) or "").strip()
                image_urls = extract_image_urls(answer_content)
                if require_images and not image_urls:
                    continue
                yield StudentRecord(
                    question_id=question_id,
                    study_session_id=study_session_id,
                    subject_name=subject_name,
                    phase_name=phase_name,
                    image_urls=image_urls,
                    text_answer=answer_content,
                    answer_record_id=f"auto-{uuid.uuid4().hex}",
                    sub_question_index=0,
                    space_index=0,
                    raw=row,
                )

            count += 1
            if limit and count >= limit:
                break


def _pick_first(row: dict, fields: Sequence[str]) -> str:
    for name in fields:
        value = (row.get(name) or "").strip()
        if value:
            return value
    return ""
