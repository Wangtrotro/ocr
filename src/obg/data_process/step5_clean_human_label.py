#!/usr/bin/env python3
"""清洗人工标注数据到统一结构。

说明:
1. 人工标注源文件格式经常变化，这个脚本只定义“目标结构和约束”。
2. 每次拿到新的标注文件，请优先修改 COLUMN_MAP / LABEL_MAP_* 常量。
3. 不做静默兼容，字段缺失或标签异常直接报错。

输入示例:
    --src data/human_label_data/science_data_0226/raw.csv
输出示例:
    --dst data/human_label_data/science_data_0226/clean.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

# 你每次接入新标注文件时，优先修改这里。
COLUMN_MAP = {
    "回答ID\nanswer_record_id": "answer_record_id",
    "题目ID": "question_id",
    "子题\nsub_question_index": "sub_question_index",
    "空\nspace_index": "space_index",
    "学科": "subject",
    "人工判答结果": "human_label_correct",
    "人工判断是否为乱答": "human_label_nonsense",
}

# 你每次接入新标注文件时，按实际值补充映射。
LABEL_MAP_CORRECT = {
    "对": "正确",
    "部分对": "部分正确",
    "错": "错误",
}

LABEL_MAP_NONSENSE = {
    "是": "是",
    "否": "否",
    "未判断": "否",
}

CORRECT_ALLOWED = {"正确", "部分正确", "错误", "未作答", "不确定-字迹不清"}
NONSENSE_ALLOWED = {"是", "否"}
KEY_COLUMNS = ["answer_record_id", "question_id", "sub_question_index", "space_index", "subject"]


def _require_columns(df: pd.DataFrame, required: list[str]) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"人工标注缺少必需列: {missing}")


def _strip_strings(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]):
            df[col] = df[col].astype(str).str.strip()
    return df


def _coerce_int(df: pd.DataFrame, cols: list[str]) -> None:
    for col in cols:
        df[col] = pd.to_numeric(df[col], errors="raise").astype(int)


def _normalize_by_map(series: pd.Series, mapping: dict[str, str]) -> pd.Series:
    mapped = series.map(lambda x: mapping.get(str(x).strip(), str(x).strip()))
    return mapped


def clean_human_label(src: Path, dst: Path) -> None:
    """清洗人工标注文件。

    输入示例:
        src=Path("data/human_label_data/science_data_0226/raw.csv")
    输出示例:
        dst=Path("data/human_label_data/science_data_0226/clean.csv")
    """
    print(f"[step5] 读取人工标注: {src}")
    raw_df = pd.read_csv(src, encoding="utf-8")
    _require_columns(raw_df, list(COLUMN_MAP.keys()))

    df = raw_df.rename(columns=COLUMN_MAP).copy()
    _require_columns(df, list(COLUMN_MAP.values()))
    df = df[list(COLUMN_MAP.values())]
    df = _strip_strings(df)
    unresolved_nonsense_count = int((df["human_label_nonsense"].astype(str).str.strip() == "未判断").sum())
    if unresolved_nonsense_count > 0:
        print(f"[step5] 发现 human_label_nonsense=未判断，共 {unresolved_nonsense_count} 条，按 '否' 处理")

    _coerce_int(df, ["sub_question_index", "space_index"])
    for col in ["answer_record_id", "question_id", "subject", "human_label_correct", "human_label_nonsense"]:
        if df[col].isna().any() or (df[col].astype(str).str.strip() == "").any():
            raise ValueError(f"[step5] 列 {col} 存在空值")

    df["human_label_correct"] = _normalize_by_map(df["human_label_correct"], LABEL_MAP_CORRECT)
    df["human_label_nonsense"] = _normalize_by_map(df["human_label_nonsense"], LABEL_MAP_NONSENSE)

    unknown_correct = sorted(set(df["human_label_correct"]) - CORRECT_ALLOWED)
    if unknown_correct:
        raise ValueError(f"[step5] 存在未知正确性标签: {unknown_correct}")
    unknown_nonsense = sorted(set(df["human_label_nonsense"]) - NONSENSE_ALLOWED)
    if unknown_nonsense:
        raise ValueError(f"[step5] 存在未知乱答标签: {unknown_nonsense}")

    dup_df = df[df.duplicated(subset=KEY_COLUMNS, keep=False)]
    if not dup_df.empty:
        raise ValueError(
            "[step5] 人工标注主键重复，请去重后再运行。示例: "
            f"{dup_df[KEY_COLUMNS].head(10).to_dict(orient='records')}"
        )

    df = df.sort_values(by=["subject", "question_id", "sub_question_index", "space_index"], kind="stable").reset_index(drop=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(dst, index=False, encoding="utf-8")
    print(f"[step5] 输出完成: {dst}")
    print(f"[step5] 输出行数: {len(df)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="step5: 清洗人工标注到统一结构")
    parser.add_argument("--src", required=True, help="人工标注 raw CSV")
    parser.add_argument("--dst", required=True, help="人工标注 clean CSV")
    args = parser.parse_args()
    clean_human_label(src=Path(args.src), dst=Path(args.dst))


if __name__ == "__main__":
    main()
