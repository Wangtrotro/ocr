#!/usr/bin/env python3
"""清洗人工标注 CSV，校验关键字段并输出标准化文件。

输入示例（原始）：
    data/human_label_result/human_label_1128.csv
输出示例（清洗后）：
    data/human_label_result/human_label_1128_clean.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List, Tuple

import pandas as pd

# 需要保留并重命名的列
RENAME_MAP = {
    "answer_record_id": "answer_record_id",
    "题目ID": "question_id",
    "sub_question_index": "sub_question_index",
    "space_index": "space_index",
    "学科": "subject",
    "人工判答结果": "human_label_correct",
    "人工判断是否为乱答": "human_label_nonsense",
}

CORRECT_LABELS = {"正确", "错误", "部分正确"}
NON_EVAL_CORRECT_LABELS = {"未作答", "不确定-字迹不清"}
NONSENSE_LABELS = {"是", "否"}


def _strip_strings(df: pd.DataFrame) -> pd.DataFrame:
    """去掉字符串字段的首尾空白。"""
    object_columns = df.select_dtypes(include=["object", "string"]).columns
    if len(object_columns) == 0:
        return df
    df = df.copy()
    for column in object_columns:
        df[column] = df[column].map(lambda value: value.strip() if isinstance(value, str) else value)
    return df


def _require_columns(df: pd.DataFrame, required: List[str]) -> None:
    """校验必需列，不存在即抛异常。"""
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"缺少必需列: {missing}")


def _require_not_empty(df: pd.DataFrame, cols: List[str]) -> None:
    """校验列不为空字符串或缺失。"""
    for col in cols:
        if df[col].isna().any() or (df[col].astype(str).str.strip() == "").any():
            raise ValueError(f"列 {col} 存在空值，请补齐后再运行。")


def _coerce_int(df: pd.DataFrame, cols: List[str]) -> None:
    """将指定列转为整数，遇到非法值直接抛异常。"""
    for col in cols:
        try:
            df[col] = pd.to_numeric(df[col], errors="raise").astype(int)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"列 {col} 无法转换为整数，请检查数据。") from exc


def _normalize_labels(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """规范化标签，返回 df 及被忽略的正确性标签列表。"""
    # 正确性标签
    unknown_correct = set(df["human_label_correct"]) - CORRECT_LABELS - NON_EVAL_CORRECT_LABELS
    if unknown_correct:
        raise ValueError(f"发现未知的人工判答结果: {sorted(unknown_correct)}，请先规范后再运行。")

    df["human_label_correct_normalized"] = df["human_label_correct"].where(
        df["human_label_correct"].isin(CORRECT_LABELS),
        other="",
    )
    ignored_correct = sorted(
        set(df["human_label_correct"]) & NON_EVAL_CORRECT_LABELS,
        key=lambda x: x,
    )

    # 乱答标签
    unknown_nonsense = set(df["human_label_nonsense"]) - NONSENSE_LABELS
    if unknown_nonsense:
        raise ValueError(f"发现未知的乱答标注: {sorted(unknown_nonsense)}，请先规范后再运行。")
    df["human_is_nonsense"] = df["human_label_nonsense"].map({"是": True, "否": False})

    return df, ignored_correct


def _build_join_key(df: pd.DataFrame) -> pd.DataFrame:
    """构造复合主键，确保唯一性。"""
    df["join_key"] = (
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
    duplicates = df[df["join_key"].duplicated(keep=False)]
    if not duplicates.empty:
        raise ValueError(
            f"复合主键存在重复，请检查：\n{duplicates[['join_key','answer_record_id','question_id','sub_question_index','space_index','subject']]}"
        )
    return df


def process(input_path: Path, output_path: Path) -> None:
    """读取原始标注，清洗并写出。

    输入示例：
        input_path = Path("data/human_label_result/human_label_1128.csv")
    输出示例：
        output_path = Path("data/human_label_result/human_label_1128_clean.csv")
    """
    df = pd.read_csv(input_path, encoding="utf-8-sig")
    _require_columns(df, list(RENAME_MAP.keys()))
    df = df[list(RENAME_MAP.keys())].rename(columns=RENAME_MAP)
    df = _strip_strings(df)

    _require_not_empty(df, ["answer_record_id", "question_id", "subject", "human_label_correct", "human_label_nonsense"])
    _require_not_empty(df, ["sub_question_index", "space_index"])
    _coerce_int(df, ["sub_question_index", "space_index"])

    df, ignored_correct = _normalize_labels(df)
    df = _build_join_key(df)

    df = df.sort_values(
        by=["subject", "question_id", "sub_question_index", "space_index"],
        kind="stable",
    ).reset_index(drop=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, encoding="utf-8")

    print(f"✓ 已写出清洗结果: {output_path}，共 {len(df)} 行")
    if ignored_correct:
        print(f"! 提示：发现非评估标签（已忽略，不参与准确率计算）：{ignored_correct}")


def main() -> None:
    parser = argparse.ArgumentParser(description="清洗人工标注 CSV，校验字段并重命名为英文。")
    parser.add_argument(
        "--input",
        default="data/human_label_result/human_label_1128.csv",
        help="原始人工标注 CSV 路径（默认 data/human_label_result/human_label_1128.csv）",
    )
    parser.add_argument(
        "--output",
        default="data/human_label_result/human_label_1128_clean.csv",
        help="清洗后的输出路径（默认 data/human_label_result/human_label_1128_clean.csv）",
    )
    args = parser.parse_args()
    process(Path(args.input), Path(args.output))


if __name__ == "__main__":
    main()
