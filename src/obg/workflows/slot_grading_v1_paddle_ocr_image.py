"""slot_grading v1 变体：学生答案图片和 Paddle OCR 文本同时参与判分。"""

from __future__ import annotations

import asyncio
import time
from typing import Any, List

from src.obg.infra.ai_clients import doubao_think_extra_body, get_llm_client
from src.obg.infra.ai_clients import retry_with_validator
from src.obg.infra.image_parts import is_http_url, materialize_remote_image_parts
from src.obg.infra.paddle_ocr import ocr_image as paddle_ocr
from src.obg.workflows.slot_grading import BASE_PROMPT, _build_parts_for_scribble, _maybe_split, build_task_prompt


def _safe_paddle_ocr(ans_content: str, *, slot_index: int) -> str:
    try:
        return paddle_ocr(ans_content)
    except Exception as exc:  # noqa: BLE001
        print(f"[slot_grading_v1_paddle_ocr_image] OCR 失败: slot={slot_index}, error={type(exc).__name__}: {exc}")
        return ""


def _build_parts(
    question_text: str,
    analysis_text: str,
    std_answer: str,
    student_answer: dict,
    slot_index: int,
    *,
    as_image: set[str],
    student_placeholder: str | None = None,
    ocr_no_chinese: bool = True,
    enable_ocr: bool = False,
    ocr_min_length: int = 0,
) -> List[Any]:
    del ocr_no_chinese, enable_ocr, ocr_min_length
    parts: List[Any] = []
    parts.append(BASE_PROMPT)
    parts.extend(_maybe_split(f"【题目】: {question_text}", use_image="question" in as_image))
    if analysis_text:
        parts.extend(_maybe_split(f"【整体解析】: {analysis_text}", use_image="analysis" in as_image))
    parts.extend(_maybe_split(f"【作答区域{slot_index}】对应的【标准答案】: {std_answer}", use_image="answer" in as_image))

    ans_content = (student_answer or {}).get("content") or ""
    ans_type = (student_answer or {}).get("answer_type") or ""
    placeholder_hit = bool(student_placeholder) and ans_content.strip() == student_placeholder.strip()
    img_types = {"白板", "拍照", "板书", "图片"}
    if placeholder_hit:
        parts.append(f"【作答区域{slot_index}】对应的【学生作答】: ")
        parts.append(student_placeholder)
    elif ans_type in img_types and is_http_url(ans_content.strip()):
        parts.append(f"【作答区域{slot_index}】对应的【学生作答】:")
        parts.append(ans_content.strip())
        ocr_text = _safe_paddle_ocr(ans_content.strip(), slot_index=slot_index)
        if ocr_text:
            parts.append(f"【作答区域{slot_index}】对应的【学生作答(OCR)】: {ocr_text}")
    else:
        parts.extend(_maybe_split(f"【作答区域{slot_index}】对应的【学生作答】: {ans_content}", use_image=False))

    return materialize_remote_image_parts(parts, log_prefix="slot_grading_v1_paddle_ocr_image")


