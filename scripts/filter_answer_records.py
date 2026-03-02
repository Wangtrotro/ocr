#!/usr/bin/env python3
"""预取题目并筛选作答完整的 answer_record_id。"""

from pathlib import Path
import argparse
import json
import pandas as pd
import traceback
from src.obg.question_bank.repository import QuestionRepository


def load_questions(qids, storage: Path):
    repo = QuestionRepository(storage, allow_remote=True)
    cache = {}
    for qid in qids:
        try:
            cache[qid] = repo.fetch(qid)
            print(f"✓ fetched question {qid}")
        except Exception as exc:
            print(f"✗ 拉取题目 {qid} 失败: {exc}")
            traceback.print_exc()
    return cache


def filter_records(
    src: Path,
    dst: Path,
    storage: Path,
    *,
    ignore_slot_fill: bool = False,
    max_per_subject: int | None = None,
):
    df = pd.read_csv(src)
    if "answer_record_id" not in df.columns or "question_id" not in df.columns:
        raise ValueError("CSV 缺少 answer_record_id 或 question_id 列")

    df["answer_record_id"] = df["answer_record_id"].astype(str)
    df["question_id"] = df["question_id"].astype(str)

    qids = df["question_id"].unique().tolist()
    q_cache = load_questions(qids, storage)

    keep_info: list[dict] = []
    for arid, g in df.groupby("answer_record_id"):
        qid = g["question_id"].iloc[0]
        subject_name = (g["subject_name"].iloc[0] or "").strip() if "subject_name" in g.columns else ""
        question = q_cache.get(qid)
        if not question:
            print(f"✗ 跳过 {arid}, 题目 {qid} 未取到")
            continue
        slots = question.get("slots") or []
        slot_count = len(slots)
        if ignore_slot_fill:
            row_count = len(g)
            if slot_count > 0 and row_count == slot_count:
                keep_info.append({"answer_record_id": arid, "subject_name": subject_name})
                print(f"✓ 保留 {arid} (question {qid}), slots={slot_count}, 行数={row_count}")
            else:
                reason = "条数不匹配"
                if slot_count > 0 and row_count > slot_count:
                    reason = "条数不匹配，slots错误"
                print(f"- 丢弃 {arid} (question {qid}), slots={slot_count}, 行数={row_count} ({reason})")
            continue

        # 非空行
        non_empty = g[g["space_content"].notna() & (g["space_content"].astype(str).str.strip() != "")]
        if slot_count > 0 and len(non_empty) == slot_count:
            keep_info.append({"answer_record_id": arid, "subject_name": subject_name})
            print(f"✓ 保留 {arid} (question {qid}), slots={slot_count}, 非空作答={len(non_empty)} (填满)")
        else:
            print(f"- 丢弃 {arid} (question {qid}), slots={slot_count}, 非空作答={len(non_empty)}")

    def _print_counts(tag: str, items: list[dict]) -> None:
        counts: dict[str, int] = {}
        for item in items:
            subj = item.get("subject_name", "") or ""
            counts[subj] = counts.get(subj, 0) + 1
        print(f"{tag} per subject (unique answer_record_id): {counts}")

    _print_counts("Before cap", keep_info)

    if max_per_subject is not None:
        capped: list[dict] = []
        subj_seen: dict[str, int] = {}
        for item in keep_info:
            subj = item.get("subject_name", "") or ""
            cnt = subj_seen.get(subj, 0)
            if cnt >= max_per_subject:
                continue
            subj_seen[subj] = cnt + 1
            capped.append(item)
        keep_info = capped
        _print_counts("After cap", keep_info)

    keep_ids = [item["answer_record_id"] for item in keep_info]
    out_df = df[df["answer_record_id"].isin(keep_ids)]
    dst.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(dst, index=False, encoding="utf-8")
    print(f"✓ 筛选完成，保留 {len(keep_ids)} 个 answer_record_id，共 {len(out_df)} 行 -> {dst}")


def main():
    parser = argparse.ArgumentParser(description="预取题目并筛选作答完整的 answer_record_id")
    parser.add_argument("--src", required=True, help="源 CSV 路径")
    parser.add_argument("--dst", required=True, help="输出筛选后 CSV 路径")
    parser.add_argument("--question-storage", default="data/json_data", help="题目 JSON 存储目录")
    parser.add_argument(
        "--ignore-slot-fill",
        action="store_true",
        help="忽略作答是否为空，仅校验记录条数与 slot 数量匹配",
    )
    parser.add_argument(
        "--max-per-subject",
        type=int,
        help="每个学科最多保留的 answer_record_id 数量（按输入顺序截断）",
    )
    args = parser.parse_args()
    filter_records(
        Path(args.src),
        Path(args.dst),
        Path(args.question_storage),
        ignore_slot_fill=args.ignore_slot_fill,
        max_per_subject=args.max_per_subject,
    )


if __name__ == "__main__":
    main()
