#!/usr/bin/env python3
"""step2: 运行模型推理（封装 experiments.runner）。"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.obg.experiments.runner import run_experiment


def main() -> None:
    parser = argparse.ArgumentParser(description="step2: 运行模型推理")
    parser.add_argument("--dataset", required=True, help="step1 输出 eval_sample.csv 路径")
    parser.add_argument("--question-storage", default="data/json_data", help="题目 JSON 存储路径")
    parser.add_argument("--output-dir", default="runs", help="实验输出根目录")
    parser.add_argument("--limit", type=int, help="仅处理前 N 个 answer_record_id")
    parser.add_argument("--concurrency", type=int, default=10, help="并发数")
    parser.add_argument("--name", required=True, help="实验名称")
    parser.add_argument("--model-name", required=True, help="模型名")
    parser.add_argument("--enable-doubao-thinking", action="store_true", help="是否启用 thinking")
    parser.add_argument("--keep-raw-html", action="store_true", help="是否保留题干/解析原始 HTML")
    parser.add_argument(
        "--workflow-version",
        default="v1",
        choices=["v1", "v1_paddle_ocr_text", "v1_paddle_ocr_image", "v2", "v3", "download_and_convert"],
        help="workflow 版本",
    )
    parser.add_argument("--as-image", help="逗号分隔: question,answer,analysis")
    parser.add_argument("--enable-ocr", action="store_true", help="是否开启 OCR")
    parser.add_argument("--ocr-no-chinese", type=int, default=1, help="缺少中文是否触发 OCR 提示, 1/0")
    parser.add_argument("--ocr-min-length", type=int, default=0, help="OCR 最小长度阈值")
    args = parser.parse_args()

    config = {
        "dataset": args.dataset,
        "question_storage": args.question_storage,
        "output_dir": args.output_dir,
        "limit": args.limit,
        "concurrency": args.concurrency,
        "name": args.name,
        "model": {"model": args.model_name},
        "thinking": args.enable_doubao_thinking,
        "keep_raw_html": args.keep_raw_html,
        "workflow_version": args.workflow_version,
        "as_image": [x.strip() for x in (args.as_image.split(",") if args.as_image else []) if x.strip()],
        "enable_ocr": args.enable_ocr,
        "ocr_no_chinese": bool(args.ocr_no_chinese),
        "ocr_min_length": args.ocr_min_length,
    }
    run_dir = run_experiment(config, base_dir=Path.cwd())
    print(f"[step2] 推理完成: {run_dir}")


if __name__ == "__main__":
    main()