async def _grade_slot(
    client,
    question: dict,
    student_answer: dict,
    slot: dict,
    thinking: bool,
    as_image: set[str],
    *,
    enable_ocr: bool,
    ocr_no_chinese: bool,
    ocr_min_length: int,
) -> dict:
    if "global_index" not in slot:
        raise ValueError("slot 缺少 global_index，无法定位作答区域")
    slot_idx = slot.get("global_index")
    ans_text = str((student_answer or {}).get("content") or "").strip()
    if not ans_text:
        print(f"[slot_grading_v1_paddle_ocr_image] 空作答跳过判分: global_index={slot_idx}")
        return {
            "global_index": slot.get("global_index"),
            "sub_question_index": slot.get("sub_question_index"),
            "blank_index": slot.get("blank_index"),
            "result": "错误",
            "raw_response": "SKIPPED_EMPTY_ANSWER",
            "reasoning_content": None,
            "nonsense_result": "",
            "duration": 0.0,
            "gold_label": (student_answer or {}).get("label", ""),
        }

    parts = _build_parts(
        question.get("question_text", ""),
        question.get("analysis_text", ""),
        slot.get("answer", ""),
        student_answer or {"content": ""},
        slot_idx,
        as_image=as_image,
        enable_ocr=enable_ocr,
        ocr_no_chinese=ocr_no_chinese,
        ocr_min_length=ocr_min_length,
    )
    prompt = build_task_prompt(int(slot_idx))
    start = time.time()

    def _preprocessor(resp):
        if isinstance(resp, dict):
            return resp.get("content") or ""
        return resp or ""

    def _validator(text: str):
        enums = ("部分正确", "正确", "错误")
        matches = [lbl for lbl in enums if text.strip() == lbl]
        if len(matches) == 1:
            return True, ""
        if len(matches) == 0:
            return False, f"未找到合法标签，期望之一: {list(enums)}"
        return False, f"匹配到多个标签: {matches}"

    raw = await retry_with_validator(
        lambda: client.call_multi_image_model_async(parts=parts, prompt=prompt, extra_body=doubao_think_extra_body(thinking)),
        validator=_validator,
        preprocessor=_preprocessor,
        max_retries=2,
    )

    scribble_content = ""
    if is_http_url(ans_text):
        scribble_parts = _build_parts_for_scribble(
            question.get("question_text", ""),
            question.get("analysis_text", ""),
            slot.get("answer", ""),
            student_answer or {"content": ""},
            slot_idx,
            as_image=as_image,
        )
        scribble_prompt = '请判断学生作答是否为胡乱作答（乱涂乱画/无关内容）。严格只输出"正常"或"乱涂乱画"两个词之一，不要带句号、解释或其他任何内容。'

        def _pre_scribble(resp):
            if isinstance(resp, dict):
                return resp.get("content") or ""
            return resp or ""

        def _val_scribble(text: str):
            enums = ("正常", "乱涂乱画")
            matches = [lbl for lbl in enums if text.strip() == lbl]
            if len(matches) == 1:
                return True, ""
            if len(matches) == 0:
                return False, f"未找到合法标签，期望之一: {list(enums)}"
            return False, f"匹配到多个标签: {matches}"

        scribble_raw = await retry_with_validator(
            lambda: client.call_multi_image_model_async(parts=scribble_parts, prompt=scribble_prompt, extra_body=doubao_think_extra_body(thinking)),
            validator=_val_scribble,
            preprocessor=_pre_scribble,
            max_retries=3,
        )
        scribble_content = scribble_raw.get("content") if isinstance(scribble_raw, dict) else scribble_raw

    duration = round(time.time() - start, 3)
    content = raw.get("content") if isinstance(raw, dict) else raw
    reasoning = raw.get("reasoning_content") if isinstance(raw, dict) else None
    for candidate in ("部分正确", "正确", "错误"):
        if content.strip() == candidate:
            label = candidate
            break
    else:
        label = "错误"
    return {
        "global_index": slot.get("global_index"),
        "sub_question_index": slot.get("sub_question_index"),
        "blank_index": slot.get("blank_index"),
        "result": label,
        "raw_response": content,
        "reasoning_content": reasoning,
        "nonsense_result": scribble_content,
        "duration": duration,
        "gold_label": (student_answer or {}).get("label", ""),
    }


async def evaluate_record(
    *,
    model_config: dict,
    question: dict,
    student_answers: List[dict],
    subject_name: str = "",
    thinking: bool = False,
    as_image: set[str] | None = None,
    enable_ocr: bool = False,
    ocr_no_chinese: bool = True,
    ocr_min_length: int = 0,
) -> dict:
    client = get_llm_client(model_config.get("model"), "ark" if model_config.get("type") == "doubao" else model_config.get("vendor"))
    as_image = as_image or set()
    slots = question.get("slots") or []
    sem = asyncio.Semaphore(30)

    async def run_slot(slot, student):
        async with sem:
            return await _grade_slot(
                client,
                question,
                student,
                slot,
                thinking,
                as_image,
                enable_ocr=enable_ocr,
                ocr_no_chinese=ocr_no_chinese,
                ocr_min_length=ocr_min_length,
            )

    tasks = [run_slot(slot, student) for slot, student in zip(slots, student_answers)]
    start_all = time.time()
    results = await asyncio.gather(*tasks)
    total_duration = time.time() - start_all
    for res, sa in zip(results, student_answers):
        res["student_answer"] = sa.get("content", "")
        res["gold_label"] = sa.get("label", "")
        res["standard_answer"] = next((slot.get("answer") for slot in slots if slot.get("global_index") == res.get("global_index")), "")
    return {
        "question_id": question.get("question_id"),
        "subject_name": subject_name,
        "slots": results,
        "question_text": question.get("question_text", ""),
        "answer_text": question.get("answer_text", ""),
        "analysis_text": question.get("analysis_text", ""),
        "duration": total_duration,
    }
