"""Parser utilities for Xiaoluxue question JSON payloads."""

from __future__ import annotations

import html
import re
from typing import Dict, List


_BLANK_SPAN_RE = re.compile(
    # 允许 blank span 内带单位/latex 等内容，例如:
    #   <span ...></span>
    #   <span ...>\(\mathrm{km}\)</span>
    # 注意：这里非贪婪匹配 span 内容，避免跨多个 span 过度吞噬
    r'<span[^>]*data-tiptype="question-blank_filling"[^>]*>[\s\S]*?</span>',
    flags=re.IGNORECASE,
)



def _decode_entities(text: str) -> str:
    """HTML实体解码并压缩空白。

    输入示例: "&lt;p&gt;1&lt;/p&gt;"
    输出示例: "<p>1</p>"
    """
    if not text:
        return ""
    decoded = html.unescape(text)
    replacements = {
        "\\u003c": "<",
        "\\u003e": ">",
        "&nbsp;": " ",
    }
    for old, new in replacements.items():
        decoded = decoded.replace(old, new)
    decoded = re.sub(r"[ \t]+", " ", decoded)
    return decoded.strip()


def _mark_answer_blanks(text: str, counter: list[int] | None = None) -> str:
    """将占位 span 替换为【作答区域N】。

    counter: 单元素列表，记录当前编号（原地自增），用于全题递增。
    """
    if not text:
        return ""

    if counter is None:
        placeholder_idx = 0
        def repl_no_counter(_: re.Match) -> str:
            nonlocal placeholder_idx
            token = f"【作答区域{placeholder_idx}】"
            placeholder_idx += 1
            return token
        return _BLANK_SPAN_RE.sub(repl_no_counter, text)

    def repl(_: re.Match) -> str:
        idx = counter[0]
        counter[0] += 1
        return f"【作答区域{idx}】"

    return _BLANK_SPAN_RE.sub(repl, text)


