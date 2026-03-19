"""Paddle OCR client for whiteboard answer images."""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image as PILImage

from src.obg.infra.image_parts import is_http_url

API_URL = "https://x208gae7g8b0fcv6.aistudio-app.com/layout-parsing"
TOKEN = "e46de393fc293cda9ffe9496d3a9928f15b3504e"
REQUEST_TIMEOUT = 60

_DEFAULT_PAYLOAD = {
    "markdownIgnoreLabels": [
        "header",
        "header_image",
        "footer",
        "footer_image",
        "number",
        "footnote",
        "aside_text",
    ],
    "useDocOrientationClassify": False,
    "useDocUnwarping": False,
    "useLayoutDetection": False,
    "useChartRecognition": False,
    "useSealRecognition": False,
    "useOcrForImageBlock": True,
    "mergeTables": False,
    "relevelTitles": False,
    "layoutShapeMode": "auto",
    "promptLabel": "ocr",
    "repetitionPenalty": 1,
    "temperature": 0,
    "topP": 1,
    "minPixels": 147384,
    "maxPixels": 2822400,
    "layoutNms": True,
}


def _read_file_bytes(file_path: str) -> bytes:
    return Path(file_path).read_bytes()


def _download_bytes(url: str) -> bytes:
    resp = requests.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp.content


def _normalize_image_bytes(file_bytes: bytes) -> bytes:
    """Convert arbitrary image bytes to white-background PNG bytes."""
    with PILImage.open(BytesIO(file_bytes)) as image:
        rgba = image.convert("RGBA")
        white_bg = PILImage.new("RGB", rgba.size, "white")
        white_bg.paste(rgba, mask=rgba.split()[-1])
        buffer = BytesIO()
        white_bg.save(buffer, format="PNG")
        return buffer.getvalue()


def _extract_markdown_text(payload: dict) -> str:
    result = payload.get("result")
    if not isinstance(result, dict):
        raise ValueError("Paddle OCR 响应缺少 result")
    layout_results = result.get("layoutParsingResults")
    if not isinstance(layout_results, list):
        raise ValueError("Paddle OCR 响应缺少 layoutParsingResults")

    texts: list[str] = []
    for item in layout_results:
        markdown = item.get("markdown") if isinstance(item, dict) else None
        text = markdown.get("text") if isinstance(markdown, dict) else None
        if text is None:
            raise ValueError("Paddle OCR 响应缺少 markdown.text")
        cleaned = str(text).strip()
        if cleaned:
            texts.append(cleaned)
    return "\n\n".join(texts).strip()


def ocr_image(file_path_or_url: str) -> str:
    if is_http_url(file_path_or_url):
        file_bytes = _download_bytes(file_path_or_url)
    else:
        file_bytes = _read_file_bytes(file_path_or_url)
    file_bytes = _normalize_image_bytes(file_bytes)

    headers = {
        "Authorization": f"token {TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "file": base64.b64encode(file_bytes).decode("ascii"),
        "fileType": 1,
        **_DEFAULT_PAYLOAD,
    }
    response = requests.post(API_URL, json=payload, headers=headers, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return _extract_markdown_text(response.json())
