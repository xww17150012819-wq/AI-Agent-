from __future__ import annotations

import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.providers.direct import OpenAICompatibleProvider


class HarnessUnavailableError(RuntimeError):
    pass


class DeepSeekHarnessProvider:
    """Long-lived DeepSeek Harness runtime driven through its Python JSON-RPC SDK.

    Chat/generation always goes through Harness. Embeddings use a separate gateway
    because the Harness agent SDK does not expose an embedding operation.
    """

    name = "harness"

    def __init__(self) -> None:
        self._runtime: Any | None = None
        self._lock = threading.RLock()
        self._embedding = OpenAICompatibleProvider()

    @staticmethod
    def _sdk_class():
        try:
            from deepseek_harness import DeepSeekHarness
        except ImportError as exc:
            raise HarnessUnavailableError(
                "缺少 deepseek-harness-sdk，请在后端虚拟环境中安装项目依赖"
            ) from exc
        return DeepSeekHarness

    def start(self) -> None:
        if self._runtime is not None:
            return
        runtime_class = self._sdk_class()
        Path(settings.harness_dsh_home).mkdir(parents=True, exist_ok=True)
        Path(settings.harness_workspace).mkdir(parents=True, exist_ok=True)
        runtime_home = Path(settings.harness_runtime_home).resolve()
        runtime_cache = runtime_home / ".cache"
        runtime_home.mkdir(parents=True, exist_ok=True)
        runtime_cache.mkdir(parents=True, exist_ok=True)
        # Register the project's OpenAI-compatible provider with Harness.  The
        # SDK only ships the official DeepSeek provider by default, so a
        # `local-openai` provider must be supplied through a Cordis patch.
        patch_file = Path(settings.harness_dsh_home).resolve() / "cordis.patch.yml"
        if not patch_file.exists():
            bundled_patch = Path(__file__).resolve().parents[2] / "data" / "deepseek-harness" / "cordis.patch.yml"
            if bundled_patch.exists():
                patch_file.write_text(bundled_patch.read_text(encoding="utf-8"), encoding="utf-8")
        self._runtime = runtime_class(
            provider=settings.llm_provider,
            model=settings.llm_model,
            # Pass the configured OpenAI-compatible gateway directly to Harness.
            # This keeps orchestration local while routing all generation through
            # the project's configured model endpoint.
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            max_tokens=settings.harness_max_tokens,
            cwd=str(Path(settings.harness_workspace).resolve()),
            dsh_home=str(Path(settings.harness_dsh_home).resolve()),
            profile=settings.harness_profile,
            patches=(str(patch_file),) if patch_file.exists() else (),
            env={
                "HOME": str(runtime_home),
                "XDG_CACHE_HOME": str(runtime_cache),
                # Harness requires a credential reference for custom providers;
                # local gateways commonly ignore the bearer value.
                "LOCAL_OPENAI_API_KEY": settings.llm_api_key or "local-no-key",
            },
            request_timeout_seconds=float(settings.model_timeout_seconds),
        )
        # Enter once during FastAPI lifespan; the SDK starts the native runtime lazily.
        enter = getattr(self._runtime, "__enter__", None)
        if enter:
            enter()

    def close(self) -> None:
        runtime, self._runtime = self._runtime, None
        if runtime is not None:
            exit_method = getattr(runtime, "__exit__", None)
            if exit_method:
                exit_method(None, None, None)

    def health(self) -> bool:
        try:
            self.start()
            return self._runtime is not None
        except (HarnessUnavailableError, OSError, RuntimeError):
            return False

    @staticmethod
    def _prompt(messages: list[dict[str, str]], task_type: str) -> str:
        sections = [
            "你正在处理企业知识中台的受控模型任务。不要调用终端、文件、浏览器或外部工具。",
            f"任务类型：{task_type}",
        ]
        labels = {"system": "系统要求", "user": "用户输入", "assistant": "历史回答"}
        for message in messages:
            role = labels.get(message.get("role", "user"), "输入")
            sections.append(f"## {role}\n{message.get('content', '')}")
        sections.append("仅返回最终内容，不要描述执行步骤，也不要输出隐藏思维过程。")
        return "\n\n".join(sections)

    def complete(self, messages: list[dict[str, str]], *, task_type: str = "chat") -> str:
        self.start()
        assert self._runtime is not None
        session_id = f"kh-{task_type}-{uuid.uuid4().hex}"
        prompt = self._prompt(messages, task_type)
        with self._lock:
            result = self._runtime.run(prompt, session_id=session_id)
        content = str(getattr(result, "final_response", "") or "").strip()
        if not content:
            reason = getattr(result, "finish_reason", "unknown")
            detail = ""
            for event in reversed(getattr(result, "events", []) or []):
                error = event.get("data", {}).get("reason", {}).get("error", {})
                if error.get("message"):
                    detail = f"：{error['message']}"
                    break
            raise HarnessUnavailableError(f"Harness 未返回内容，结束原因：{reason}{detail}")
        return content

    def stream(self, messages: list[dict[str, str]], *, task_type: str = "chat") -> Iterator[str]:
        # The public high-level SDK guarantees RunResult. Yield bounded chunks so the
        # existing SSE contract remains stable across Harness preview versions.
        content = self.complete(messages, task_type=task_type)
        size = max(1, settings.harness_stream_chunk_size)
        for offset in range(0, len(content), size):
            yield content[offset:offset + size]

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Embedding is deliberately isolated from chat. Harness currently publishes
        # an agent/model stream API, not an embedding SDK operation.
        return self._embedding.embed(texts)
