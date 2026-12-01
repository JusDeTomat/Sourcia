"""Minimal client for any OpenAI-compatible API (Mistral, Scaleway, OVHcloud, Ollama, vLLM...).

No call is made when no service is configured: the app then runs in "search mode" (extractive answers,
no generative AI).
"""

import json
import logging
from collections.abc import AsyncIterator

import httpx
import numpy as np

from .config import get_settings

log = logging.getLogger("sourcia.llm")


class LLMError(Exception):
    pass


def _headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"} if key else {}


def _url(base: str, path: str) -> str:
    return base.rstrip("/") + path


def embed_sync(texts: list[str]) -> list[np.ndarray]:
    s = get_settings()
    out: list[np.ndarray] = []
    with httpx.Client(timeout=s.llm_timeout) as client:
        for i in range(0, len(texts), 32):
            batch = [t[:8000] for t in texts[i : i + 32]]
            r = client.post(
                _url(s.llm_base_url, "/embeddings"),
                headers=_headers(s.llm_api_key),
                json={"model": s.embedding_model, "input": batch},
            )
            if r.status_code >= 400:
                raise LLMError(f"Embeddings: error {r.status_code} {r.text[:200]}")
            data = sorted(r.json()["data"], key=lambda d: d["index"])
            out.extend(np.asarray(d["embedding"], dtype=np.float32) for d in data)
    return out


async def embed_query(text: str) -> np.ndarray | None:
    s = get_settings()
    if not s.embeddings_enabled:
        return None
    try:
        # A local model (Ollama) may take a while to load on the first question: use the LLM timeout.
        async with httpx.AsyncClient(timeout=s.llm_timeout) as client:
            r = await client.post(
                _url(s.llm_base_url, "/embeddings"),
                headers=_headers(s.llm_api_key),
                json={"model": s.embedding_model, "input": [text]},
            )
            r.raise_for_status()
            return np.asarray(r.json()["data"][0]["embedding"], dtype=np.float32)
    except Exception:
        log.exception("Could not embed the question; falling back to keyword search")
        return None


async def complete(messages: list[dict], max_tokens: int = 200) -> str:
    s = get_settings()
    async with httpx.AsyncClient(timeout=s.llm_timeout) as client:
        r = await client.post(
            _url(s.llm_base_url, "/chat/completions"),
            headers=_headers(s.llm_api_key),
            json={"model": s.llm_model, "messages": messages, "temperature": 0, "max_tokens": max_tokens},
        )
        if r.status_code >= 400:
            raise LLMError(f"LLM: error {r.status_code}")
        return r.json()["choices"][0]["message"]["content"].strip()


async def stream(messages: list[dict], usage: dict) -> AsyncIterator[str]:
    """Yields the answer piece by piece. `usage` receives the token counts."""
    s = get_settings()
    payload = {
        "model": s.llm_model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 900,
        "stream": True,
    }
    if ":11434" in s.llm_base_url:
        # Ollama only sends token counts (Statistics page) when asked; strict APIs refuse unknown fields.
        payload["stream_options"] = {"include_usage": True}
    async with (
        httpx.AsyncClient(timeout=s.llm_timeout) as client,
        client.stream(
            "POST", _url(s.llm_base_url, "/chat/completions"), headers=_headers(s.llm_api_key), json=payload
        ) as r,
    ):
        if r.status_code >= 400:
            body = (await r.aread())[:300]
            raise LLMError(f"LLM: error {r.status_code} {body!r}")
        async for line in r.aiter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                continue
            if chunk.get("usage"):
                usage["prompt"] = chunk["usage"].get("prompt_tokens", 0)
                usage["completion"] = chunk["usage"].get("completion_tokens", 0)
            for choice in chunk.get("choices") or []:
                delta = (choice.get("delta") or {}).get("content")
                if delta:
                    yield delta
