#!/usr/bin/env python3
"""将 eval_result 指标渲染为 Markdown 报告。

输入示例：
    run_dir = runs/20251126-151208
    eval_result/metrics_summary.csv
    eval_result/confusion_matrix/*.json
输出示例：
    eval_result/report.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

import pandas as pd

LABEL_ORDER = ["正确", "部分正确", "错误"]
GROUP_ORDER = ["overall", "exclude_nonsense", "nonsense"]
NOTE_MACRO_MICRO = "macro=按类别等权平均；micro=按全部样本汇总计算"


def _require_file(path: Path, desc: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"未找到{desc}: {path}")


def load_metrics_summary(path: Path) -> pd.DataFrame:
    """读取指标摘要表并按 subject/group 排序。"""
    df = pd.read_csv(path, encoding="utf-8")
    df["subject"] = df["subject"].fillna("")
    required = [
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
    ]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"指标摘要缺少列: {missing}")
    df["subject_display"] = df["subject"].replace("", "overall")
    df["group"] = pd.Categorical(df["group"], categories=GROUP_ORDER, ordered=True)
    subject_list = sorted(set(df["subject_display"]) - {"overall"})
    subject_order = ["overall"] + subject_list
    df["subject_display"] = pd.Categorical(df["subject_display"], categories=subject_order, ordered=True)
    df = df.sort_values(by=["subject_display", "group"], kind="stable").reset_index(drop=True)
    return df


def load_confusions(confusion_dir: Path) -> List[Dict]:
    """读取混淆矩阵 JSON 列表。"""
    if not confusion_dir.exists():
        return []
    items: List[Dict] = []
    for path in sorted(confusion_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        items.append(data)
    return items


def _format_float(val) -> str:
    try:
        return f"{float(val):.4f}"
    except Exception:  # noqa: BLE001
        return str(val)


def metrics_table_markdown(df: pd.DataFrame) -> str:
    display_cols = [
        ("subject_display", "subject"),
        ("group", "group"),
        ("samples_with_correct_label", "samples"),
        ("accuracy", "accuracy"),
        ("macro_precision", "macro_precision"),
        ("macro_recall", "macro_recall"),
        ("macro_f1", "macro_f1"),
        ("micro_precision", "micro_precision"),
        ("micro_recall", "micro_recall"),
        ("micro_f1", "micro_f1"),
    ]
    df_fmt = df.copy()
    for col in ["accuracy", "macro_precision", "macro_recall", "macro_f1", "micro_precision", "micro_recall", "micro_f1"]:
        df_fmt[col] = df_fmt[col].map(_format_float)
    df_fmt = df_fmt[[c for c, _ in display_cols]]
    df_fmt.columns = [label for _, label in display_cols]
    return df_fmt.to_markdown(index=False, tablefmt="github")


def confusion_markdown(item: Dict) -> str:
    """将单个混淆矩阵渲染为 Markdown 表格字符串。"""
    subject = item.get("subject") or "overall"
    group = item.get("group", "")
    conf = item.get("confusion", {})
    # 构造表格
    header = ["实际 \\ 预测"] + [f"预测:{lbl}" for lbl in LABEL_ORDER]
    lines = []
    for gold in LABEL_ORDER:
        row = [f"实际:{gold}"]
        for pred in LABEL_ORDER:
            row.append(str(conf.get(gold, {}).get(pred, 0)))
        lines.append(row)
    table_df = pd.DataFrame(lines, columns=header)
    table_md = table_df.to_markdown(index=False, tablefmt="github")
    support = item.get("support", 0)
    return f"#### {subject} - {group}\n\n支持样本: {support}\n\n{table_md}\n"


def build_markdown(run_dir: Path, summary_df: pd.DataFrame, confusions: List[Dict], title: str) -> str:
    parts: List[str] = []
    parts.append(f"# {title}")
    parts.append(f"- run_dir: {run_dir}")
    parts.append(f"- 指标说明: {NOTE_MACRO_MICRO}")
    parts.append("\n## 指标总览\n")
    parts.append(metrics_table_markdown(summary_df))
    if confusions:
        parts.append("\n## 混淆矩阵\n")
        # 排序：overall 先，然后按 subject/group
        def sort_key(item: Dict):
            subj = item.get("subject") or "overall"
            grp = item.get("group", "")
            return (subj, GROUP_ORDER.index(grp) if grp in GROUP_ORDER else len(GROUP_ORDER))

        for item in sorted(confusions, key=sort_key):
            parts.append(confusion_markdown(item))
    return "\n".join(parts).strip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="渲染 eval_result 为 Markdown。")
    parser.add_argument(
        "--run-dir",
        default="runs/20251126-151208",
        help="run 目录，默认 runs/20251126-151208",
    )
    parser.add_argument(
        "--output",
        help="输出 Markdown 路径，默认写入 run_dir/eval_result/report.md",
    )
    parser.add_argument(
        "--title",
        default="评估结果",
        help="报告标题，可选，默认 评估结果",
    )
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    eval_dir = run_dir / "eval_result"
    metrics_path = eval_dir / "metrics_summary.csv"
    confusion_dir = eval_dir / "confusion_matrix"
    output_path = Path(args.output) if args.output else (eval_dir / "report.md")

    _require_file(metrics_path, "指标摘要 metrics_summary.csv")
    summary_df = load_metrics_summary(metrics_path)
    confusions = load_confusions(confusion_dir)

    content = build_markdown(run_dir, summary_df, confusions, args.title)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    print(f"✓ 已写出 Markdown 报告: {output_path}")


if __name__ == "__main__":
    main()
