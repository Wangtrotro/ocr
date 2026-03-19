"""运行预设实验，支持步骤化日志与并发评测。"""

from __future__ import annotations

import json
import argparse
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any, Dict
import csv

from src.obg.question_bank.repository import QuestionRepository
from src.obg.workflows.slot_grading import evaluate_record as evaluate_record_v1
from src.obg.workflows.slot_grading_v1_paddle_ocr_image import evaluate_record as evaluate_record_v1_paddle_ocr_image
from src.obg.workflows.slot_grading_v1_paddle_ocr_text import evaluate_record as evaluate_record_v1_paddle_ocr_text
from src.obg.workflows.slot_grading_v2 import evaluate_record as evaluate_record_v2
from src.obg.workflows.slot_grading_v3 import evaluate_record as evaluate_record_v3
from src.obg.workflows.slot_grading_download_and_convert import evaluate_record as evaluate_record_download_and_convert

BASE_DIR = Path.cwd()
EVALUATOR_BY_WORKFLOW = {
    "v1": evaluate_record_v1,
    "v1_paddle_ocr_text": evaluate_record_v1_paddle_ocr_text,
    "v1_paddle_ocr_image": evaluate_record_v1_paddle_ocr_image,
    "v2": evaluate_record_v2,
    "v3": evaluate_record_v3,
    "download_and_convert": evaluate_record_download_and_convert,
}


def _resolve_evaluator(workflow_version: str):
    evaluator = EVALUATOR_BY_WORKFLOW.get(workflow_version)
    if evaluator is None:
        raise ValueError(f"不支持的 workflow_version: {workflow_version}")
    return evaluator

def run_experiment(config: Dict[str, Any], *, base_dir: Path | None = None) -> Path:
    """运行实验核心逻辑（按预设实验名称生成的配置）。

    参数:
        config: 配置字典，需包含 dataset、workflow、model 等字段。
        base_dir: 基准目录，默认当前工作目录。

    返回:
        Path: 运行结果保存的目录。
    """

    # [step1] 解析配置与初始化资源
    print("# [step1] 解析配置与初始化资源")
    base_dir = base_dir or Path.cwd()
    dataset_path = _resolve_path(config["dataset"], base_dir)
    question_storage = _resolve_path(config.get("question_storage", "data/json_data"), base_dir)
    output_root = _resolve_path(config.get("output_dir", "runs"), base_dir)
    repo = QuestionRepository(question_storage, allow_remote=True)
    model_cfg = config["model"]
    thinking = config.get("thinking", False)

    run_id = config.get("name") or datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = output_root / run_id
    results_dir = run_dir / "results"
    summary_path = run_dir / "summary.csv"
    metrics_path = run_dir / "metrics.json"
    run_dir.mkdir(parents=True, exist_ok=True)

    limit = config.get("limit")
    requested_concurrency = int(config.get("concurrency") or 4)
    if requested_concurrency <= 0:
        raise ValueError(f"concurrency 必须大于 0，当前值: {requested_concurrency}")
    print(f"  - answer_record 并发数: {requested_concurrency}")
    failure_retries_cfg = config.get("failure_retries")
    failure_retries = 1 if failure_retries_cfg is None else int(failure_retries_cfg)
    if failure_retries < 0:
        raise ValueError(f"failure_retries 不能小于 0，当前值: {failure_retries}")
    print(f"  - 单条失败自动重试次数: {failure_retries}")

    # [step2] 加载CSV记录并按 answer_record_id 聚合
    print("# [step2] 加载数据记录")
    cases = list(_load_cases(dataset_path, limit=limit))
    print(f"  - 需要处理 {len(cases)} 个 answer_record_id")
    if not cases:
        print("⚠️ 没有可处理的记录，流程结束。")
        return run_dir

    # [step3] 执行评测（每个 answer_record_id 异步并行内部 slot）
    print("# [step3] 执行评测")
    summary_rows: list[dict[str, Any]] = []
    metrics = {"total": len(cases), "processed": 0, "errors": 0}

    async def process_all() -> None:
        async_tasks = []

        def log_mapping_error(case: dict, exc: Exception, question: dict) -> None:
            print(f"✗ {case['answer_record_id']} 映射作答失败: {exc}")
            print(f"  question_id: {case['question_id']}")
            print(f"  slots: {json.dumps(question.get('slots', []), ensure_ascii=False)}")
            print(f"  question_text: {question.get('question_text', '')[:500]}")
            print(f"  answer_text: {question.get('answer_text', '')[:500]}")
            row_brief = [
                {
                    "sub_question_index": r.get("sub_question_index"),
                    "space_index": r.get("space_index"),
                    "space_content": r.get("space_content"),
                }
                for r in case["rows"]
            ]
            print(f"  rows: {json.dumps(row_brief, ensure_ascii=False)}")

        sem = asyncio.Semaphore(requested_concurrency)

        for case in cases:
            try:
                question = repo.fetch(case["question_id"], keep_raw_html=config.get("keep_raw_html", False))
                student_answers = _map_student_answers(question, case["rows"])
            except Exception as exc:
                log_mapping_error(case, exc, locals().get("question") or {})
                metrics["errors"] += 1
                continue

            async def run_case(case=case, question=question, student_answers=student_answers):
                async with sem:
                    # 关键调试信息：打印 slot 键与行键
                    slot_keys = [(int(s.get("sub_question_index") or 0), int(s.get("blank_index") or 0)) for s in (question.get("slots") or [])]
                    row_keys = [(int(r.get("sub_question_index") or 0), int(r.get("space_index") or 0)) for r in case["rows"]]
                    print(f"-> {case['answer_record_id']} qid={case['question_id']} slot_keys={slot_keys} row_keys={row_keys}")
                    wf = str(config.get("workflow_version") or "v1")
                    evaluator = _resolve_evaluator(wf)
                    total_attempts = failure_retries + 1
                    for attempt in range(1, total_attempts + 1):
                        try:
                            result = await evaluator(
                                model_config=config["model"],
                                question=question,
                                student_answers=student_answers,
                                subject_name=case.get("subject_name", ""),
                                thinking=thinking,
                                as_image=set(config.get("as_image") or []),
                                enable_ocr=config.get("enable_ocr", False),
                                ocr_no_chinese=config.get("ocr_no_chinese", True),
                                ocr_min_length=config.get("ocr_min_length", 0),
                            )
                            result["answer_record_id"] = case["answer_record_id"]
                            _save_result(result, results_dir)
                            _append_summary(summary_rows, result)
                            metrics["processed"] += 1
                            if attempt == 1:
                                print(f"✓ {case['answer_record_id']} -> ok")
                            else:
                                print(f"✓ {case['answer_record_id']} -> ok (retry={attempt - 1})")
                            break
                        except Exception as exc_inner:  # noqa: BLE001
                            if attempt < total_attempts:
                                print(
                                    f"! {case['answer_record_id']} 第{attempt}次执行失败: {type(exc_inner).__name__}: {exc_inner}，准备重试"
                                )
                                await asyncio.sleep(min(2 * attempt, 5))
                                continue
                            metrics["errors"] += 1
                            print(f"✗ {case['answer_record_id']} 执行失败(已重试{failure_retries}次): {exc_inner}")

            async_tasks.append(run_case())

        await asyncio.gather(*async_tasks)

    asyncio.run(process_all())

    # [step4] 保存汇总结果
    print("# [step4] 保存汇总结果")
    if summary_rows:
        _write_csv(summary_path, summary_rows)
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "config.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Run saved to {run_dir}")
    return run_dir


