"""Any provider that speaks the OpenAI chat-completions protocol. Standard library only.

That covers OpenAI, Groq, OpenRouter, Together, Mistral, DeepSeek, Anthropic's compatibility
endpoint, and models you run yourself (Ollama, LM Studio, vLLM). Choose one with three
settings and no code change:

    AI_BASE_URL   e.g. https://api.openai.com/v1   (http://localhost:11434/v1 for Ollama)
    AI_API_KEY    the provider's key (a local server may take any text)
    AI_MODEL      the model name the provider documents

AI_JSON_MODE=false stops us asking for a JSON reply format, for the few servers that
reject it (the answer is validated either way). The key goes in a header, never a URL.
"""

import json
import os
import urllib.error
import urllib.request

from .base import AIError, http_error_reason


class OpenAICompatibleAssistant:
    def __init__(
        self,
        base_url=None,
        api_key=None,
        model=None,
        json_mode=None,
        timeout=10.0,
        fetch=None,
    ):
        self.base_url = (base_url or os.environ.get("AI_BASE_URL", "")).rstrip("/")
        self.api_key = (
            api_key if api_key is not None else os.environ.get("AI_API_KEY", "")
        )
        self.model = model or os.environ.get("AI_MODEL", "")
        if json_mode is None:
            json_mode = os.environ.get("AI_JSON_MODE", "true").lower() != "false"
        self.use_json_mode = json_mode
        self.timeout = timeout
        self._fetch = fetch or self._http_post

    def build_body(self, system: str, prompt: str, json_mode: bool) -> dict:
        body = {
            "model": self.model,
            "temperature": 0.2,
            "max_tokens": 600,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        if json_mode and self.use_json_mode:
            body["response_format"] = {"type": "json_object"}
        return body

    def generate(self, *, system: str, prompt: str, json_mode: bool = False) -> str:
        if not (self.base_url and self.model):
            raise AIError("AI_BASE_URL and AI_MODEL must be set")
        if not self.base_url.startswith(("http://", "https://")):
            raise AIError("AI_BASE_URL must start with http:// or https://")
        body = json.dumps(self.build_body(system, prompt, json_mode)).encode()
        raw = self._fetch(f"{self.base_url}/chat/completions", body)
        try:
            text = json.loads(raw)["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIError("unexpected response shape") from exc
        if not isinstance(text, str) or not text.strip():
            raise AIError("empty answer")
        return text

    def _http_post(self, url: str, body: bytes) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise AIError(http_error_reason(exc)) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AIError(f"provider unreachable: {exc}") from exc
