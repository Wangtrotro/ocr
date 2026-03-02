#!/usr/bin/env python3
"""汇总 run 输出与人工标注，生成对齐数据集。

输入示例：
    --run-dir runs/20251126-151208
    --human-label data/human_label_result/human_label_1128_clean.csv
输出示例：
    runs/20251126-151208/merged_with_labels_1128.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from src.obg.infra.log import get_logger

logger = get_logger(__name__)

CORRECT_LABELS = {"正确", "错误", "部分正确"}
NON_EVAL_CORRECT_LABELS = {"未作答", "不确定-字迹不清"}
MODEL_NONSENSE_MAP: Dict[str, bool] = {"乱涂乱画": True, "正常": False}
HUMAN_NONSENSE_MAP: Dict[str, bool] = {"是": True, "否": False}

MERGED_COLUMNS = [
    "answer_record_id",
    "question_id",
    "subject",
    "sub_question_index",
    "space_index",
    "model_result",
    "model_result_normalized",
    "model_nonsense_result",
    "model_is_nonsense",
    "human_label_correct",
    "human_label_correct_normalized",
    "human_label_nonsense",
    "human_is_nonsense",
    "has_human_label",
    "join_key",
    "duration",
    "global_index",
    "gold_label",
]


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


def _normalize_correct_label(series: pd.Series, source: str) -> Tuple[pd.Series, List[str]]:
    """规范化正确性标签，返回规范化列及被忽略的标签列表。"""
    unknown = set(series) - CORRECT_LABELS - NON_EVAL_CORRECT_LABELS - {None, float("nan"), ""}
    if unknown:
        raise ValueError(f"{source} 中存在未知正确性标签: {sorted(unknown)}，请先规范后再运行。")

    ignored = sorted(set(series) & NON_EVAL_CORRECT_LABELS, key=lambda x: x)
    normalized = series.where(series.isin(CORRECT_LABELS), other="")
    return normalized, ignored


def _normalize_model_nonsense(series: pd.Series) -> Tuple[pd.Series, int]:
    """规范化模型乱答结果，返回布尔列及缺失数量。
    
    对于不符合枚举值的内容，警告后退回"正常"（False）。
    """
    values = set(series.dropna().unique())
    allowed = set(MODEL_NONSENSE_MAP.keys()) | {""}
    unknown = values - allowed
    
    # 如果存在不规范的值，警告并进行模糊匹配
    if unknown:
        logger.warning(f"模型乱答字段存在未知值: {sorted(unknown)}，将尝试模糊匹配后退回'正常'")
        
        # 对不规范的值进行容错处理
        def _fuzzy_map(val):
            if pd.isna(val) or val == "":
                return None  # 保持为 NaN，后续会被 map 处理
            if val in MODEL_NONSENSE_MAP:
                return MODEL_NONSENSE_MAP[val]
            # 模糊匹配：如果包含"乱涂乱画"则判为 True
            if "乱涂乱画" in str(val):
                logger.warning(f"模糊匹配: '{val}' -> 乱涂乱画(True)")
                return True
            # 其他情况退回"正常"
            logger.warning(f"无法匹配: '{val}' -> 正常(False)")
            return False
        
        normalized = series.map(_fuzzy_map).astype("boolean")
        missing_count = int(series.isna().sum() | (series == "").sum())
    else:
        # 标准流程
        missing_count = int((series == "").sum())
        normalized = series.map(MODEL_NONSENSE_MAP)
    
    return normalized, missing_count


def _normalize_human_nonsense(series: pd.Series) -> pd.Series:
    values = set(series.dropna().unique())
    unknown = values - set(HUMAN_NONSENSE_MAP.keys())
    if unknown:
        raise ValueError(f"人工乱答字段存在未知值: {sorted(unknown)}，请先规范后再运行。")
    return series.map(HUMAN_NONSENSE_MAP).astype("boolean")


def load_run(summary_path: Path) -> Tuple[pd.DataFrame, int]:
    """读取 run 汇总并规范化模型字段。

    输入示例：summary.csv 中包含列 answer_record_id、question_id、subject_name、sub_question_index、blank_index、result、nonsense_result。
    输出示例：DataFrame 至少含 join_key、model_result_normalized、model_is_nonsense 等字段。
    """
    df = pd.read_csv(summary_path, encoding="utf-8")
    df = df.rename(columns={"subject_name": "subject", "blank_index": "space_index"})

    required = [
        "answer_record_id",
        "question_id",
        "subject",
        "sub_question_index",
        "space_index",
        "result",
        "nonsense_result",
    ]
    _require_columns(df, required)
    df = _strip_strings(df)
    _require_not_empty(df, ["answer_record_id", "question_id", "subject", "result"])
    _require_not_empty(df, ["sub_question_index", "space_index"])
    _coerce_int(df, ["sub_question_index", "space_index"])

    # 规范化正确性标签
    model_unknown = set(df["result"]) - CORRECT_LABELS
    if model_unknown:
        raise ValueError(f"模型 result 存在未知值: {sorted(model_unknown)}，请先规范后再运行。")
    df["model_result"] = df["result"]
    df["model_result_normalized"] = df["model_result"]

    # 规范化乱答标签
    df["model_nonsense_result"] = df["nonsense_result"]
    df["model_is_nonsense"], missing_nonsense = _normalize_model_nonsense(df["model_nonsense_result"])

    df = _build_join_key(df)
    return df, missing_nonsense


def load_human(human_path: Path) -> Tuple[pd.DataFrame, List[str]]:
    """读取清洗后的人工标注并规范化字段。

    输入示例：清洗文件包含 answer_record_id、question_id、sub_question_index、space_index、subject、human_label_correct、human_label_nonsense。
    输出示例：DataFrame 至少含 join_key、human_label_correct_normalized、human_is_nonsense 等字段。
    """
    df = pd.read_csv(human_path, encoding="utf-8")
    required = [
        "answer_record_id",
        "question_id",
        "sub_question_index",
        "space_index",
        "subject",
        "human_label_correct",
        "human_label_nonsense",
    ]
    _require_columns(df, required)
    df = _strip_strings(df)
    _require_not_empty(df, ["answer_record_id", "question_id", "subject", "human_label_correct", "human_label_nonsense"])
    _require_not_empty(df, ["sub_question_index", "space_index"])
    _coerce_int(df, ["sub_question_index", "space_index"])

    df["human_label_correct_normalized"], ignored_correct = _normalize_correct_label(
        df["human_label_correct"], source="人工判答结果"
    )
    df["human_is_nonsense"] = _normalize_human_nonsense(df["human_label_nonsense"])

    df = _build_join_key(df)
    return df, ignored_correct


def load_dataset(dataset_path: Path) -> pd.DataFrame:
    """读取原始评测数据集，保留全部列以便下次复用。

    只校验定位必要的键列，其他列原样保留。
    """

    df = pd.read_csv(dataset_path, encoding="utf-8")
    if "subject" not in df.columns and "subject_name" in df.columns:
        df = df.rename(columns={"subject_name": "subject"})
    required = ["answer_record_id", "question_id", "subject", "sub_question_index", "space_index"]
    _require_columns(df, required)
    df = _strip_strings(df)
    _require_not_empty(df, required)
    _coerce_int(df, ["sub_question_index", "space_index"])
    df = _build_join_key(df)
    return df


def merge_and_save(run_df: pd.DataFrame, human_df: pd.DataFrame, output_path: Path, dataset_df: pd.DataFrame | None = None) -> Tuple[int, int]:
    """左连接 run 与标注，写出合并数据。

    输入示例：run_df 与 human_df 都包含 join_key。
    输出示例：写出 CSV，列见 MERGED_COLUMNS，返回 (matched, unmatched)。
    """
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

    # 仅保留有人类标注且正确性标注非空的行
    cond = merged["has_human_label"] & merged["human_label_correct_normalized"].notna() & (
        merged["human_label_correct_normalized"].astype(str).str.strip() != ""
    )
    filtered = merged[cond].copy()

    merged = merged.sort_values(
        by=["subject", "question_id", "sub_question_index", "space_index"],
        kind="stable",
    ).reset_index(drop=True)
    filtered = filtered.sort_values(
        by=["subject", "question_id", "sub_question_index", "space_index"],
        kind="stable",
    ).reset_index(drop=True)

    # 补充 subject_name，便于后续 runner 直接复用 merged 作为输入
    merged["subject_name"] = merged["subject"]
    filtered["subject_name"] = filtered["subject"]

    # 需要将原始数据集的列一并带上，方便下次直接复用 merged 作为 dataset
    if dataset_df is not None:
        dataset_subset = dataset_df.drop(columns=["join_key"], errors="ignore")
        merged = merged.merge(dataset_subset, on=["answer_record_id", "question_id", "sub_question_index", "space_index", "subject"], how="left")
        filtered = filtered.merge(dataset_subset, on=["answer_record_id", "question_id", "sub_question_index", "space_index", "subject"], how="left")

    # 只保留对齐后的核心列，避免冗余；但允许附加 dataset 列
    for col in MERGED_COLUMNS:
        if col not in merged.columns:
            merged[col] = pd.NA
    core = merged[MERGED_COLUMNS]
    extra_cols = [c for c in merged.columns if c not in MERGED_COLUMNS]
    merged = pd.concat([core, merged[extra_cols]], axis=1) if extra_cols else core

    for col in MERGED_COLUMNS:
        if col not in filtered.columns:
            filtered[col] = pd.NA
    core_f = filtered[MERGED_COLUMNS]
    extra_cols_f = [c for c in filtered.columns if c not in MERGED_COLUMNS]
    filtered = pd.concat([core_f, filtered[extra_cols_f]], axis=1) if extra_cols_f else core_f

    output_path.parent.mkdir(parents=True, exist_ok=True)
    filtered.to_csv(output_path, index=False, encoding="utf-8")

    matched = len(filtered)
    unmatched = len(run_df) - matched
    return matched, unmatched


def main() -> None:
    parser = argparse.ArgumentParser(description="汇总 run 输出并关联人工标注。")
    parser.add_argument(
        "--run-dir",
        default="runs/20251126-151208",
        help="run 目录，需包含 summary.csv（默认 runs/20251126-151208）",
    )
    parser.add_argument(
        "--human-label",
        default="data/human_label_result/human_label_1128_clean.csv",
        help="清洗后的人工标注 CSV 路径（默认 data/human_label_result/human_label_1128_clean.csv）",
    )
    parser.add_argument(
        "--output",
        default="runs/20251126-151208/merged_with_labels_1128.csv",
        help="输出合并后的 CSV（默认 runs/20251126-151208/merged_with_labels_1128.csv）",
    )
    parser.add_argument(
        "--dataset",
        help="可选，原始评测数据集 CSV。若提供，将把数据集的全部字段拼入合并结果，便于下次直接作为 dataset 使用。",
    )
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    summary_path = run_dir / "summary.csv"
    human_path = Path(args.human_label)
    output_path = Path(args.output)
    dataset_path = Path(args.dataset) if args.dataset else None

    if not summary_path.exists():
        raise FileNotFoundError(f"未找到 run 汇总文件: {summary_path}")
    if not human_path.exists():
        raise FileNotFoundError(f"未找到清洗后的人工标注: {human_path}")
    if dataset_path and not dataset_path.exists():
        raise FileNotFoundError(f"未找到原始评测数据集: {dataset_path}")

    run_df, missing_nonsense = load_run(summary_path)
    human_df, ignored_correct = load_human(human_path)
    dataset_df = load_dataset(dataset_path) if dataset_path else None
    matched, unmatched = merge_and_save(run_df, human_df, output_path, dataset_df=dataset_df)

    print(f"✓ run 数据行数: {len(run_df)}")
    print(f"✓ 成功匹配且保留: {matched} 行，未匹配或被过滤: {unmatched} 行")
    if ignored_correct:
        print(f"! 提示：人工判答结果中有非评估标签（已忽略）：{ignored_correct}")
    if missing_nonsense:
        print(f"! 提示：模型乱答字段缺失 {missing_nonsense} 行（值为空字符串），这些行在乱答指标中会被过滤。")
    print(f"✓ 输出: {output_path}")


if __name__ == "__main__":
    main()