def _resolve_path(value: str, base_dir: Path) -> Path:
    """解析相对路径。

    参数:
        value: 路径字符串，可以是相对或绝对路径。
        base_dir: 基准目录。
    返回:
        Path: 解析后的绝对路径。

    输入示例: value="data/sample.csv"
    输出示例: Path("/abs/path/data/sample.csv")
    """

    path = Path(value)
    if not path.is_absolute():
        path = base_dir / path
    return path

def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """写出 CSV 文件。

    参数:
        path: 目标路径。
        rows: 需要写入的行数据列表。

    输入示例:
        rows = [{"question_id": "q1", "result": "正确"}]
    输出示例:
        生成包含该行内容的 CSV 文件。
    """

    import csv

    if not rows:
        return
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _save_result(result: dict, output_dir: Path) -> None:
    """将单个 answer_record_id 的结果写为 JSON。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    file_path = output_dir / f"{result.get('answer_record_id', 'unknown')}.json"
    file_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def _append_summary(summary_rows: list[dict[str, Any]], result: dict) -> None:
    """将 slot 结果展开为扁平行用于 summary.csv。"""
    for slot in result.get("slots", []):
                row = {
                    "answer_record_id": result.get("answer_record_id"),
                    "question_id": result.get("question_id"),
                    "subject_name": result.get("subject_name"),
                    "global_index": slot.get("global_index"),
                    "sub_question_index": slot.get("sub_question_index"),
                    "blank_index": slot.get("blank_index"),
                    "result": slot.get("result"),
                    "duration": slot.get("duration"),
                    "gold_label": slot.get("gold_label"),
                    "nonsense_result": slot.get("nonsense_result"),
                }
                summary_rows.append(row)


def _load_cases(csv_path: Path, limit: int | None = None):
    """从 CSV 按 answer_record_id 聚合。

    返回结构:
        {
          "answer_record_id": str,
          "question_id": str,
          "subject_name": str,
          "rows": [csv 行字典...]
        }
    """

    buckets: dict[str, dict[str, Any]] = {}
    target_ids: set[str] | None = None

    if limit:
        # 先遍历一遍收集前 limit 个 answer_record_id
        target_ids = set()
        with csv_path.open("r", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                arid = (row.get("answer_record_id") or "").strip()
                qid = (row.get("question_id") or "").strip()
                if not arid or not qid:
                    continue
                target_ids.add(arid)
                if len(target_ids) >= limit:
                    break
        if not target_ids:
            return []

    # 再遍历一遍收集目标 ID 的全部行
    with csv_path.open("r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            arid = (row.get("answer_record_id") or "").strip()
            qid = (row.get("question_id") or "").strip()
            if not arid or not qid:
                continue
            if target_ids and arid not in target_ids:
                continue
            bucket = buckets.setdefault(
                arid,
                {"answer_record_id": arid, "question_id": qid, "subject_name": (row.get("subject_name") or "").strip(), "rows": []},
            )
            bucket["rows"].append(row)
    return buckets.values()


def _map_student_answers(question: dict, rows: list[dict]) -> list[dict]:
    """将 CSV 行映射到按 slots 顺序的作答列表，附带作答类型。"""

    slots = question.get("slots") or []
    if not slots:
        raise ValueError("题目 slots 为空，无法映射作答")
    slot_map: dict[tuple[int, int], int] = {}
    for idx, slot in enumerate(slots):
        key = (int(slot.get("sub_question_index") or 0), int(slot.get("blank_index") or 0))
        slot_map[key] = idx

    answers = [{"content": "", "answer_type": "", "label": ""} for _ in slots]
    for row in rows:
        try:
            sub_idx = int(row.get("sub_question_index") or 0)
            space_idx = int(row.get("space_index") or 0)
        except ValueError as exc:
            raise ValueError(f"无效的 sub_question_index/space_index: {row}") from exc
        key = (sub_idx, space_idx)  # 统一从 0 开始
        if key not in slot_map:
            raise KeyError(f"未找到匹配 slot: {key}")
        answers[slot_map[key]] = {
            "content": (row.get("space_content") or ""),
            "answer_type": (row.get("space_answer_type") or "").strip(),
            "white_board_content": (row.get("white_board_content") or "").strip(),
            "label": (row.get("space_label") or "").strip(),
        }
    return answers


def _parse_args() -> argparse.Namespace:
    """解析命令行参数。"""

    parser = argparse.ArgumentParser(description="运行评测（全部参数通过命令行提供）")
    parser.add_argument("--dataset", required=True, help="数据集 CSV 路径")
    parser.add_argument("--question-storage", default="data/json_data", help="题目 JSON 存储路径")
    parser.add_argument("--output-dir", default="runs", help="输出根目录")
    parser.add_argument("--limit", type=int, help="仅处理前 N 条记录")
    parser.add_argument("--concurrency", type=int, default=4, help="并发线程数")
    parser.add_argument("--failure-retries", type=int, default=1, help="单条 answer_record 失败后自动重试次数（默认 1）")
    parser.add_argument("--name", help="运行名称，默认使用时间戳")
    parser.add_argument("--model-name", default="doubao-seed-1-6-251015", help="模型名称，含 doubao 则自动用 ark，否则 openrouter")
    parser.add_argument("--enable-doubao-thinking", action="store_true", help="豆包模型是否开启 thinking（仅 doubao 有效）")
    parser.add_argument("--keep-raw-html", action="store_true", help="题干/答案/解析保留原始 HTML")
    parser.add_argument(
        "--workflow-version",
        default="v1",
        choices=["v1", "v1_paddle_ocr_text", "v1_paddle_ocr_image", "v2", "v3", "download_and_convert"],
        help="workflow 版本：v1=默认流程；v1_paddle_ocr_text=学生答案走 Paddle OCR 文本；v1_paddle_ocr_image=学生答案图片+Paddle OCR 文本；v2=增加“欺骗作答判错”；v3=白板轨迹重建；download_and_convert=兼容旧配置的同类流程（默认 v1）",
    )
    parser.add_argument(
        "--as-image",
        help="逗号分隔，支持 question,answer,analysis，指示哪些字段按图文混排拆分",
    )
    parser.add_argument("--ocr-no-chinese", type=int, default=1, help="缺少中文时是否触发 OCR 文本提示，1 开启 0 关闭")
    parser.add_argument("--enable-ocr", action="store_true", help="是否启用 OCR 识别（默认关闭）")
    parser.add_argument("--ocr-min-length", type=int, default=0, help="OCR 结果最小长度，小于该值且无中文时追加 OCR 提示")
    return parser.parse_args()


def main() -> None:
    """主入口：通过命令行参数运行。"""

    args = _parse_args()
    config = {
        "dataset": args.dataset,
        "question_storage": args.question_storage,
        "output_dir": args.output_dir,
        "limit": args.limit,
        "concurrency": args.concurrency,
        "failure_retries": args.failure_retries,
        "name": args.name,
        "model": {
            "model": args.model_name,
        },
        "thinking": args.enable_doubao_thinking,
        "keep_raw_html": args.keep_raw_html,
        "workflow_version": args.workflow_version,
        "as_image": [x.strip() for x in (args.as_image.split(",") if args.as_image else []) if x.strip()],
        "enable_ocr": args.enable_ocr,
        "ocr_no_chinese": bool(args.ocr_no_chinese),
        "ocr_min_length": args.ocr_min_length,
    }
    run_experiment(config, base_dir=BASE_DIR)


if __name__ == "__main__":
    main()
