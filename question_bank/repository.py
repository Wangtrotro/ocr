"""Storage and retrieval helpers for question JSON payloads."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import requests

from .xiaoluxue import build_question_text_bundle

API_ENDPOINT = "https://question-api.xiaoluxue.cn/api/internal/v1/resource/get/question/info"


class QuestionRepository:
    def __init__(self, storage_dir: Path, *, allow_remote: bool = False):
        self.storage_dir = storage_dir
        self.allow_remote = allow_remote
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def fetch(self, question_id: str, *, keep_raw_html: bool = True) -> dict:
        payload = self._load_from_disk(question_id)
        if payload is None:
            payload = self._fetch_remote(question_id)
        if payload is None:
            msg = f"question {question_id} not found locally and remote fetch disabled"
            raise FileNotFoundError(msg)
        return build_question_text_bundle(payload, keep_raw_html=keep_raw_html)

    def fetch_origin(self, question_id: str) -> dict:
        """Return the raw question JSON (cached locally or fetched remotely)."""

        payload = self._load_from_disk(question_id)
        if payload is None:
            payload = self._fetch_remote(question_id)
        if payload is None:
            msg = f"question {question_id} not found locally and remote fetch disabled"
            raise FileNotFoundError(msg)
        return payload

    def _load_from_disk(self, question_id: str) -> Optional[dict]:
        json_path = self.storage_dir / f"{question_id}.json"
        if not json_path.exists():
            return None
        try:
            with json_path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"本地题目文件解析失败: {json_path}") from exc

    def _fetch_remote(self, question_id: str) -> Optional[dict]:
        if not self.allow_remote:
            return None
        headers = {"Accept": "application/json"}
        url = f"{API_ENDPOINT}?questionId={question_id}"
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data")
        if payload.get("code") not in {0, 200} or not data:
            raise RuntimeError(f"API returned no data for {question_id}: {payload}")
        json_path = self.storage_dir / f"{question_id}.json"
        with json_path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        return data
