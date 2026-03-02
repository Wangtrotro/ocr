#!/usr/bin/env python3
"""step4: 渲染人工标注 HTML（仅渲染，不含抽样）。"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.obg.reporting.labeling_review_html_renderer import render_run


def main() -> None:
    parser = argparse.ArgumentParser(description="step4: 渲染人工标注 HTML")
    parser.add_argument("--run-dir", required=True, help="实验目录，需包含 results/*.json")
    parser.add_argument("--output", help="输出 HTML 路径，默认写入 run_dir 下")
    args = parser.parse_args()

    out = render_run(
        run_dir=Path(args.run_dir),
        output_path=Path(args.output) if args.output else None,
        sample_cap=None,
        disable_nonsense_control=True,
        disable_sample=True,
        shuffle_answer_records=False,
        shuffle_seed=42,
        space_num_cap=None,
    )
    print(f"[step4] 渲染完成: {out}")


if __name__ == "__main__":
    main()
