"""Google Gemini through its REST API (AI Studio free tier). Standard library only.

Set GEMINI_API_KEY (a free key from Google AI Studio). GEMINI_MODEL overrides the model
name; check the current free-tier model names and limits in AI Studio, they change.
The key goes in a header, never in the URL, so it cannot end up in a log line.
"""

import json
import os
import urllib.error
import urllib.request

from .base import AIError, http_error_reason

DEFAULT_MODEL = "gemini-3.8-flash"
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiAssistant:
    def __init__(self, api_key=None, model=None, timeout=20.0, fetch=None):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
        self.timeout = timeout
        self._fetch = fetch or self._http_post

    def build_body(self, system: str, prompt: str, json_mode: bool) -> dict:
        # 2.5 models "think" first and the thinking counts against maxOutputTokens: with
        # a small limit the answer is cut off mid-JSON. Thinking is off (budget 0) for
        # this short, structured work, and the limit leaves room either way.
        config = {"temperature": 0.2, "maxOutputTokens": 2048}
        if self.model.startswith("gemini-2.5"):
            config["thinkingConfig"] = {"thinkingBudget": 0}
        if json_mode:
            config["responseMimeType"] = "application/json"
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": config,
        }

    def generate(self, *, system: str, prompt: str, json_mode: bool = False) -> str:
        if not self.api_key:
            raise AIError("GEMINI_API_KEY is not set")
        url = f"{BASE_URL}/{self.model}:generateContent"
        body = json.dumps(self.build_body(system, prompt, json_mode)).encode()
        raw = self._fetch(url, body)
        try:
            payload = json.loads(raw)
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIError("unexpected response shape") from exc
        if not isinstance(text, str) or not text.strip():
            raise AIError("empty answer")
        return text

    def _http_post(self, url: str, body: bytes) -> str:
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise AIError(http_error_reason(exc)) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AIError(f"provider unreachable: {exc}") from exc
