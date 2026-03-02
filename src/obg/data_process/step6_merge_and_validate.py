#!/usr/bin/env python3
"""合并模型结果与人工标注，并对输出做最终校验。

输入示例:
    --run-dir runs/exp_science_0226_v1
    --human-label data/human_label_data/science_data_0226/clean.csv
    --dataset data/merged_data/science_data_0226/eval_sample.csv
输出示例:
    --output data/merged_data/science_data_0226/merged_with_labels.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

CORRECT_LABELS = {"正确", "部分正确", "错误"}
NON_EVAL_CORRECT_LABELS = {"未作答", "不确定-字迹不清"}
NONSENSE_MODEL_ALLOWED = {"正常", "乱涂乱画", ""}
NONSENSE_HUMAN_ALLOWED = {"是", "否"}
KEY_COLUMNS = ["answer_record_id", "question_id", "sub_question_index", "space_index", "subject"]


def _require_columns(df: pd.DataFrame, required: list[str], tag: str) -> None:
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"[{tag}] 缺少必需列: {missing}")


def _strip_strings(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]):
            df[col] = df[col].astype(str).str.strip()
    return df


def _coerce_int(df: pd.DataFrame, cols: list[str], tag: str) -> None:
    for col in cols:
        try:
            df[col] = pd.to_numeric(df[col], errors="raise").astype(int)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"[{tag}] 列 {col} 无法转为整数") from exc


def _check_not_empty(df: pd.DataFrame, cols: list[str], tag: str) -> None:
    for col in cols:
        if df[col].isna().any() or (df[col].astype(str).str.strip() == "").any():
            raise ValueError(f"[{tag}] 列 {col} 存在空值")


def _build_join_key(df: pd.DataFrame, tag: str) -> pd.DataFrame:
    df = df.copy()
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
    dup = df[df["join_key"].duplicated(keep=False)]
    if not dup.empty:
        raise ValueError(f"[{tag}] join_key 重复，示例: {dup['join_key'].head(10).tolist()}")
    return df


def _load_run_summary(summary_path: Path) -> pd.DataFrame:
    print(f"[step6] 读取模型输出: {summary_path}")
    df = pd.read_csv(summary_path, encoding="utf-8")
    df = df.rename(columns={"subject_name": "subject", "blank_index": "space_index", "result": "model_result"})
    _require_columns(
        df,
        ["answer_record_id", "question_id", "subject", "sub_question_index", "space_index", "model_result", "nonsense_result"],
        "run",
    )
    df = _strip_strings(df)
    df["model_result"] = df["model_result"].fillna("").astype(str).str.strip()
    df["nonsense_result"] = df["nonsense_result"].fillna("").astype(str).str.strip()
    _check_not_empty(df, ["answer_record_id", "question_id", "subject", "model_result"], "run")
    _coerce_int(df, ["sub_question_index", "space_index"], "run")

    unknown_result = sorted(set(df["model_result"]) - CORRECT_LABELS)
    if unknown_result:
        raise ValueError(f"[run] model_result 存在未知标签: {unknown_result}")
    unknown_nonsense = sorted(set(df["nonsense_result"]) - NONSENSE_MODEL_ALLOWED)
    if unknown_nonsense:
        raise ValueError(f"[run] nonsense_result 存在未知标签: {unknown_nonsense}")

    df["model_is_nonsense"] = df["nonsense_result"].map({"乱涂乱画": True, "正常": False, "": pd.NA})
    df = _build_join_key(df, "run")
    return df


def _load_human_label(human_path: Path) -> pd.DataFrame:
    print(f"[step6] 读取人工标注: {human_path}")
    df = pd.read_csv(human_path, encoding="utf-8")
    _require_columns(
        df,
        ["answer_record_id", "question_id", "subject", "sub_question_index", "space_index", "human_label_correct", "human_label_nonsense"],
        "human",
    )
    df = _strip_strings(df)
    _check_not_empty(df, ["answer_record_id", "question_id", "subject", "human_label_correct", "human_label_nonsense"], "human")
    _coerce_int(df, ["sub_question_index", "space_index"], "human")

    unknown_correct = sorted(set(df["human_label_correct"]) - CORRECT_LABELS - NON_EVAL_CORRECT_LABELS)
    if unknown_correct:
        raise ValueError(f"[human] human_label_correct 存在未知标签: {unknown_correct}")
    unknown_nonsense = sorted(set(df["human_label_nonsense"]) - NONSENSE_HUMAN_ALLOWED)
    if unknown_nonsense:
        raise ValueError(f"[human] human_label_nonsense 存在未知标签: {unknown_nonsense}")

    df["human_label_correct_normalized"] = df["human_label_correct"].where(df["human_label_correct"].isin(CORRECT_LABELS), "")
    df["human_is_nonsense"] = df["human_label_nonsense"].map({"是": True, "否": False})
    df = _build_join_key(df, "human")
    return df


def _load_dataset(dataset_path: Path) -> pd.DataFrame:
    print(f"[step6] 读取评测数据集: {dataset_path}")
    df = pd.read_csv(dataset_path, encoding="utf-8")
    if "subject" not in df.columns and "subject_name" in df.columns:
        df = df.rename(columns={"subject_name": "subject"})
    _require_columns(df, KEY_COLUMNS, "dataset")
    if "white_board_content" not in df.columns:
        print("[step6] dataset 缺少 white_board_content，自动补空列")
        df["white_board_content"] = ""
    df = _strip_strings(df)
    _check_not_empty(df, KEY_COLUMNS, "dataset")
    _coerce_int(df, ["sub_question_index", "space_index"], "dataset")
    df = _build_join_key(df, "dataset")
    return df


def merge_and_validate(run_df: pd.DataFrame, human_df: pd.DataFrame, dataset_df: pd.DataFrame, output: Path) -> None:
    """执行合并并校验结果。

    输入示例:
        run_df: 来自 runs/<exp>/summary.csv
        human_df: 来自 step5 clean.csv
        dataset_df: 来自 step1 eval_sample.csv
    输出示例:
        output: data/merged_data/science_data_0226/merged_with_labels.csv
    """
    print("[step6] 开始合并 run + human")
    human_subset = human_df[
        [
            "join_key",
            "human_label_correct",
            "human_label_correct_normalized",
            "human_label_nonsense",
            "human_is_nonsense",
        ]
    ]
    merged = run_df.merge(human_subset, on="join_key", how="left")
    merged["has_human_label"] = merged["human_label_correct"].notna()

    merged = merged[merged["has_human_label"]].copy()
    merged = merged[merged["human_label_correct_normalized"].astype(str).str.strip() != ""].copy()
    if merged.empty:
        raise ValueError("[step6] 合并后无可评估样本（没有匹配到有效人工标注）")

    dataset_subset = dataset_df.drop(columns=["join_key"])
    merged = merged.merge(dataset_subset, on=KEY_COLUMNS, how="left")

    merged = merged.sort_values(by=["subject", "question_id", "sub_question_index", "space_index"], kind="stable").reset_index(drop=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(output, index=False, encoding="utf-8")

    unique_records = merged["answer_record_id"].astype(str).nunique()
    print(f"[step6] 输出完成: {output}")
    print(f"[step6] 输出行数: {len(merged)}")
    print(f"[step6] 输出记录数: {unique_records}")


def main() -> None:
    parser = argparse.ArgumentParser(description="step6: 合并模型结果与人工标注，并做最终校验")
    parser.add_argument("--run-dir", required=True, help="实验目录，需包含 summary.csv")
    parser.add_argument("--human-label", required=True, help="step5 输出的 clean.csv")
    parser.add_argument("--dataset", required=True, help="step1 输出的 eval_sample.csv")
    parser.add_argument("--output", required=True, help="合并输出 merged_with_labels.csv")
    args = parser.parse_args()

    summary_path = Path(args.run_dir) / "summary.csv"
    if not summary_path.exists():
        raise FileNotFoundError(f"未找到 summary.csv: {summary_path}")

    run_df = _load_run_summary(summary_path)
    human_df = _load_human_label(Path(args.human_label))
    dataset_df = _load_dataset(Path(args.dataset))
    merge_and_validate(run_df, human_df, dataset_df, Path(args.output))


if __name__ == "__main__":
    main()
