"""
通义千问 API 封装：重试、缓存、JSON Mode。

qwen-max: 复杂推理(SQL编译/分析结论/多意图规划)
qwen-plus: 分类/路由/JSON生成(支持JSON Mode)
"""

from __future__ import annotations

import json
import hashlib
import time
from typing import Optional
from pathlib import Path

from config import (
    DASHSCOPE_API_KEY,
    QWEN_MAX_MODEL,
    QWEN_PLUS_MODEL,
    LLM_TEMPERATURE,
    LLM_MAX_RETRIES,
    LLM_TIMEOUT,
    PROJECT_ROOT,
)

_CACHE_DIR = PROJECT_ROOT / ".llm_cache"
_CACHE_DIR.mkdir(exist_ok=True)


def _cache_key(model: str, messages: list[dict], **kwargs) -> str:
    raw = json.dumps({"model": model, "messages": messages, **kwargs}, ensure_ascii=False, sort_keys=True)
    return hashlib.md5(raw.encode()).hexdigest()


def _read_cache(key: str) -> Optional[str]:
    path = _CACHE_DIR / f"{key}.json"
    if path.exists():
        data = json.loads(path.read_text())
        return data.get("content")
    return None


def _write_cache(key: str, content: str):
    path = _CACHE_DIR / f"{key}.json"
    path.write_text(json.dumps({"content": content}, ensure_ascii=False))


class LLMClient:
    def __init__(self, api_key: str = ""):
        self.api_key = api_key or DASHSCOPE_API_KEY
        self._client = None

    def _get_client(self):
        if self._client is None:
            import dashscope
            dashscope.api_key = self.api_key
            self._client = dashscope
        return self._client

    def chat(
        self,
        prompt: str,
        model: str = "",
        system: str = "你是一个专业的财务分析助手。",
        temperature: float = LLM_TEMPERATURE,
        use_cache: bool = True,
    ) -> str:
        """普通对话，返回文本。"""
        model = model or QWEN_MAX_MODEL
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]

        if use_cache:
            key = _cache_key(model, messages, temperature=temperature)
            cached = _read_cache(key)
            if cached:
                return cached

        dashscope = self._get_client()
        for attempt in range(LLM_MAX_RETRIES):
            try:
                response = dashscope.Generation.call(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    result_format="message",
                )
                if response.status_code == 200:
                    content = response.output.choices[0].message.content
                    if use_cache:
                        _write_cache(key, content)
                    return content
                else:
                    print(f"  [LLM] 错误 {response.status_code}: {response.message}")
            except Exception as e:
                print(f"  [LLM] 异常 (attempt {attempt+1}): {e}")
                time.sleep(2 ** attempt)

        return ""

    def chat_json(
        self,
        prompt: str,
        model: str = "",
        system: str = "你是一个专业的财务分析助手。请严格以JSON格式返回结果。",
        temperature: float = LLM_TEMPERATURE,
        use_cache: bool = True,
    ) -> Optional[dict]:
        """JSON Mode 对话，返回解析后的字典。使用 qwen-plus 的 JSON Mode。"""
        model = model or QWEN_PLUS_MODEL
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]

        if use_cache:
            key = _cache_key(model, messages, temperature=temperature, json_mode=True)
            cached = _read_cache(key)
            if cached:
                try:
                    return json.loads(cached)
                except json.JSONDecodeError:
                    pass

        dashscope = self._get_client()
        for attempt in range(LLM_MAX_RETRIES):
            try:
                response = dashscope.Generation.call(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    result_format="message",
                    response_format={"type": "json_object"},
                )
                if response.status_code == 200:
                    content = response.output.choices[0].message.content
                    if use_cache:
                        _write_cache(key, content)
                    return json.loads(content)
                else:
                    print(f"  [LLM-JSON] 错误 {response.status_code}: {response.message}")
            except json.JSONDecodeError:
                text = response.output.choices[0].message.content if response.status_code == 200 else ""
                text = text.strip()
                if text.startswith("```"):
                    text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    print(f"  [LLM-JSON] JSON解析失败 (attempt {attempt+1})")
            except Exception as e:
                print(f"  [LLM-JSON] 异常 (attempt {attempt+1}): {e}")
                time.sleep(2 ** attempt)

        return None

    def chat_with_history(
        self,
        messages: list[dict],
        model: str = "",
        temperature: float = LLM_TEMPERATURE,
    ) -> str:
        """支持多轮对话历史。"""
        model = model or QWEN_MAX_MODEL
        dashscope = self._get_client()

        for attempt in range(LLM_MAX_RETRIES):
            try:
                response = dashscope.Generation.call(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    result_format="message",
                )
                if response.status_code == 200:
                    return response.output.choices[0].message.content
                else:
                    print(f"  [LLM-HIST] 错误 {response.status_code}: {response.message}")
            except Exception as e:
                print(f"  [LLM-HIST] 异常 (attempt {attempt+1}): {e}")
                time.sleep(2 ** attempt)

        return ""


_default_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    global _default_client
    if _default_client is None:
        _default_client = LLMClient()
    return _default_client
