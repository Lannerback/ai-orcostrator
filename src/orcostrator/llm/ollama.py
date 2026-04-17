from __future__ import annotations

import json
from typing import Any

import httpx


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str, model: str, timeout_s: float = 600.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_s

    def chat(self, system: str, user: str) -> str:
        url = f"{self._base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            body = exc.response.text.strip()
            snippet = f" {body[:2000]}" if body else ""
            raise OllamaError(
                f"Ollama request failed: {exc!s}.{snippet}"
            ) from exc
        except httpx.HTTPError as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise OllamaError("Ollama returned invalid JSON") from exc

        message = data.get("message")
        if not isinstance(message, dict):
            raise OllamaError("Ollama response missing message")
        content = message.get("content")
        if not isinstance(content, str):
            raise OllamaError("Ollama message content is not a string")
        return content
