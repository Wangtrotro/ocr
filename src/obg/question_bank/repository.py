"""Storage and retrieval helpers for question JSON payloads."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

import requests

from .xiaoluxue import build_question_text_bundle

API_ENDPOINT = "https://question-api.xiaoluxue.cn/api/internal/v1/resource/get/question/info"
API_ENDPOINT_BATCH = "https://question-api.xiaoluxue.cn/api/internal/v1/resource/get/question/info/list"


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

    def _fetch_remote_batch(self, question_ids: List[str]) -> Dict[str, dict]:
        if not self.allow_remote:
            return {}
        if not question_ids:
            return {}
        if len(question_ids) > 200:
            raise ValueError(f"批量拉取最多支持 200 个题目，当前: {len(question_ids)}")

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        body = {
            "questionIdList": question_ids,
            "needContent": 1,
        }
        response = requests.post(API_ENDPOINT_BATCH, json=body, headers=headers, timeout=30)
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") not in {0, 200}:
            raise RuntimeError(f"批量 API 返回错误: {payload}")

        data = payload.get("data")
        if not isinstance(data, dict):
            raise RuntimeError(f"批量 API 返回 data 字段格式错误，期望 dict，实际: {type(data)}")
        question_list = data.get("list")
        if not isinstance(question_list, list):
            raise RuntimeError(f"批量 API 返回 data.list 字段格式错误，期望 list，实际: {type(question_list)}")

        result: Dict[str, dict] = {}
        for item in question_list:
            if not isinstance(item, dict):
                continue
            qid = item.get("questionId")
            if not qid:
                continue
            result[qid] = item
            json_path = self.storage_dir / f"{qid}.json"
            with json_path.open("w", encoding="utf-8") as handle:
                json.dump(item, handle, ensure_ascii=False, indent=2)
        return result

    def fetch_batch(self, question_ids: List[str], *, keep_raw_html: bool = True) -> Dict[str, dict]:
        if not question_ids:
            return {}

        need_fetch: List[str] = []
        result: Dict[str, dict] = {}

        for qid in question_ids:
            payload = self._load_from_disk(qid)
            if payload is None:
                need_fetch.append(qid)
                continue
            result[qid] = build_question_text_bundle(payload, keep_raw_html=keep_raw_html)

        if need_fetch:
            batch_size = 200
            for i in range(0, len(need_fetch), batch_size):
                batch_ids = need_fetch[i : i + batch_size]
                fetched = self._fetch_remote_batch(batch_ids)
                missing = [qid for qid in batch_ids if qid not in fetched]
                if missing:
                    raise RuntimeError(f"批量接口未返回全部题目，缺失: {missing[:20]}")
                for qid, payload in fetched.items():
                    result[qid] = build_question_text_bundle(payload, keep_raw_html=keep_raw_html)

        return result
