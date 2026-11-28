"""Shared zero-dependency Gemini-First -> Groq Auto-Fallback LLM client with strict JSON-mode & parse-retry protection."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any

from src.utils import get_logger

logger = get_logger("llm_router")


def _extract_json(raw: str) -> dict[str, Any]:
    txt = (raw or "").strip()
    if "```" in txt:
        for part in txt.split("```"):
            s = part.strip()
            if s.startswith("json"):
                s = s[4:].strip()
            if s.startswith("{") and s.endswith("}"):
                return json.loads(re.sub(r",\s*([}\]])", r"\1", s), strict=False)
    s, e = txt.find("{"), txt.rfind("}")
    if s == -1 or e <= s:
        raise ValueError("No JSON object in LLM response")
    parsed = json.loads(re.sub(r",\s*([}\]])", r"\1", txt[s : e + 1]), strict=False)
    if not isinstance(parsed, dict):
        raise ValueError("Top-level JSON is not an object")
    return parsed


def _call_gemini_rest(api_key: str, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> dict[str, Any]:
    last_err = None
    for model in ("gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-pro"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": max_tokens,
                    "responseMimeType": "application/json",
                },
            }
        ).encode("utf-8")
        for attempt in range(2):
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=55) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    parts = (((data.get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
                    txt = "".join(str(p.get("text", "")) for p in parts).strip()
                    return _extract_json(txt)
            except urllib.error.HTTPError as err:
                last_err = f"HTTP {err.code}"
                if err.code in (404, 429, 402, 403):
                    logger.warning("[Gemini:%s] quota/auth (%s) — trying next...", model, last_err)
                    break
            except Exception as exc:
                last_err = str(exc)
                logger.warning("[Gemini:%s] attempt %d parse/net error (%s) — retrying...", model, attempt + 1, last_err)
                time.sleep(2.0)
    raise RuntimeError(f"Gemini unavailable: {last_err}")


def _call_groq_rest(api_key: str, system_prompt: str, user_prompt: str, temperature: float, max_tokens: int) -> dict[str, Any]:
    time.sleep(4.0)
    last_err = None
    for model in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            "temperature": temperature,
            "max_tokens": max(2400, max_tokens),
            "response_format": {"type": "json_object"},
        }
        if "gpt-oss" in model:
            body["reasoning_effort"] = "low"
        payload = json.dumps(body).encode("utf-8")
        for attempt in range(2):
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", "User-Agent": "shorts-llm-router/1.1"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=55) as resp:
                    txt = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"].get("content") or ""
                    return _extract_json(txt)
            except urllib.error.HTTPError as err:
                last_err = f"HTTP {err.code}"
                if err.code == 429 and attempt == 0:
                    time.sleep(16.0)
                    continue
                if err.code == 400 and "response_format" in str(body):
                    body.pop("response_format", None)
                    payload = json.dumps(body).encode("utf-8")
                    continue
                break
            except Exception as exc:
                last_err = str(exc)
                logger.warning("[Groq:%s] attempt %d JSON/net error (%s) — retrying...", model, attempt + 1, last_err)
                time.sleep(2.5)
    raise RuntimeError(f"Groq unavailable: {last_err}")


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 4000,
    tag: str = "llm",
) -> dict[str, Any]:
    """Primary: Gemini API (GEMINI_API_KEY). Auto-Fallback: Groq (GROQ_API_KEY)."""
    raw_gemini = os.environ.get("GEMINI_API_KEY", "").strip()
    raw_groq = os.environ.get("GROQ_API_KEY", "").strip()

    gemini_key = raw_gemini if raw_gemini.startswith("AIza") else ""
    groq_key = raw_groq or (raw_gemini if raw_gemini.startswith("gsk_") else "")

    if gemini_key:
        try:
            return _call_gemini_rest(gemini_key, system_prompt, user_prompt, temperature, max_tokens)
        except Exception as exc:
            logger.warning("[%s] Gemini failed (%s) — auto-switching to Groq backup!", tag, exc)

    if groq_key:
        return _call_groq_rest(groq_key, system_prompt, user_prompt, temperature, max_tokens)

    raise RuntimeError("Neither valid Gemini key (AIza...) nor Groq key (gsk_...) is available.")
