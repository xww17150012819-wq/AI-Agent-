from collections.abc import Iterator

import httpx

from app.core.config import settings


class OpenAICompatibleProvider:
    """Explicit development fallback. Production uses DeepSeek Harness."""

    name = "direct"

    def __init__(self) -> None:
        self.chat_url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
        self.embedding_url = f"{settings.embedding_base_url.rstrip('/')}/embeddings"

    @staticmethod
    def _headers(api_key: str) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    def start(self) -> None:
        return None

    def close(self) -> None:
        return None

    def health(self) -> bool:
        try:
            return httpx.get(
                f"{settings.llm_base_url.rstrip('/')}/models",
                headers=self._headers(settings.llm_api_key),
                timeout=3,
            ).is_success
        except httpx.HTTPError:
            return False

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = httpx.post(
            self.embedding_url,
            headers=self._headers(settings.embedding_api_key),
            json={"model": settings.embedding_model, "input": texts},
            timeout=settings.model_timeout_seconds,
        )
        response.raise_for_status()
        data = sorted(response.json()["data"], key=lambda item: item.get("index", 0))
        vectors = [item["embedding"] for item in data]
        for vector in vectors:
            if len(vector) != settings.embedding_dimensions:
                raise ValueError(f"Embedding 维度不匹配：期望 {settings.embedding_dimensions}，实际 {len(vector)}")
        return vectors

    def complete(self, messages: list[dict[str, str]], *, task_type: str = "chat") -> str:
        response = httpx.post(
            self.chat_url,
            headers=self._headers(settings.llm_api_key),
            json={"model": settings.llm_model, "messages": messages, "stream": False, "temperature": 0.1},
            timeout=settings.model_timeout_seconds,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    def stream(self, messages: list[dict[str, str]], *, task_type: str = "chat") -> Iterator[str]:
        with httpx.stream(
            "POST",
            self.chat_url,
            headers=self._headers(settings.llm_api_key),
            json={"model": settings.llm_model, "messages": messages, "stream": True, "temperature": 0.1},
            timeout=settings.model_timeout_seconds,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                payload = line[6:]
                if payload == "[DONE]":
                    break
                try:
                    choice = __import__("json").loads(payload)["choices"][0]
                    content = choice.get("delta", {}).get("content")
                    if content:
                        yield content
                except (KeyError, ValueError, TypeError):
                    continue
