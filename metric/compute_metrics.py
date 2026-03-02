#!/usr/bin/env python3
"""基于合并后的数据集计算指标（正确性 + 乱答检测）。

输入示例：
    python3 metric/compute_metrics.py --merged runs/20251126-151208/merged_with_labels_1128.csv
输出示例：
    runs/20251126-151208/eval_result/metrics.json
    runs/20251126-151208/eval_result/metrics_summary.csv
    runs/20251126-151208/eval_result/confusion_matrix/overall_overall.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

import pandas as pd

CORRECT_LABELS_ORDER = ["正确", "部分正确", "错误"]
CORRECT_LABELS = set(CORRECT_LABELS_ORDER)
MACRO_MICRO_NOTE = "macro=按类别等权平均；micro=按全部样本汇总计算"


def _require_columns(df: pd.DataFrame, required: List[str]) -> None:
    """校验必需列，不存在即抛异常。"""
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"缺少必需列: {missing}")


def _strip_strings(df: pd.DataFrame) -> pd.DataFrame:
    """去掉字符串字段的首尾空白。"""
    return df.map(lambda x: x.strip() if isinstance(x, str) else x)


def _normalize_correct_label(series: pd.Series, source: str) -> pd.Series:
    """规范化正确性标签，若出现未知标签则抛异常。"""
    unknown = set(series.dropna().unique()) - CORRECT_LABELS - {""}
    if unknown:
        raise ValueError(f"{source} 中存在未知正确性标签: {sorted(unknown)}，请先规范后再运行。")
    return series.where(series.isin(CORRECT_LABELS), other="")


def _normalize_bool(series: pd.Series, name: str) -> pd.Series:
    """将字符串/布尔转换为布尔，若出现未知值则抛异常。"""
    mapping = {
        True: True,
        False: False,
        "True": True,
        "False": False,
        "true": True,
        "false": False,
    }
    unknown = set(series.dropna().unique()) - set(mapping.keys())
    if unknown:
        raise ValueError(f"{name} 存在无法识别的布尔值: {sorted(unknown)}")
    return series.map(mapping).astype("boolean")


def _load_merged(path: Path) -> pd.DataFrame:
    """读取合并后的 CSV 并做基础规范化。

    输入示例：含列 answer_record_id、question_id、subject、model_result_normalized、human_label_correct_normalized、model_is_nonsense、human_is_nonsense 等。
    输出示例：返回规范化后的 DataFrame，可直接用于计算指标。
    """
    df = pd.read_csv(path, encoding="utf-8")
    df = _strip_strings(df)
    # 兼容 data_process.step6_merge_and_validate 的列名
    if "model_result_normalized" not in df.columns and "model_result" in df.columns:
        df["model_result_normalized"] = df["model_result"]
    if "model_nonsense_result" not in df.columns and "nonsense_result" in df.columns:
        df["model_nonsense_result"] = df["nonsense_result"]
    required = [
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
    ]
    _require_columns(df, required)

    df["model_result_normalized"] = _normalize_correct_label(df["model_result_normalized"], "模型正确性")
    df["human_label_correct_normalized"] = _normalize_correct_label(df["human_label_correct_normalized"], "人工正确性")

    df["model_is_nonsense"] = _normalize_bool(df["model_is_nonsense"], "模型乱答布尔")
    df["human_is_nonsense"] = _normalize_bool(df["human_is_nonsense"], "人工乱答布尔")
    return df


def _compute_correctness(df: pd.DataFrame) -> Dict:
    """计算正确性指标。"""
    eval_df = df[df["human_label_correct_normalized"].isin(CORRECT_LABELS)].copy()
    support = len(eval_df)
    if support == 0:
        return {
            "support": 0,
            "accuracy": 0.0,
            "macro_precision": 0.0,
            "macro_recall": 0.0,
            "macro_f1": 0.0,
            "micro_precision": 0.0,
            "micro_recall": 0.0,
            "micro_f1": 0.0,
            "per_label": {},
            "confusion": {},
        }

    conf = pd.DataFrame(0, index=CORRECT_LABELS_ORDER, columns=CORRECT_LABELS_ORDER)
    crosstab = pd.crosstab(eval_df["human_label_correct_normalized"], eval_df["model_result_normalized"])
    conf.update(crosstab.reindex(index=CORRECT_LABELS_ORDER, columns=CORRECT_LABELS_ORDER, fill_value=0))

    correct_matches = (eval_df["human_label_correct_normalized"] == eval_df["model_result_normalized"]).sum()
    accuracy = correct_matches / support

    per_label = {}
    for lbl in CORRECT_LABELS_ORDER:
        tp = conf.at[lbl, lbl]
        fp = conf[lbl].sum() - tp
        fn = conf.loc[lbl].sum() - tp
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        per_label[lbl] = {"precision": precision, "recall": recall, "f1": f1, "support": int(tp + fn)}

    macro_precision = sum(v["precision"] for v in per_label.values()) / len(CORRECT_LABELS_ORDER)
    macro_recall = sum(v["recall"] for v in per_label.values()) / len(CORRECT_LABELS_ORDER)
    macro_f1 = sum(v["f1"] for v in per_label.values()) / len(CORRECT_LABELS_ORDER)

    # micro 采用整体 TP/FP/FN 汇总
    total_tp = sum(conf.at[lbl, lbl] for lbl in CORRECT_LABELS_ORDER)
    total_fp = conf.sum(axis=0).sum() - total_tp
    total_fn = conf.sum(axis=1).sum() - total_tp
    micro_precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 0.0
    micro_recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 0.0
    micro_f1 = 2 * micro_precision * micro_recall / (micro_precision + micro_recall) if (micro_precision + micro_recall) else 0.0

    return {
        "support": support,
        "accuracy": accuracy,
        "macro_precision": macro_precision,
        "macro_recall": macro_recall,
        "macro_f1": macro_f1,
        "micro_precision": micro_precision,
        "micro_recall": micro_recall,
        "micro_f1": micro_f1,
        "per_label": per_label,
        "confusion": conf.fillna(0).astype(int).to_dict(),
    }


def _build_metrics(df: pd.DataFrame) -> Dict:
    """汇总总体、排除乱答后的正确性，以及仅乱答样本的正确性。"""
    correctness = _compute_correctness(df)
    correctness_exclude_nonsense = _compute_correctness(df[df["human_is_nonsense"] == False])  # noqa: E712
    correctness_nonsense_only = _compute_correctness(df[df["human_is_nonsense"] == True])  # noqa: E712
    return {
        "samples_total": len(df),
        "samples_with_correct_label": correctness["support"],
        "samples_with_nonsense_label": int(df["human_is_nonsense"].notna().sum()),
        "correctness": correctness,
        "correctness_exclude_nonsense": correctness_exclude_nonsense,
        "correctness_nonsense_only": correctness_nonsense_only,
    }


def _write_json(path: Path, payload: Dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_summary_csv(path: Path, overall: Dict, by_subject: Dict[str, Dict]) -> None:
    """输出摘要 CSV，包含 subject + group 两列。"""
    fieldnames = [
        "subject",
        "group",
        "samples_with_correct_label",
        "accuracy",
        "macro_precision",
        "macro_recall",
        "macro_f1",
        "micro_precision",
        "micro_recall",
        "micro_f1",
        "note_macro_micro",
    ]

    def _row(subject: str | None, group: str, metrics: Dict) -> Dict:
        return {
            "subject": subject or "",
            "group": group,
            "samples_with_correct_label": metrics["support"],
            "accuracy": round(metrics["accuracy"], 4),
            "macro_precision": round(metrics["macro_precision"], 4),
            "macro_recall": round(metrics["macro_recall"], 4),
            "macro_f1": round(metrics["macro_f1"], 4),
            "micro_precision": round(metrics["micro_precision"], 4),
            "micro_recall": round(metrics["micro_recall"], 4),
            "micro_f1": round(metrics["micro_f1"], 4),
            "note_macro_micro": MACRO_MICRO_NOTE,
        }

    rows: List[Dict] = []

    def _append_group(subject: str | None, metrics: Dict):
        rows.append(_row(subject, "overall", metrics["correctness"]))
        rows.append(_row(subject, "exclude_nonsense", metrics["correctness_exclude_nonsense"]))
        rows.append(_row(subject, "nonsense", metrics["correctness_nonsense_only"]))

    _append_group(None, overall)
    for subject, metrics in sorted(by_subject.items()):
        _append_group(subject, metrics)

    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=fieldnames).to_csv(path, index=False, encoding="utf-8")


def _write_per_label_csv(path: Path, overall: Dict, by_subject: Dict[str, Dict]) -> None:
    """输出按类别的指标，便于查看每个标签的精确率/召回/F1/支持数。"""
    fieldnames = ["subject", "group", "label", "precision", "recall", "f1", "support"]

    def _rows_for_metrics(subject: str | None, group: str, metrics: Dict) -> List[Dict]:
        per_label = metrics.get("per_label", {})
        rows: List[Dict] = []
        # 汇总行：使用 micro 指标
        rows.append(
            {
                "subject": subject or "",
                "group": group,
                "label": "overall",
                "precision": round(metrics.get("micro_precision", 0.0), 4),
                "recall": round(metrics.get("micro_recall", 0.0), 4),
                "f1": round(metrics.get("micro_f1", 0.0), 4),
                "support": int(metrics.get("support", 0)),
            }
        )
        for lbl in CORRECT_LABELS_ORDER:
            m = per_label.get(lbl, {"precision": 0, "recall": 0, "f1": 0, "support": 0})
            rows.append(
                {
                    "subject": subject or "",
                    "group": group,
                    "label": lbl,
                    "precision": round(m.get("precision", 0.0), 4),
                    "recall": round(m.get("recall", 0.0), 4),
                    "f1": round(m.get("f1", 0.0), 4),
                    "support": int(m.get("support", 0)),
                }
            )
        return rows

    rows: List[Dict] = []

    def _append_groups(subject: str | None, metrics: Dict) -> None:
        rows.extend(_rows_for_metrics(subject, "overall", metrics["correctness"]))
        rows.extend(_rows_for_metrics(subject, "exclude_nonsense", metrics["correctness_exclude_nonsense"]))
        rows.extend(_rows_for_metrics(subject, "nonsense", metrics["correctness_nonsense_only"]))

    _append_groups("", overall)
    for subject, metrics in by_subject.items():
        _append_groups(subject, metrics)

    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=fieldnames).to_csv(path, index=False, encoding="utf-8")


def _write_confusions(confusion_dir: Path, overall: Dict, by_subject: Dict[str, Dict]) -> None:
    """将混淆矩阵按 subject + group 写入 JSON。"""
    confusion_dir.mkdir(parents=True, exist_ok=True)

    def _write_one(subject_label: str, group: str, metrics: Dict) -> None:
        path = confusion_dir / f"{subject_label}_{group}.json"
        payload = {
            "subject": subject_label if subject_label != "overall" else "",
            "group": group,
            "support": metrics["support"],
            "confusion": metrics["confusion"],
            "macro_precision": metrics["macro_precision"],
            "macro_recall": metrics["macro_recall"],
            "macro_f1": metrics["macro_f1"],
            "micro_precision": metrics["micro_precision"],
            "micro_recall": metrics["micro_recall"],
            "micro_f1": metrics["micro_f1"],
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _emit(subject_label: str, metrics: Dict) -> None:
        _write_one(subject_label, "overall", metrics["correctness"])
        _write_one(subject_label, "exclude_nonsense", metrics["correctness_exclude_nonsense"])
        _write_one(subject_label, "nonsense", metrics["correctness_nonsense_only"])

    _emit("overall", overall)
    for subject, metrics in by_subject.items():
        _emit(subject, metrics)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="基于合并后的数据集计算正确性与乱答检测指标。")
    parser.add_argument(
        "--merged",
        help="合并后的 CSV（例如 runs/20251126-151208/merged_with_labels_1128.csv）。若不提供则使用 --run-dir/merged_with_labels_1128.csv",
    )
    parser.add_argument(
        "--run-dir",
        default="runs/20251126-151208",
        help="当未显式提供 --merged 时，默认使用此目录下的 merged_with_labels_1128.csv",
    )
    parser.add_argument(
        "--output-json",
        help="指标 JSON 输出路径，默认写入 run_dir/eval_result/metrics.json",
    )
    parser.add_argument(
        "--output-csv",
        help="摘要 CSV 输出路径，默认写入 run_dir/eval_result/metrics_summary.csv",
    )
    parser.add_argument(
        "--confusion-dir",
        help="混淆矩阵输出目录，默认写入 run_dir/eval_result/confusion_matrix",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    merged_path = Path(args.merged) if args.merged else Path(args.run_dir) / "merged_with_labels_1128.csv"
    if not merged_path.exists():
        raise FileNotFoundError(f"未找到合并后的 CSV：{merged_path}")

    df = _load_merged(merged_path)

    overall_metrics = _build_metrics(df)
    by_subject_metrics = {subj: _build_metrics(sub_df) for subj, sub_df in df.groupby("subject")}

    payload = {"overall": overall_metrics, "by_subject": by_subject_metrics}

    eval_dir = Path(args.run_dir) / "eval_result"
    json_path = Path(args.output_json) if args.output_json else eval_dir / "metrics.json"
    csv_path = Path(args.output_csv) if args.output_csv else eval_dir / "metrics_summary.csv"
    confusion_dir = Path(args.confusion_dir) if args.confusion_dir else eval_dir / "confusion_matrix"
    per_label_path = eval_dir / "per_label_metrics.csv"

    _write_json(json_path, payload)
    _write_summary_csv(csv_path, overall_metrics, by_subject_metrics)
    _write_confusions(confusion_dir, overall_metrics, by_subject_metrics)
    _write_per_label_csv(per_label_path, overall_metrics, by_subject_metrics)

    print(f"✓ 已写出指标 JSON: {json_path}")
    print(f"✓ 已写出指标摘要 CSV: {csv_path}")
    print(f"✓ 已写出混淆矩阵目录: {confusion_dir}")
    print(f"✓ 已写出按标签指标: {per_label_path}")
    print(
        f"样本数: total={overall_metrics['samples_total']} | "
        f"有正确性标注={overall_metrics['samples_with_correct_label']} | "
        f"有乱答标注={overall_metrics['samples_with_nonsense_label']}"
    )


if __name__ == "__main__":
    main()
