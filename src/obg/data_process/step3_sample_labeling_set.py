#!/usr/bin/env python3
"""step3: 从模型结果中抽样人工标注集（按乱答比例）。"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from pathlib import Path


def _classify_record(row: dict) -> str:
    slots = row.get("slots") or []
    if not slots:
        return "clean"
    total = len(slots)
    noisy = sum(1 for s in slots if (s.get("nonsense_result") or "") == "乱涂乱画")
    return "noisy" if total and noisy / total >= 0.5 else "clean"


def _apply_sampling(rows: list[dict], cap: int) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        subject = (row.get("subject_name") or "未知学科").strip() or "未知学科"
        grouped.setdefault(subject, []).append(row)

    sampled: list[dict] = []
    for subject, items in grouped.items():
        noisy = [r for r in items if _classify_record(r) == "noisy"]
        clean = [r for r in items if _classify_record(r) == "clean"]
        cap_total = min(cap, len(items))
        target_clean = min(len(clean), int(round(cap_total * 0.95)))
        target_noisy = min(len(noisy), cap_total - target_clean)
        remain = cap_total - target_clean - target_noisy
        if remain > 0:
            target_noisy = min(len(noisy), target_noisy + remain)
        keep = noisy[:target_noisy] + clean[:target_clean]
        sampled.extend(keep)
        print(
            f"[step3] 学科={subject}, noisy={len(noisy)}->取{target_noisy}, "
            f"clean={len(clean)}->取{target_clean}, 总计={len(keep)}"
        )
    return sampled


def _shuffle_rows(rows: list[dict], seed: int) -> list[dict]:
    out = list(rows)
    random.Random(seed).shuffle(out)
    return out


def _cap_by_space(rows: list[dict], space_num_cap: int | None) -> list[dict]:
    if not space_num_cap or space_num_cap <= 0:
        return rows
    kept: list[dict] = []
    slots_per_subject: dict[str, int] = {}
    for row in rows:
        subject = (row.get("subject_name") or "未知学科").strip() or "未知学科"
        count = len(row.get("slots") or [])
        current = slots_per_subject.get(subject, 0)
        if current + count > space_num_cap:
            continue
        slots_per_subject[subject] = current + count
        kept.append(row)
    print(f"[step3] 按学科 slot 上限裁剪: {slots_per_subject}")
    return kept


def sample_labeling_set(
    run_dir: Path,
    output_run_dir: Path,
    sample_nonsense_cap: int,
    shuffle_answer_records: bool,
    shuffle_seed: int,
    space_num_cap: int | None,
) -> None:
    """对 run 结果抽样并输出新的 run 目录。

    输入示例:
        run_dir=Path("runs/exp_science_data_0226_v1")
    输出示例:
        output_run_dir=Path("runs/exp_science_data_0226_v1_sample_for_labeling")
    """
    results_dir = run_dir / "results"
    if not results_dir.exists():
        raise FileNotFoundError(f"未找到 results 目录: {results_dir}")

    rows: list[dict] = []
    path_map: dict[str, Path] = {}
    for path in sorted(results_dir.glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        arid = str(row.get("answer_record_id") or "")
        if not arid:
            raise ValueError(f"结果文件缺少 answer_record_id: {path}")
        rows.append(row)
        path_map[arid] = path
    if not rows:
        raise ValueError("run 目录下没有可抽样的 results/*.json")

    sampled = _apply_sampling(rows, sample_nonsense_cap)
    if shuffle_answer_records:
        sampled = _shuffle_rows(sampled, shuffle_seed)
    sampled = _cap_by_space(sampled, space_num_cap)
    if not sampled:
        raise ValueError("抽样后无数据，请调整 sample_nonsense_cap 或 space_num_cap")

    out_results = output_run_dir / "results"
    out_results.mkdir(parents=True, exist_ok=True)
    for row in sampled:
        arid = str(row["answer_record_id"])
        shutil.copy2(path_map[arid], out_results / f"{arid}.json")

    config_src = run_dir / "config.json"
    if config_src.exists():
        shutil.copy2(config_src, output_run_dir / "config.json")

    print(f"[step3] 抽样完成: {output_run_dir}")
    print(f"[step3] 保留 answer_record_id 数量: {len(sampled)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="step3: 从模型结果中抽样标注集")
    parser.add_argument("--run-dir", required=True, help="实验目录，需包含 results/*.json")
    parser.add_argument("--output-run-dir", help="抽样结果输出 run 目录，默认 runs/<name>_sample_for_labeling")
    parser.add_argument("--sample-nonsense-cap", type=int, default=40, help="每学科抽样记录上限")
    parser.add_argument("--shuffle-answer-records", action="store_true", help="按 answer_record_id 打乱顺序")
    parser.add_argument("--shuffle-seed", type=int, default=42, help="打乱随机种子")
    parser.add_argument("--space-num-cap", type=int, help="每学科 slot 数上限")
    args = parser.parse_args()

    run_dir = Path(args.run_dir)
    output_run_dir = (
        Path(args.output_run_dir)
        if args.output_run_dir
        else run_dir.parent / f"{run_dir.name}_sample_for_labeling"
    )
    sample_labeling_set(
        run_dir=run_dir,
        output_run_dir=output_run_dir,
        sample_nonsense_cap=args.sample_nonsense_cap,
        shuffle_answer_records=args.shuffle_answer_records,
        shuffle_seed=args.shuffle_seed,
        space_num_cap=args.space_num_cap,
    )


if __name__ == "__main__":
    main()
