#!/usr/bin/env python3
"""汇总多个实验的总体指标（基于 runs/<exp>/result/.latest）。"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

import pandas as pd


def _list_experiments(runs_root: Path) -> List[str]:
    """扫描 runs 根目录，返回可汇总的实验名列表。"""
    run_names: List[str] = []
    for child in sorted(runs_root.iterdir()):
        if not child.is_dir() or child.name.startswith(".") or child.name == "_common":
            continue
        if (child / "result" / ".latest").exists():
            run_names.append(child.name)
    return run_names


def _resolve_run_dir(runs_root: Path, exp_name: str, run_id: str | None) -> tuple[str, Path]:
    """解析实验目录对应的 run_id 与 run 目录。"""
    exp_root = runs_root / exp_name
    if not exp_root.exists():
        raise FileNotFoundError(f"实验目录不存在: {exp_root}")

    result_root = exp_root / "result"
    if not result_root.exists():
        raise FileNotFoundError(f"缺少 result 目录: {result_root}")

    if run_id:
        selected_id = run_id
    else:
        latest_file = result_root / ".latest"
        if not latest_file.exists():
            raise FileNotFoundError(f"缺少 .latest 文件: {latest_file}")
        selected_id = latest_file.read_text(encoding="utf-8").strip()
        if not selected_id:
            raise ValueError(f".latest 为空: {latest_file}")

    run_dir = result_root / selected_id
    if not run_dir.is_dir():
        raise FileNotFoundError(f"run 目录不存在: {run_dir}")

    print(f"[overall_report] 解析 run 目录: exp={exp_name}, run_id={selected_id}, run_dir={run_dir}")
    return selected_id, run_dir


def _load_overall_metrics(exp_name: str, run_id: str, run_dir: Path) -> pd.DataFrame:
    """读取 metrics_summary.csv 并仅保留 overall 行。"""
    metrics_path = run_dir / "eval_result" / "metrics_summary.csv"
    if not metrics_path.exists():
        raise FileNotFoundError(f"未找到指标文件: {metrics_path}")

    df = pd.read_csv(metrics_path, encoding="utf-8")
    if "subject" not in df.columns:
        raise ValueError(f"指标文件缺少 subject 列: {metrics_path}")

    df["subject"] = df["subject"].fillna("").astype(str)
    overall = df[(df["subject"].str.strip() == "") | (df["subject"].str.lower() == "overall")].copy()
    if overall.empty:
        raise ValueError(f"未找到 overall 行: {metrics_path}")

    overall.insert(0, "run_dir", run_dir.as_posix())
    overall.insert(0, "run_id", run_id)
    overall.insert(0, "run", exp_name)

    print(f"[overall_report] 读取成功: exp={exp_name}, rows={len(overall)}, file={metrics_path}")
    return overall


def build_overall_report(runs_root: Path, runs: List[str] | None, run_id: str | None) -> pd.DataFrame:
    """汇总多实验总体指标。"""
    run_names = runs or _list_experiments(runs_root)
    if not run_names:
        raise ValueError(
            f"未找到可汇总实验。请显式传 --runs，或确认 {runs_root} 下存在 runs/<exp>/result/.latest"
        )

    print(f"[overall_report] 开始汇总: runs_root={runs_root}, runs={run_names}, run_id={run_id or 'latest'}")
    frames: List[pd.DataFrame] = []
    for exp_name in run_names:
        selected_id, run_dir = _resolve_run_dir(runs_root, exp_name, run_id)
        frames.append(_load_overall_metrics(exp_name, selected_id, run_dir))

    report = pd.concat(frames, ignore_index=True)
    print(f"[overall_report] 汇总完成: total_rows={len(report)}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="汇总多个实验的总体指标（overall）到单个 CSV。")
    parser.add_argument(
        "--runs",
        action="append",
        help="实验目录名（相对 runs/），可重复提供；不提供时自动扫描有 result/.latest 的实验",
    )
    parser.add_argument(
        "--runs-root",
        default="runs",
        help="实验根目录，默认 runs",
    )
    parser.add_argument(
        "--run-id",
        help="可选，指定所有实验统一使用的 run_id；不传则按各实验 result/.latest",
    )
    parser.add_argument(
        "--output",
        default="runs/overall_report.csv",
        help="输出汇总 CSV 路径，默认 runs/overall_report.csv",
    )
    args = parser.parse_args()

    runs_root = Path(args.runs_root)
    if not runs_root.exists():
        raise FileNotFoundError(f"runs 根目录不存在: {runs_root}")

    report = build_overall_report(
        runs_root=runs_root,
        runs=args.runs,
        run_id=args.run_id,
    )
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(output_path, index=False, encoding="utf-8")
    print(f"[overall_report] 已写出: {output_path}")


if __name__ == "__main__":
    main()
