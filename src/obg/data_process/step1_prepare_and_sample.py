#!/usr/bin/env python3
"""基于 raw 作答数据完成标准化、过滤、抽样，输出实验输入数据集。

输入示例:
    --src data/answer_record_data/science_data_0226/raw.csv
    --dst data/merged_data/science_data_0226/eval_sample.csv

输出示例:
    data/merged_data/science_data_0226/eval_sample.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from src.obg.question_bank.repository import QuestionRepository

REQUIRED_COLUMNS = [
    "answer_record_id",
    "question_id",
    "subject_name",
    "sub_question_index",
    "space_index",
    "space_content",
    "total_space_num",
]

SORT_COLUMNS = ["subject_name", "answer_record_id", "sub_question_index", "space_index"]


class InvalidRecordError(ValueError):
    """记录与题库 slot 对齐失败时抛出的异常。"""


def _require_columns(df: pd.DataFrame, required: list[str]) -> None:
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"缺少必需列: {missing}")


def _strip_string_columns(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]):
            df[col] = df[col].astype(str).str.strip()
    return df


def _coerce_int(df: pd.DataFrame, cols: list[str]) -> None:
    for col in cols:
        df[col] = pd.to_numeric(df[col], errors="raise").astype(int)


def _ensure_optional_columns(df: pd.DataFrame) -> pd.DataFrame:
    if "white_board_content" not in df.columns:
        print("[step1] white_board_content 不存在，自动补空列")
        df = df.copy()
        df["white_board_content"] = ""
    return df


def _load_question_cache(df: pd.DataFrame, question_storage: Path) -> dict[str, dict]:
    repo = QuestionRepository(question_storage, allow_remote=True)
    qids = sorted(df["question_id"].astype(str).unique().tolist())
    print(f"[step1] 预取题目数量: {len(qids)}")
    cache = repo.fetch_batch(qids, keep_raw_html=False)
    if len(cache) != len(qids):
        missing = [qid for qid in qids if qid not in cache]
        raise RuntimeError(f"[step1] 题目预取不完整，缺失: {missing[:20]}")
    for qid, question in cache.items():
        slots = question.get("slots") or []
        if not slots:
            raise ValueError(f"[step1] 题目 {qid} 的 slots 为空")
    print(f"[step1] 预取完成: 命中 {len(cache)} 题")
    return cache


def _calc_record_stats(df: pd.DataFrame, question_cache: dict[str, dict]) -> pd.DataFrame:
    rows: list[dict[str, int | str]] = []
    skipped: list[tuple[str, str]] = []
    for arid, group in df.groupby("answer_record_id"):
        try:
            qids = group["question_id"].astype(str).unique().tolist()
            if len(qids) != 1:
                raise InvalidRecordError(f"answer_record_id={arid} 对应多个 question_id: {qids}")
            qid = qids[0]
            question = question_cache[qid]
            slots = question.get("slots") or []
            slot_keys = [(int(s.get("sub_question_index") or 0), int(s.get("blank_index") or 0)) for s in slots]
            slot_key_set = set(slot_keys)

            row_keys = [(int(r["sub_question_index"]), int(r["space_index"])) for _, r in group.iterrows()]
            if len(row_keys) != len(set(row_keys)):
                raise InvalidRecordError(f"answer_record_id={arid} 存在重复(sub_question_index,space_index)")

            extra_keys = [k for k in row_keys if k not in slot_key_set]
            if extra_keys:
                raise InvalidRecordError(f"answer_record_id={arid} 存在题目 slots 外的空位: {extra_keys}")

            group_by_key = {(int(r["sub_question_index"]), int(r["space_index"])): r for _, r in group.iterrows()}
            non_empty_count = 0
            for key in slot_keys:
                row = group_by_key.get(key)
                if row is None:
                    continue
                space_non_empty = str(row["space_content"]).strip() != ""
                wb_non_empty = str(row["white_board_content"]).strip() != ""
                if space_non_empty or wb_non_empty:
                    non_empty_count += 1

            expected_slots = len(slot_keys)
            empty_slots = expected_slots - non_empty_count
            rows.append(
                {
                    "answer_record_id": str(arid),
                    "question_id": qid,
                    "subject_name": str(group["subject_name"].iloc[0]),
                    "expected_slots": expected_slots,
                    "non_empty_count": non_empty_count,
                    "empty_slots": empty_slots,
                }
            )
        except InvalidRecordError as exc:
            skipped.append((str(arid), str(exc)))
            print(f"[step1][skip] {exc}")
            continue
    if skipped:
        print(f"[step1] 跳过异常记录数: {len(skipped)}")
    return pd.DataFrame(rows)


def _filter_complete_records(
    df: pd.DataFrame,
    question_storage: Path,
    max_empty_slots_per_record: int | None,
) -> pd.DataFrame:
    question_cache = _load_question_cache(df, question_storage)
    record_stats = _calc_record_stats(df, question_cache)
    keep_stats = record_stats[record_stats["expected_slots"] > 0].copy()
    if max_empty_slots_per_record is not None:
        if max_empty_slots_per_record < 0:
            raise ValueError("--max-empty-slots-per-record 必须大于等于 0")
        before_count = len(keep_stats)
        keep_stats = keep_stats[keep_stats["empty_slots"] <= max_empty_slots_per_record]
        print(
            f"[step1] 空白空数过滤: answer_record_id {before_count} -> {len(keep_stats)} "
            f"(max_empty_slots={max_empty_slots_per_record})"
        )
    keep_ids = set(keep_stats["answer_record_id"].astype(str))
    out_df = df[df["answer_record_id"].astype(str).isin(keep_ids)].copy()
    print(f"[step1] 完整性过滤(按题目真实slots): answer_record_id {len(record_stats)} -> {len(keep_stats)}")
    print(f"[step1] 完整性过滤后数据行数: {len(out_df)}")
    return out_df


def _sample_by_subject(
    df: pd.DataFrame,
    per_subject: int,
    seed: int,
    subjects: list[str] | None,
) -> pd.DataFrame:
    if per_subject <= 0:
        raise ValueError("--per-subject 必须大于 0")

    work_df = df.copy()
    if subjects:
        work_df = work_df[work_df["subject_name"].isin(subjects)].copy()
        print(f"[step1] 学科过滤后行数: {len(work_df)}，学科: {subjects}")

    record_subject = (
        work_df[["answer_record_id", "subject_name"]]
        .drop_duplicates(subset=["answer_record_id"])
        .reset_index(drop=True)
    )
    sampled_ids: list[str] = []
    for subject, group in record_subject.groupby("subject_name"):
        ids = group["answer_record_id"].astype(str).tolist()
        take = min(per_subject, len(ids))
        chosen = pd.Series(ids).sample(n=take, random_state=seed).tolist()
        sampled_ids.extend(chosen)
        print(f"[step1] 学科={subject}, 可选记录={len(ids)}, 抽样记录={take}")

    out_df = work_df[work_df["answer_record_id"].astype(str).isin(set(sampled_ids))].copy()
    print(f"[step1] 抽样后行数: {len(out_df)}")
    return out_df


def prepare_and_sample(
    src: Path,
    dst: Path,
    question_storage: Path,
    per_subject: int,
    seed: int,
    subjects: list[str] | None,
    max_empty_slots_per_record: int | None,
) -> None:
    """执行 step1：标准化 + 过滤 + 抽样。

    输入示例:
        src=Path("data/answer_record_data/science_data_0226/raw.csv")
    输出示例:
        dst=Path("data/merged_data/science_data_0226/eval_sample.csv")
    """
    print(f"[step1] 读取 raw 数据: {src}")
    df = pd.read_csv(src, encoding="utf-8")
    print(f"[step1] 原始行数: {len(df)}")

    _require_columns(df, REQUIRED_COLUMNS)
    df = _ensure_optional_columns(df)
    df = _strip_string_columns(df)
    _coerce_int(df, ["sub_question_index", "space_index", "total_space_num"])

    filtered_df = _filter_complete_records(
        df,
        question_storage=question_storage,
        max_empty_slots_per_record=max_empty_slots_per_record,
    )
    sampled_df = _sample_by_subject(filtered_df, per_subject=per_subject, seed=seed, subjects=subjects)
    sampled_df = sampled_df.sort_values(by=SORT_COLUMNS, kind="stable").reset_index(drop=True)

    dst.parent.mkdir(parents=True, exist_ok=True)
    sampled_df.to_csv(dst, index=False, encoding="utf-8")
    sampled_record_count = sampled_df["answer_record_id"].astype(str).nunique()
    print(f"[step1] 输出完成: {dst}")
    print(f"[step1] 输出记录数: answer_record_id={sampled_record_count}, rows={len(sampled_df)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="step1: 标准化 raw 作答数据并按学科抽样")
    parser.add_argument("--src", required=True, help="raw CSV 路径")
    parser.add_argument("--dst", required=True, help="输出 eval_sample.csv 路径")
    parser.add_argument("--question-storage", default="data/json_data", help="题目 JSON 存储路径")
    parser.add_argument("--per-subject", type=int, default=200, help="每学科抽样 answer_record_id 数量")
    parser.add_argument("--seed", type=int, default=42, help="随机种子")
    parser.add_argument("--subjects", nargs="+", help="只处理指定学科，多个学科用空格分隔")
    parser.add_argument(
        "--max-empty-slots-per-record",
        type=int,
        help="每个 answer_record_id 最多允许多少个空白未作答（按 total_space_num - 非空作答数 计算）",
    )
    args = parser.parse_args()

    prepare_and_sample(
        src=Path(args.src),
        dst=Path(args.dst),
        question_storage=Path(args.question_storage),
        per_subject=args.per_subject,
        seed=args.seed,
        subjects=args.subjects,
        max_empty_slots_per_record=args.max_empty_slots_per_record,
    )


if __name__ == "__main__":
    main()
