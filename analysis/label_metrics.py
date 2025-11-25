"""Compare model predictions against human labels and report metrics."""

from __future__ import annotations

import json
import argparse
from pathlib import Path
from typing import Iterable, List, Sequence

import pandas as pd


def analyze_human_labels(
    run_dir: Path,
    labels_csv: Path,
    *,
    join_keys: Sequence[str] | None = None,
    label_field: str = "human_label",
    output_csv: Path | None = None,
    metrics_path: Path | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Merge run summary with human labels and compute accuracy statistics."""

    run_dir = run_dir.resolve()
    summary_path = run_dir / "summary.csv"
    if not summary_path.exists():
        raise FileNotFoundError(f"summary.csv not found under {run_dir}")
    if not labels_csv.exists():
        raise FileNotFoundError(f"labels file not found: {labels_csv}")

    join_keys = list(join_keys or ["record_key"])
    model_df = pd.read_csv(summary_path)
    label_df = pd.read_csv(labels_csv)

    for key in join_keys:
        if key not in model_df.columns:
            raise KeyError(f"join key '{key}' missing from summary.csv")
        if key not in label_df.columns:
            raise KeyError(f"join key '{key}' missing from labels CSV")

    merged = model_df.merge(label_df, on=list(join_keys), how="inner", suffixes=("", "_human"))
    if label_field not in merged.columns:
        raise KeyError(f"label field '{label_field}' not found after merge")
    merged["human_label"] = merged[label_field].astype(str)
    merged["model_label"] = merged["result"].astype(str)
    merged["match"] = merged["human_label"] == merged["model_label"]

    metrics = _compute_metrics(merged)

    output_csv = output_csv or (run_dir / "summary_with_human_labels.csv")
    merged.to_csv(output_csv, index=False)

    metrics_path = metrics_path or (run_dir / "human_label_metrics.json")
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    return merged, metrics


def _compute_metrics(df: pd.DataFrame) -> dict:
    total = int(len(df))
    correct = int(df["match"].sum())
    accuracy = correct / total if total else 0.0
    by_label = (
        df.groupby(["human_label", "model_label"]).size().reset_index(name="count").to_dict(orient="records")
        if total
        else []
    )
    per_human = (
        df.groupby("human_label")["match"].mean().reset_index().rename(columns={"match": "accuracy"}).to_dict(orient="records")
        if total
        else []
    )
    return {
        "total": total,
        "correct": correct,
        "accuracy": accuracy,
        "confusion": by_label,
        "per_human_accuracy": per_human,
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="对比模型结果与人工标签")
    parser.add_argument("run_dir", help="包含 summary.csv 的 run 目录")
    parser.add_argument("labels", help="含人工标签的 CSV 文件")
    parser.add_argument("--join-keys", default="record_key", help="以逗号分隔的 join key，默认 record_key")
    parser.add_argument("--label-field", default="human_label", help="人工标签列名，默认 human_label")
    parser.add_argument("--output-csv", help="合并后的输出 CSV 路径，默认写 run_dir/summary_with_human_labels.csv")
    parser.add_argument("--metrics-output", help="指标输出 JSON 路径，默认写 run_dir/human_label_metrics.json")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    join_keys = [k.strip() for k in args.join_keys.split(",") if k.strip()]
    output_csv = Path(args.output_csv) if args.output_csv else None
    metrics_output = Path(args.metrics_output) if args.metrics_output else None
    _, metrics = analyze_human_labels(
        Path(args.run_dir),
        Path(args.labels),
        join_keys=join_keys,
        label_field=args.label_field,
        output_csv=output_csv,
        metrics_path=metrics_output,
    )
    print(f"✓ 已生成指标 accuracy={metrics.get('accuracy', 0):.2%}")


if __name__ == "__main__":
    main()
