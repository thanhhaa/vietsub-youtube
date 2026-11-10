"""Client giả cho ranh giới mạng — không test nào gọi OpenAI/YouTube thật."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from vietsub.llm import Message
from vietsub.models import Usage


@dataclass
class LLMCall:
    model: str
    messages: list[Message]
    schema: type[BaseModel]
    reasoning_effort: str
    cache_key: str | None = None

    @property
    def text(self) -> str:
        return "\n".join(m["content"] for m in self.messages)


Responder = Callable[[LLMCall], Any]


@dataclass
class FakeLLM:
    """`responder(call)` trả dict/BaseModel đúng schema, hoặc raise để giả lập lỗi."""

    responder: Responder
    usage: Usage = field(default_factory=lambda: Usage(tokens_in=100, tokens_cached=20, tokens_out=50))
    calls: list[LLMCall] = field(default_factory=list)

    def parse(
        self, *, model: str, messages: list[Message], schema: type[Any], reasoning_effort: str,
        cache_key: str | None = None,
    ) -> tuple[Any, Usage]:
        call = LLMCall(model, [dict(m) for m in messages], schema, reasoning_effort, cache_key)
        self.calls.append(call)
        result = self.responder(call)
        if not isinstance(result, BaseModel):
            result = schema.model_validate(result)
        return result, self.usage.model_copy()


class ExplodingClient:
    """Client bị gọi là lỗi test."""

    def __init__(self, name: str = "client") -> None:
        self.name = name
        self.calls = 0

    def __getattr__(self, item: str) -> Any:
        def boom(*args: Any, **kwargs: Any) -> Any:
            self.calls += 1
            raise AssertionError(f"{self.name}.{item} không được phép bị gọi")

        return boom
