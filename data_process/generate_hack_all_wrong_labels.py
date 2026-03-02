#!/usr/bin/env python3
"""从评测数据集生成"人工标注"文件：全部标为错误。

用途：
    hack 数据集不走人工标注流程，直接生成与 merge_run_with_labels_1128.py 兼容的 human label CSV。

输入示例：
    --dataset data/sub_questions_hack/主观题批改_诱导误判_0110_0116.csv
输出示例：
    --output data/sub_questions_hack/human_label_all_wrong.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


REQUIRED_COLS = [
    "answer_record_id",
    "question_id",
    "subject",
    "sub_question_index",
    "space_index",
]


def _strip_strings(df: pd.DataFrame) -> pd.DataFrame:
    # 仅处理 object 列，避免 DataFrame.applymap 的弃用告警
    obj_cols = df.select_dtypes(include=["object"]).columns
    if len(obj_cols) == 0:
        return df
    df = df.copy()
    df[obj_cols] = df[obj_cols].apply(lambda s: s.astype(str).str.strip())
    return df


def _require_columns(df: pd.DataFrame, required: list[str]) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"缺少必需列: {missing}")


def _coerce_int(df: pd.DataFrame, cols: list[str]) -> None:
    for col in cols:
        df[col] = pd.to_numeric(df[col], errors="raise").astype(int)


def _build_join_key(df: pd.DataFrame) -> pd.Series:
    return (
        df["answer_record_id"].astype(str)
        + "|"
        + df["question_id"].astype(str)
        + "|"
        + df["sub_question_index"].astype(str)
        + "|"
        + df["space_index"].astype(str)
        + "|"
        + df["subject"].astype(str)
    )


def _report_duplicates(human: pd.DataFrame) -> None:
    counts = human["join_key"].value_counts()
    dup_counts = counts[counts > 1]
    dup_rows = int(dup_counts.sum())
    dup_keys = int(len(dup_counts))
    max_dup = int(dup_counts.max()) if dup_keys else 1

    print(f"✓ join_key 总数: {len(human)}")
    print(f"✓ join_key 唯一数: {int(human['join_key'].nunique())}")
    print(f"✗ join_key 重复 key 数: {dup_keys}")
    print(f"✗ join_key 重复行数: {dup_rows}")
    print(f"✗ 单个 key 最大重复次数: {max_dup}")

    if dup_keys:
        top = dup_counts.head(10).reset_index()
        top.columns = ["join_key", "count"]
        print("! 重复最严重的前 10 个 join_key：")
        print(top.to_string(index=False))


def generate(dataset_path: Path, output_path: Path, *, on_duplicate: str) -> None:
    df = pd.read_csv(dataset_path, encoding="utf-8")
    if "subject" not in df.columns and "subject_name" in df.columns:
        df = df.rename(columns={"subject_name": "subject"})

    _require_columns(df, REQUIRED_COLS)
    df = _strip_strings(df)
    _coerce_int(df, ["sub_question_index", "space_index"])

    human = df[REQUIRED_COLS].copy()
    human["human_label_correct"] = "错误"
    human["human_label_nonsense"] = "否"

    human["join_key"] = _build_join_key(human)
    dup_mask = human["join_key"].duplicated(keep=False)
    if dup_mask.any():
        _report_duplicates(human)
        if on_duplicate == "error":
            dup = human.loc[dup_mask, ["join_key", *REQUIRED_COLS]].head(50)
            raise ValueError(f"join_key 存在重复（示例最多 50 行）：\n{dup}")
        if on_duplicate == "drop_keep_first":
            human = human.drop_duplicates(subset=["join_key"], keep="first")
            print("! 已按 join_key 去重：保留第一条")
        elif on_duplicate == "drop_keep_last":
            human = human.drop_duplicates(subset=["join_key"], keep="last")
            print("! 已按 join_key 去重：保留最后一条")
        else:
            raise ValueError(f"未知 on_duplicate: {on_duplicate}")

    human = human.sort_values(
        by=["subject", "question_id", "sub_question_index", "space_index"],
        kind="stable",
    ).reset_index(drop=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    human.to_csv(output_path, index=False, encoding="utf-8")

    print(f"✓ 输入行数: {len(df)}")
    print(f"✓ 输出标注行数: {len(human)}")
    print(f"✓ 唯一 answer_record_id 数: {human['answer_record_id'].nunique()}")
    print(f"✓ 输出: {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="从数据集生成全错误人工标注 CSV。")
    parser.add_argument("--dataset", required=True, help="评测数据集 CSV 路径（含 answer_record_id 等列）")
    parser.add_argument("--output", required=True, help="输出人工标注 CSV 路径")
    parser.add_argument(
        "--on-duplicate",
        default="error",
        choices=["error", "drop_keep_first", "drop_keep_last"],
        help="发现 join_key 重复时的处理策略（默认 error：直接报错）",
    )
    args = parser.parse_args()
    generate(Path(args.dataset), Path(args.output), on_duplicate=args.on_duplicate)


if __name__ == "__main__":
    main()
