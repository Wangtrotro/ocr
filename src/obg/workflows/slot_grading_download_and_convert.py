"""按作答区域并发判分的 workflow：下载 URL 图片并转白底 RGB 后再传模型。"""

from __future__ import annotations

import asyncio
import re
import time
from io import BytesIO
from typing import Any, List

import requests
from PIL import Image as PILImage

from src.obg.infra.ai_clients import doubao_think_extra_body, get_llm_client
from src.obg.infra.ai_clients import retry_with_validator
from src.obg.infra.huanyuan_ocr import ocr

IMG_RE = re.compile(r'<img[^>]*src="([^"]+)"[^>]*>', flags=re.IGNORECASE)
IMG_URL_CACHE: dict[str, PILImage.Image] = {}

BASE_PROMPT = "\n".join(
    [
        "请作为一名中学主观题批改老师，依据题目信息与学生的图片作答判断其正确性。",
        "",
        "注意事项：",
        "1. 场景是日常作业，作答过程允许有一定跳过，主要检查结果和关键步骤的正确性",
        "2. 数理化运算公式中如果学生答案和标准答案公式等价，也判断为正确",
        "3. 填空题答案中的'/'往往代表多个答案，只需满足一个即可",
    ]
)


def build_task_prompt(slot_idx: int) -> str:
    """构建判分任务提示词。

    输入示例: slot_idx=1
    输出示例: '【任务】\\n判别【作答区域1】...'
    """
    return "\n".join(
        [
            "【任务】",
            f"判别【作答区域{slot_idx}】对应的【学生作答】是否正确/部分正确/错误，其中：",
            "1. 正确：",
            "    学生的作答结果与标准答案一致，多问时不缺项，过程没有明显错误，允许跳步",
            "2. 部分正确：",
            "    学生的作答与标准答案部分一致，但存在一定错误或漏掉小问",
            "3. 错误：",
            "    学生的作答与标准答案完全不一致",
            "",
            '仅输出"正确"、"部分正确"、"错误"三选一。不要输出其他内容',
        ]
    )


def has_chinese(text):
    pattern = re.compile(r"[\u4e00-\u9fff]+")
    return pattern.search(text) is not None


def _is_http_url(text: str) -> bool:
    return text.strip().startswith(("http://", "https://"))


def _download_image_as_rgb(url: str) -> PILImage.Image:
    """下载图片并统一成白底 RGB。

    输入示例: url='https://xx/preview.webp'
    输出示例: PIL.Image(mode='RGB')
    """
    cached = IMG_URL_CACHE.get(url)
    if cached is not None:
        return cached.copy()

    print(f"[slot_grading_download_and_convert] 下载图片并转码: {url}")
    resp = requests.get(url, timeout=20)
    resp.raise_for_status()
    with PILImage.open(BytesIO(resp.content)) as img:
        rgba = img.convert("RGBA")
        white_bg = PILImage.new("RGB", rgba.size, "white")
        white_bg.paste(rgba, mask=rgba.split()[-1])
        out = white_bg.copy()
    IMG_URL_CACHE[url] = out
    return out.copy()


def _materialize_image_parts(parts: List[Any]) -> List[Any]:
    """将 parts 中的 URL 图片替换成 RGB PIL 图像（用于 base64 传输）。

    输入示例: ['文字', 'https://xx/a.webp']
    输出示例: ['文字', <PIL.Image.Image ...>]
    """
    materialized: List[Any] = []
    for part in parts:
        if isinstance(part, str) and _is_http_url(part):
            materialized.append(_download_image_as_rgb(part))
        else:
            materialized.append(part)
    return materialized


def _split_text_and_images(text: str) -> List[Any]:
    parts: List[Any] = []
    cursor = 0
    for m in IMG_RE.finditer(text or ""):
        start, end = m.span()
        if start > cursor:
            chunk = (text or "")[cursor:start].strip()
            if chunk:
                parts.append(chunk)
        src = m.group(1)
        if src:
            parts.append(src)
        cursor = end
    tail = (text or "")[cursor:].strip()
    if tail:
        parts.append(tail)
    return parts or [text or ""]


def _maybe_split(content: str, *, use_image: bool) -> List[Any]:
    if not content:
        return []
    if use_image:
        return _split_text_and_images(content)
    return [content]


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
    elif ans_type in img_types and _is_http_url(ans_content.strip()):
        parts.append(f"【作答区域{slot_index}】对应的【学生作答】:")
        parts.append(ans_content.strip())
    else:
        parts.extend(_maybe_split(f"【作答区域{slot_index}】对应的【学生作答】: {ans_content}", use_image=False))

    if enable_ocr and _is_http_url(ans_content.strip()):
        ocr_res = ocr(ans_content)
        no_chinese = ocr_no_chinese and not has_chinese(ocr_res)
        is_short_enough = bool(ocr_min_length) and len(ocr_res) < ocr_min_length
        if no_chinese and is_short_enough:
            parts.append(f"【作答区域{slot_index}】对应的【学生作答】的ocr参考结果: {ocr_res}")

    return _materialize_image_parts(parts)


def _build_parts_for_scribble(
    question_text: str,
    analysis_text: str,
    std_answer: str,
    student_answer: dict,
    slot_index: int,
    *,
    as_image: set[str],
) -> List[Any]:
    parts: List[Any] = []
    _prompt = '请判断【学生作答】中的图片是否为学生的胡乱作答（乱涂乱画/和题目内容完全无关/无关内容），如果没有图片只有文字，则输出正常。严格只输出"正常"或"乱涂乱画"两个词之一，不要带句号、解释或其他任何内容。'
    parts.append(_prompt)
    parts.extend(_maybe_split(f"【题目】: {question_text}", use_image="question" in as_image))
    if analysis_text:
        parts.extend(_maybe_split(f"【整体解析】: {analysis_text}", use_image="analysis" in as_image))
    parts.extend(_maybe_split(f"【作答区域{slot_index}】对应的【标准答案】: {std_answer}", use_image="answer" in as_image))

    ans_content = (student_answer or {}).get("content") or ""
    ans_type = (student_answer or {}).get("answer_type") or ""
    img_types = {"白板", "拍照", "板书", "图片"}
    if ans_type in img_types and _is_http_url(ans_content.strip()):
        parts.append(f"【作答区域{slot_index}】对应的【学生作答】:")
        parts.append(ans_content.strip())
    else:
        parts.extend(_maybe_split(f"【作答区域{slot_index}】对应的【学生作答】: {ans_content}", use_image=False))

    return _materialize_image_parts(parts)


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
        print(f"[slot_grading_download_and_convert] 空作答跳过判分: global_index={slot_idx}")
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
    if _is_http_url(ans_text):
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
    """并发评测一个作答记录，返回字典结果。

    输入示例:
        question={"question_id":"q1", "slots":[...]}
        student_answers=[{"content":"https://xx.webp","answer_type":"板书"}]
    输出示例:
        {"question_id":"q1","slots":[{"result":"正确"}], ...}
    """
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
