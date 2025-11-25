#!/usr/bin/env python3
"""读取 run 结果与标注，计算基础指标。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

LABELS = ["正确", "错误", "部分正确"]


def _normalize(label: str) -> str:
    label = (label or "").strip()
    if label in LABELS:
        return label
    return ""


def _load_results(run_dir: Path) -> List[Dict]:
    results_dir = run_dir / "results"
    rows: List[Dict] = []
    for path in sorted(results_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for slot in data.get("slots", []):
            rows.append(
                {
                    "pred": _normalize(slot.get("result", "")),
                    "gold": _normalize(slot.get("gold_label", "")),
                    "question_id": data.get("question_id"),
                    "answer_record_id": data.get("answer_record_id"),
                    "global_index": slot.get("global_index"),
                }
            )
    return rows


def _compute(rows: List[Dict]) -> Dict:
    # 过滤有标注的
    labeled = [r for r in rows if r["gold"]]
    total = len(labeled)
    if total == 0:
        return {"total_labeled": 0, "note": "no labeled samples"}

    # 混淆矩阵
    conf = {g: {p: 0 for p in LABELS} for g in LABELS}
    correct = 0
    for r in labeled:
        g, p = r["gold"], r["pred"]
        if p in LABELS:
            conf[g][p] += 1
        if g == p:
            correct += 1

    accuracy = correct / total if total else 0

    def prf(label: str):
        tp = conf[label][label]
        fp = sum(conf[g][label] for g in LABELS if g != label)
        fn = sum(conf[label][p] for p in LABELS if p != label)
        precision = tp / (tp + fp) if (tp + fp) else 0
        recall = tp / (tp + fn) if (tp + fn) else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0
        return precision, recall, f1

    per_class = {lbl: prf(lbl) for lbl in LABELS}
    macro_f1 = sum(f for _, _, f in per_class.values()) / len(LABELS)

    return {
        "total_labeled": total,
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "per_class": {
            lbl: {"precision": per_class[lbl][0], "recall": per_class[lbl][1], "f1": per_class[lbl][2]}
            for lbl in LABELS
        },
        "confusion": conf,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="计算评测指标")
    parser.add_argument("run_dir", help="包含 results/*.json 的目录")
    parser.add_argument("--output", help="输出路径，默认写 run_dir/metrics.json")
    args = parser.parse_args()
    run_dir = Path(args.run_dir)
    rows = _load_results(run_dir)
    metrics = _compute(rows)
    out_path = Path(args.output) if args.output else (run_dir / "metrics.json")
    out_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✓ 已写出指标: {out_path}")


if __name__ == "__main__":
    main()