def _strip_html(text: str, counter: list[int] | None = None) -> str:
    """去标签、保留换行，并按需标记空白。

    输入示例: "<p>a<br>b</p>" -> "a\nb"
    """
    if not text:
        return ""
    text = _decode_entities(text)
    # 保留图片：统一成 <img src="...">，无 src 时用占位
    def _img_repl(match: re.Match) -> str:
        src = match.group(1)
        return f'<img src="{src}">' if src else "[图片]"

    text = re.sub(r'<img[^>]*src="([^"]+)"[^>]*>', _img_repl, text, flags=re.IGNORECASE)
    text = _mark_answer_blanks(text, counter)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    # 去掉除 img 之外的标签
    text = re.sub(r"<(?!img\b)[^>]+>", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _clean_field(value: str, counter: list[int] | None = None, *, keep_raw_html: bool = False) -> str:
    if keep_raw_html:
        return (value or "").strip()
    return _strip_html(value or "", counter)


def _collect_options(container: Dict, *, keep_raw_html: bool = False) -> List[str]:
    """提取选项列表，形如 ['A. 1', 'B. 2']（扁平）。"""
    option_lines: List[str] = []
    matrix = container.get("questionOptionMatrix")
    if not isinstance(matrix, list):
        return option_lines
    for row in matrix:
        if not isinstance(row, list):
            continue
        for cell in row:
            if not isinstance(cell, dict):
                continue
            key = _clean_field(cell.get("optionKey") or "", keep_raw_html=keep_raw_html)
            val = _clean_field(cell.get("optionVal") or "", keep_raw_html=keep_raw_html)
            if not key and not val:
                continue
            option_lines.append(f"{key}. {val}" if key and val else key or val)
    return option_lines


def _collect_option_rows(container: Dict, *, keep_raw_html: bool = False) -> List[List[str]]:
    """按行提取选项，每行是 ['A. 1', 'B. 2']。"""
    rows: List[List[str]] = []
    matrix = container.get("questionOptionMatrix")
    if not isinstance(matrix, list):
        return rows
    for row in matrix:
        if not isinstance(row, list):
            continue
        parts: List[str] = []
        for cell in row:
            if not isinstance(cell, dict):
                continue
            key = _clean_field(cell.get("optionKey") or "", keep_raw_html=keep_raw_html)
            val = _clean_field(cell.get("optionVal") or "", keep_raw_html=keep_raw_html)
            if not key and not val:
                continue
            parts.append(f"{key}. {val}" if key and val else key or val)
        if parts:
            rows.append(parts)
    return rows


def _format_option_rows(rows: List[List[str]]) -> List[str]:
    """将按行选项格式化。

    - 多行时：前缀行号，例如 '1. A. foo B. bar'
    - 单行时：不加行号，直接 'A. foo B. bar'
    """
    lines: List[str] = []
    if not rows:
        return lines
    if len(rows) == 1:
        lines.append(" ".join(rows[0]))
    else:
        for idx, row in enumerate(rows, start=1):
            lines.append(f"{idx}. " + " ".join(row))
    return lines


def _collect_answer_lines(container: Dict, *, keep_raw_html: bool = False) -> List[str]:
    """提取答案行，每行可能包含多个空格分隔的 key/val。

    若 key/val 都为空则跳过；允许只有选项字母（多选题常见）。
    keep_raw_html=True 时保留 HTML（含 img），不清洗。
    """
    qa = container.get("questionAnswer", {})
    matrix = qa.get("answerOptionMatrix")
    if not isinstance(matrix, list):
        return []
    lines: List[str] = []
    for row in matrix:
        if not isinstance(row, list):
            continue
        parts: List[str] = []
        for cell in row:
            if not isinstance(cell, dict):
                continue
            key = _clean_field(cell.get("optionKey") or "", keep_raw_html=keep_raw_html)
            val = _clean_field(cell.get("optionVal") or "", keep_raw_html=keep_raw_html)
            if not key and not val:
                continue
            text = f"{key} {val}".strip()
            if text:
                parts.append(text)
        if parts:
            lines.append(" ".join(parts))
    return lines


def _render_stem_with_blanks(
    stem_raw: str,
    answer_count: int,
    counter: list[int],
    label: str,
    *,
    allow_no_answer: bool = False,
    keep_raw_html: bool = False,
) -> tuple[str, list[int]]:
    """渲染题干，校验空白/答案数量并补充作答区域。

    输入示例:
        stem_raw = '求解<span data-index=\"1\"></span>'
        answer_count = 1
        counter = [1]
    输出示例: ('求解【作答区域1】', [1])
    """

    raw = (stem_raw or "").strip()
    blanks = len(_BLANK_SPAN_RE.findall(raw))

    if allow_no_answer and answer_count == 0 and blanks == 0:
        text = raw if keep_raw_html else _strip_html(raw, None)
        return text, []

    # Validation rules
    if blanks in (0, 1):
        if answer_count != 1:
            raise ValueError(f"{label} blanks={blanks} but answer_count={answer_count}")
        blanks_to_assign = 1
    elif blanks != answer_count:
        raise ValueError(f"{label} blanks={blanks} but answer_count={answer_count}")
    else:
        blanks_to_assign = blanks

    start_idx = counter[0]
    assigned: list[int] = []

    if blanks > 0:
        text = _mark_answer_blanks(raw, counter) if keep_raw_html else _strip_html(raw, counter)
        end_idx = counter[0]
        assigned = list(range(start_idx, end_idx))
    else:
        text = raw if keep_raw_html else _strip_html(raw, None)
        text = f"{text}【作答区域{start_idx}】"
        counter[0] += blanks_to_assign
        assigned = [start_idx]

    return text, assigned


def build_question_text_bundle(question_json: Dict, *, keep_raw_html: bool = True) -> Dict[str, str]:
    """将题库原始 JSON 转为给 LLM 的纯文本包。

    输入示例: question_json = {"questionId": "...", "questionContent": {...}}
    输出示例:
        {
          "question_id": "q1",
          "question_text": "题干...\\n子题1. ...【作答区域1】",
          "answer_text": "子题1: 答案",
          "analysis_text": "解析...",
          "slots": [{"global_index": 1, "sub_question_index": 0, "blank_index": 1, "answer": "42"}]
        }
    """

    question_id = (question_json.get("questionId") or question_json.get("questionID") or "").strip()
    blank_counter = [0]
    sub_index_counter = [0]

    def _process_node(node: Dict, path: List[int]) -> tuple[List[str], List[str], List[dict]]:
        """递归处理节点，生成文本、答案与 slots。

        path: 显示用编号路径（1-based），根为空，子题如 [1]，[2]，子子题如 [1, 1]。
        """

        content = node.get("questionContent", {}) if isinstance(node, dict) else {}
        children_raw = content.get("subQuestionList") or node.get("subQuestionList") or []
        children = [c for c in children_raw if isinstance(c, dict)]
        has_children = bool(children)

        text_parts: List[str] = []
        answer_parts: List[str] = []
        slots: List[dict] = []

        stem_raw = (content.get("questionStem") or "").strip()
        option_rows = _collect_option_rows(content, keep_raw_html=keep_raw_html)
        path_str = ".".join(str(i) for i in path if i)

        if has_children:
            # 本层仅呈现题干/选项，不生成作答区域
            stem = stem_raw if keep_raw_html else _strip_html(stem_raw, None)
            if stem:
                prefix = "<br>" if path_str else ""
                text_parts.append(f"{prefix}{path_str}. {stem}" if path_str else stem)
            text_parts.extend(_format_option_rows(option_rows))

            for child_idx, child in enumerate(children, start=1):
                child_texts, child_answers, child_slots = _process_node(child, path + [child_idx])
                text_parts.extend(child_texts)
                answer_parts.extend(child_answers)
                slots.extend(child_slots)
            return text_parts, answer_parts, slots

        # 叶子节点：生成作答区域
        idx = sub_index_counter[0]
        sub_index_counter[0] += 1
        ans_lines = _collect_answer_lines(node, keep_raw_html=keep_raw_html)
        stem, assigned_indices = _render_stem_with_blanks(
            stem_raw,
            len(ans_lines),
            blank_counter,
            f"子题{path_str or idx}",
            keep_raw_html=keep_raw_html,
        )
        display_idx = path_str or str(idx + 1)  # 显示编号从 1 开始，根为空
        prefix = "<br>" if display_idx else ""
        lines = [f"{prefix}{display_idx}. {stem}" if display_idx and stem else (f"{prefix}{display_idx}" if display_idx else stem)]
        lines.extend(_format_option_rows(option_rows))
        text_parts.append("\n".join(filter(None, lines)))

        if ans_lines:
            if len(ans_lines) != len(assigned_indices):
                raise ValueError(f"子题{idx} blanks={len(assigned_indices)} but answer_count={len(ans_lines)}")
            for local_idx, (slot_id, ans) in enumerate(zip(assigned_indices, ans_lines)):
                answer_parts.append(f"【作答区域{slot_id}】: {ans}")
                slots.append(
                    {
                        "global_index": slot_id,
                        "sub_question_index": idx,
                        "blank_index": local_idx,
                        "answer": ans,
                    }
                )

        return text_parts, answer_parts, slots

    question_lines, answer_parts, slots = _process_node(question_json, [])
    analysis = _clean_field((question_json.get("questionExplanation") or "").strip(), keep_raw_html=keep_raw_html)

    return {
        "question_id": question_id,
        "question_text": "\n".join(filter(None, question_lines)),
        "answer_text": "\n".join(filter(None, answer_parts)),
        "analysis_text": analysis,
        "slots": slots,
    }
