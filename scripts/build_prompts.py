"""生成单题所有作答区域判分用的 prompt 列表。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from question_bank.repository import QuestionRepository
from workflows.slot_grading import _build_parts


PROMPT_TEMPLATE = """【任务】
判别【作答区域{slot_idx}】对应的【学生作答】是否正确/部分正确/错误，其中：
1. 正确：
    学生的作答结果与标准答案一致，多问时不缺项，过程没有明显错误，允许跳步
2. 部分正确：
    学生的作答与标准答案部分一致，但存在一定错误或漏掉小问
3. 错误：
    学生的作答与标准答案完全不一致

仅输出"正确"、"部分正确"、"错误"三选一。不要输出其他内容
"""

STUDENT_PLACEHOLDER = "【在此替换为学生作答, 如果是图，type为image_url或者 image，如果是text则是text】"


def build_prompt_list(
    question_id: str,
    *,
    storage_dir: Path,
    keep_raw_html: bool = False,
    as_image: set[str] | None = None,
) -> Dict[str, Any]:
    """拉取题目并为每个作答区域生成判分提示片段。"""

    repo = QuestionRepository(storage_dir, allow_remote=True)
    question = repo.fetch(question_id, keep_raw_html=keep_raw_html)
    as_image = as_image or set()

    prompts: List[Dict[str, Any]] = []
    # 用占位内容防止 parts 为空，调用方可替换成真实学生作答
    placeholder_student = {"content": STUDENT_PLACEHOLDER, "answer_type": ""}

    for slot in question.get("slots") or []:
        idx = slot.get("global_index")
        parts = _build_parts(
            question.get("question_text", ""),
            question.get("analysis_text", ""),
            slot.get("answer", ""),
            placeholder_student,
            idx,
            as_image=as_image,
            student_placeholder=STUDENT_PLACEHOLDER,
        )
        prompt_text = PROMPT_TEMPLATE.format(slot_idx=idx)
        messages = _wrap_as_message([*parts, prompt_text])
        prompts.append(
            {
                "slot_index": idx,
                "message": messages,
            }
        )

    return {
        "question_id": question_id,
        "question_text": question.get("question_text", ""),
        "analysis_text": question.get("analysis_text", ""),
        "prompts": prompts,
    }


def _wrap_as_message(parts: List[Any]) -> List[Dict[str, Any]]:
    """仿照 ai_clients，将文本/图片 URL 序列封装为 chat messages。"""

    content_parts: List[Dict[str, str]] = []
    for part in parts:
        raw = "" if part is None else str(part)
        if not raw.strip():
            continue
        text = raw
        if text.startswith("http://") or text.startswith("https://"):
            content_parts.append({"type": "image_url", "image_url": {"url": text}})
        else:
            content_parts.append({"type": "text", "text": text})
    return [{"role": "user", "content": content_parts}]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="从题目ID生成作答区域判分 prompt 列表")
    parser.add_argument("question_id", help="题目ID")
    parser.add_argument("--question-storage", default="data/json_data", help="题目 JSON 本地缓存目录")
    parser.add_argument("--keep-raw-html", action="store_true", help="题干/答案/解析保留原始 HTML")
    parser.add_argument(
        "--as-image",
        help="逗号分隔，支持 question,answer,analysis，指示哪些字段按图文拆分",
    )
    parser.add_argument("--pretty", action="store_true", help="美化输出 JSON")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    as_image = {p.strip() for p in (args.as_image or "").split(",") if p.strip()}

    payload = build_prompt_list(
        args.question_id,
        storage_dir=Path(args.question_storage),
        keep_raw_html=args.keep_raw_html,
        as_image=as_image,
    )
    indent = 2 if args.pretty else None
    print(json.dumps(payload, ensure_ascii=False, indent=indent))


if __name__ == "__main__":
    main()
