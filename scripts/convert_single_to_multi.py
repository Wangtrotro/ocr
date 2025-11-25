#!/usr/bin/env python3
"""将单题单空格式的CSV转换为子题/多空统一格式。

输入示例（老格式字段）:
    student_id,subject_name,...,question_id,...,student_answer,qb_content,qb_answer,qb_analysis,llm_result,llm_analysis,llm_irrelevant

输出示例（新格式字段）:
    answer_record_id,student_id,subject_name,...,sub_question_index,space_index,space_content,space_result,...

用法:
    uv run python scripts/convert_single_to_multi.py \
      --src data/single_question.csv \
      --dst data/sub_questions/converted.csv
"""

from __future__ import annotations

import argparse
import csv
import uuid
from pathlib import Path


TARGET_FIELDS = [
    "answer_record_id",
    "student_id",
    "subject_name",
    "study_type_name",
    "study_session_id",
    "answer_duration",
    "answer_time",
    "answer_date",
    "answer_result",
    "question_id",
    "question_type_name",
    "answer_type",
    "evaluation_type",
    "school_id",
    "school_name",
    "parent_question_type",
    "sub_question_index",
    "qb_content",
    "qb_answer",
    "qb_analysis",
    "sub_question_id",
    "sub_question_type",
    "sub_question_answer_result",
    "total_space_num",
    "space_index",
    "has_img",
    "space_content",
    "space_result",
    "space_ai_evaluation",
    "space_accept_ai_evaluation",
    "space_evaluation_type",
    "space_answer_type",
]


def detect_has_img(text: str) -> int:
    text = (text or "").strip()
    return 1 if text.startswith("http") else 0


def map_row(row: dict) -> dict:
    student_answer = row.get("student_answer", "")
    answer_result = row.get("answer_result", "")
    question_id = row.get("question_id", "")
    question_type_name = row.get("question_type_name", "")
    answer_record_id = row.get("answer_record_id") or f"auto-{uuid.uuid4().hex}"

    mapped = {
        "answer_record_id": answer_record_id,
        "student_id": row.get("student_id", ""),
        "subject_name": row.get("subject_name", ""),
        "study_type_name": row.get("study_type_name", ""),
        "study_session_id": row.get("study_session_id", ""),
        "answer_duration": row.get("answer_duration", ""),
        "answer_time": row.get("answer_time", ""),
        "answer_date": row.get("answer_date", ""),
        "answer_result": answer_result,
        "question_id": question_id,
        "question_type_name": question_type_name,
        "answer_type": row.get("answer_type", ""),
        "evaluation_type": row.get("evaluation_type", ""),
        "school_id": row.get("school_id", ""),
        "school_name": row.get("school_name", ""),
        "parent_question_type": question_type_name,
        "sub_question_index": 0,
        "qb_content": row.get("qb_content", ""),
        "qb_answer": row.get("qb_answer", ""),
        "qb_analysis": row.get("qb_analysis", ""),
        "sub_question_id": f"{question_id}_sub0" if question_id else "",
        "sub_question_type": question_type_name,
        "sub_question_answer_result": answer_result,
        "total_space_num": 1,
        "space_index": 0,
        "has_img": detect_has_img(student_answer),
        "space_content": student_answer,
        "space_result": row.get("llm_result") or answer_result,
        "space_ai_evaluation": row.get("llm_analysis", ""),
        "space_accept_ai_evaluation": row.get("llm_irrelevant", ""),
        "space_evaluation_type": row.get("evaluation_type", ""),
        "space_answer_type": row.get("answer_type", ""),
    }
    return mapped


def convert(src: Path, dst: Path) -> None:
    with src.open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = [map_row(row) for row in reader]

    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=TARGET_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(f"✓ 转换完成 -> {dst} (共 {len(rows)} 行)")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="单题单空 CSV 转统一多子题/多空格式")
    parser.add_argument("--src", required=True, help="源CSV路径（老格式）")
    parser.add_argument("--dst", required=True, help="输出CSV路径（新格式）")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    convert(Path(args.src), Path(args.dst))


if __name__ == "__main__":
    main()
