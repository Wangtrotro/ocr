#!/usr/bin/env python3
"""汇总多个实验的总体指标为一份 CSV。

默认扫描 runs 目录下的实验列表，读取 eval_result/metrics_summary.csv，
仅保留 subject == "" 或 "overall" 的行，输出到 scripts/eval_result/overall_report.csv。

用法示例：
    uv run python -m scripts.eval_result.overall_report \
      --runs exp_keephtml_asimg_answer \
      --runs exp_keephtml_plain \
      --runs exp_clean_asimg_answer_analysis \
      --runs exp_clean_asimg_answer \
      --runs exp_clean_plain \
      --runs exp_keephtml_asimg_answer_analysis \
      --runs exp_keephtml_asimg_answer_analysis_OcrNoCn_OcrMin100 \
      --runs exp_keephtml_asimg_answer_analysis_OcrAllowCn_OcrMin100 \
      --runs exp_keephtml_asimg_answer_analysis_OcrNoCn_OcrMin5 \
      --runs exp_keephtml_asimg_answer_analysis_ImageShotV1 \
      --runs exp_keephtml_asimg_answer_analysis_doubao_1_6_think \
      --runs exp_keephtml_asimg_answer_analysis_doubao_1_8_think \
      --runs exp_keephtml_asimg_answer_analysis_doubao_1_6 \
      --runs exp_keephtml_asimg_answer_analysis_doubao_1_8 \
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

import pandas as pd

DEFAULT_RUNS = [
    "exp_keephtml_asimg_answer",
    "exp_keephtml_plain",
    "exp_clean_asimg_answer_analysis",
    "exp_clean_asimg_answer",
    "exp_clean_plain",
    "exp_keephtml_asimg_answer_analysis",
    "exp_keephtml_asimg_answer_analysis_OcrNoCn_OcrMin100",
    "exp_keephtml_asimg_answer_analysis_OcrAllowCn_OcrMin100",
    "exp_keephtml_asimg_answer_analysis_OcrNoCn_OcrMin5",
    "exp_keephtml_asimg_answer_analysis_ImageShotV1",
    "exp_keephtml_asimg_answer_analysis_doubao_1_6",
    "exp_keephtml_asimg_answer_analysis_doubao_1_8",
    "exp_keephtml_asimg_answer_analysis_doubao_1_6_think",
    "exp_keephtml_asimg_answer_analysis_doubao_1_8_think",
]


def load_metrics(run_dir: Path) -> pd.DataFrame:
    metrics_path = run_dir / "eval_result" / "metrics_summary.csv"
    if not metrics_path.exists():
        raise FileNotFoundError(f"未找到指标文件: {metrics_path}")
    df = pd.read_csv(metrics_path, encoding="utf-8")
    df["subject"] = df["subject"].fillna("")
    # 仅保留总体行（subject 为空或 overall）
    df_overall = df[(df["subject"] == "") | (df["subject"].str.lower() == "overall")].copy()
    df_overall.insert(0, "run", run_dir.name)
    return df_overall


def main() -> None:
    parser = argparse.ArgumentParser(description="汇总多个实验的总体指标为 CSV。")
    parser.add_argument(
        "--runs",
        action="append",
        help="实验目录名（相对 runs/），可重复提供，未指定时使用内置默认列表",
    )
    parser.add_argument(
        "--runs-root",
        default="runs",
        help="实验所在根目录，默认 runs",
    )
    parser.add_argument(
        "--output",
        default="scripts/eval_result/overall_report.csv",
        help="输出汇总 CSV 路径，默认 scripts/eval_result/overall_report.csv",
    )
    args = parser.parse_args()

    runs_root = Path(args.runs_root)
    run_names: List[str] = args.runs or DEFAULT_RUNS

    frames: List[pd.DataFrame] = []
    for name in run_names:
        run_dir = runs_root / name
        frames.append(load_metrics(run_dir))

    report = pd.concat(frames, ignore_index=True)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(output_path, index=False, encoding="utf-8")
    print(f"✓ 已写出汇总: {output_path}，共 {len(report)} 行")


if __name__ == "__main__":
    main()
