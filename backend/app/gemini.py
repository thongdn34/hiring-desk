import json
import os
import sys

import httpx

from app.scoring import SYSTEM_INSTRUCTION, TransientError


class GeminiClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._transport = transport

    @property
    def model_name(self) -> str:
        return os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite") or "gemini-3.5-flash-lite"

    def complete(self, request: str) -> str:
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not key:
            raise TransientError("missing API key")
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model_name}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
            "contents": [{"role": "user", "parts": [{"text": request}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            with httpx.Client(transport=self._transport, timeout=30.0) as http:
                response = http.post(url, headers={"x-goog-api-key": key}, json=payload)
        except httpx.TimeoutException as exc:
            raise TransientError("timeout") from exc
        except httpx.TransportError as exc:
            raise TransientError("connection") from exc
        if response.status_code in {408, 429} or response.status_code >= 500:
            raise TransientError(f"http {response.status_code}")
        if response.status_code != 200:
            detail = " ".join(response.text.split())[:300]
            print(f"gemini {response.status_code}: {detail}", file=sys.stderr, flush=True)
            return ""
        try:
            body = response.json()
        except json.JSONDecodeError:
            return ""
        candidates = body.get("candidates") or []
        if not candidates:
            return ""
        parts = (candidates[0].get("content") or {}).get("parts") or []
        if not parts:
            return ""
        text = parts[0].get("text")
        return text if isinstance(text, str) else ""
