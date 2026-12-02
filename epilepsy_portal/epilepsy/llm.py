"""内网 LLM 客户端（OpenAI 兼容 /v1/chat/completions 接口）。

配置项全部来自 Django settings（见 epilepsy_portal/settings/base.py）：
    LLM_ENABLED          是否启用
    LLM_API_URL          完整接口地址，如 http://10.30.50.38:11021/v1/chat/completions
    LLM_MODEL            模型名，如 Qwen3.6-35b-a3b1
    LLM_API_KEY          可选，非空时作为 Bearer Token
    LLM_TIMEOUT          读超时（秒）
    LLM_CONNECT_TIMEOUT  连接超时（秒），内网不可达时可快速失败

用法::

    from epilepsy.llm import chat

    text = chat([{"role": "user", "content": "你好"}])
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Union

import requests
from django.conf import settings

log = logging.getLogger(__name__)

Message = Dict[str, str]
Messages = Union[str, Sequence[Message]]


class LLMError(RuntimeError):
    """调用内网 LLM 失败时抛出。"""


def _config() -> Dict[str, Any]:
    return {
        "enabled": bool(getattr(settings, "LLM_ENABLED", True)),
        "url": getattr(settings, "LLM_API_URL", ""),
        "model": getattr(settings, "LLM_MODEL", ""),
        "api_key": getattr(settings, "LLM_API_KEY", "") or "",
        "timeout": float(getattr(settings, "LLM_TIMEOUT", 120)),
        "connect_timeout": float(getattr(settings, "LLM_CONNECT_TIMEOUT", 5)),
    }


def _normalize_messages(messages: Messages) -> List[Message]:
    """允许直接传字符串，等价于单条 user 消息。"""
    if isinstance(messages, str):
        return [{"role": "user", "content": messages}]
    normalized: List[Message] = []
    for m in messages:
        if not isinstance(m, dict) or "role" not in m or "content" not in m:
            raise LLMError("messages 每项必须是包含 role/content 的 dict")
        normalized.append({"role": m["role"], "content": m["content"]})
    return normalized


def _headers(cfg: Dict[str, Any]) -> Dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    return headers


def chat(
    messages: Messages,
    *,
    model: Optional[str] = None,
    temperature: float = 0.2,
    max_tokens: Optional[int] = None,
    top_p: Optional[float] = None,
    stop: Optional[Iterable[str]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> str:
    """单轮/多轮对话，返回模型回复的纯文本。

    失败时抛出 :class:`LLMError`，调用方需自行捕获。
    """
    cfg = _config()
    if not cfg["enabled"]:
        raise LLMError("LLM 功能未启用（LLM_ENABLED=0）")
    if not cfg["url"]:
        raise LLMError("未配置 LLM_API_URL")

    payload: Dict[str, Any] = {
        "model": model or cfg["model"],
        "messages": _normalize_messages(messages),
        "temperature": temperature,
        "stream": False,
    }
    if max_tokens is not None:
        payload["max_tokens"] = int(max_tokens)
    if top_p is not None:
        payload["top_p"] = float(top_p)
    if stop is not None:
        payload["stop"] = list(stop)
    if extra:
        payload.update(extra)

    started = time.perf_counter()
    try:
        resp = requests.post(
            cfg["url"],
            headers=_headers(cfg),
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            timeout=(cfg["connect_timeout"], cfg["timeout"]),
        )
    except requests.exceptions.ConnectTimeout as exc:
        raise LLMError(
            f"连接 LLM 超时（{cfg['connect_timeout']}s）：{cfg['url']}，请检查网络路由与防火墙"
        ) from exc
    except requests.exceptions.ReadTimeout as exc:
        raise LLMError(f"LLM 响应超时（{cfg['timeout']}s）：{cfg['url']}") from exc
    except requests.exceptions.RequestException as exc:
        raise LLMError(f"请求 LLM 失败：{exc}") from exc

    elapsed = time.perf_counter() - started
    log.info("LLM 调用完成 %.2fs model=%s status=%s", elapsed, payload["model"], resp.status_code)

    if resp.status_code != 200:
        raise LLMError(f"LLM 返回 HTTP {resp.status_code}：{resp.text[:500]}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise LLMError(f"LLM 返回非 JSON 内容：{resp.text[:500]}") from exc

    return extract_content(data)


def extract_content(data: Dict[str, Any]) -> str:
    """从 OpenAI 兼容响应里取出正文，兼容若干常见变体。"""
    try:
        choice = data["choices"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"LLM 响应缺少 choices：{str(data)[:500]}") from exc

    message = choice.get("message") or {}
    content = message.get("content")
    if content is None:
        # 部分推理模型把正文放在 reasoning_content 之外的 text 字段
        content = choice.get("text") or message.get("reasoning_content") or ""
    return str(content).strip()


def health_check(prompt: str = "你好，请只回复两个字：收到", timeout: Optional[float] = None) -> Dict[str, Any]:
    """连通性自检，返回结构化结果而不是抛异常，便于后台展示/命令行诊断。"""
    cfg = _config()
    result: Dict[str, Any] = {
        "enabled": cfg["enabled"],
        "url": cfg["url"],
        "model": cfg["model"],
        "ok": False,
        "latency_ms": None,
        "reply": None,
        "error": None,
    }
    if not cfg["enabled"]:
        result["error"] = "LLM 功能未启用"
        return result
    if timeout is not None:
        cfg["timeout"] = float(timeout)

    started = time.perf_counter()
    try:
        reply = chat(prompt, max_tokens=64)
        result["ok"] = True
        result["reply"] = reply
    except LLMError as exc:
        result["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001 - 自检不应把异常抛给调用方
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result
