from collections.abc import Iterator
from typing import Protocol


class ModelRuntime(Protocol):
    """Provider-neutral contract consumed by knowledge and ingestion services."""

    name: str

    def start(self) -> None: ...

    def close(self) -> None: ...

    def health(self) -> bool: ...

    def complete(self, messages: list[dict[str, str]], *, task_type: str = "chat") -> str: ...

    def stream(self, messages: list[dict[str, str]], *, task_type: str = "chat") -> Iterator[str]: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...
