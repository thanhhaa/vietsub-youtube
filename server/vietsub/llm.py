"""Ranh giới gọi mô hình ngôn ngữ — điểm duy nhất test cần mock.

Mọi lần gọi đi qua `LLMClient.parse`, trả kết quả đã parse theo pydantic schema
(Structured Outputs, strict) kèm `Usage` để cộng chi phí.
"""

from __future__ import annotations

from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from vietsub.models import Usage

T = TypeVar("T", bound=BaseModel)

Message = dict[str, str]


class LLMError(RuntimeError):
    """Mô hình không trả kết quả parse được; `usage` là token đã tốn cho lần gọi đó."""

    def __init__(self, message: str, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.usage = usage or Usage()


class LLMClient(Protocol):
    def parse(
        self,
        *,
        model: str,
        messages: list[Message],
        schema: type[T],
        reasoning_effort: str,
        cache_key: str | None = None,
    ) -> tuple[T, Usage]: ...


def usage_from_response(usage: Any) -> Usage:
    if usage is None:
        return Usage()
    details = getattr(usage, "input_tokens_details", None)
    return Usage(
        tokens_in=int(getattr(usage, "input_tokens", 0) or 0),
        tokens_cached=int(getattr(details, "cached_tokens", 0) or 0),
        tokens_out=int(getattr(usage, "output_tokens", 0) or 0),
    )


def openai_error_message(exc: BaseException) -> str | None:
    """Lỗi của SDK OpenAI trong job → câu tiếng Việt nêu việc cần làm (fix-job-failure-handling D167).

    Loại khác → `None`, người gọi giữ chữ gốc. Câu cố định nên không lẫn phần key mà OpenAI in trong lỗi 401.
    """
    import openai

    from vietsub.lookup import classify_error

    if isinstance(exc, openai.AuthenticationError):
        return ("OpenAI từ chối key (key sai, hết hạn hoặc đã bị thu hồi). Tạo key mới rồi nhập ở tab \"Dịch vụ AI\" trong "
                "popup, hoặc sửa OPENAI_API_KEY trong server/.env và khởi động lại server. Sau đó chạy lại: phần đã xong "
                "được dùng tiếp.")
    code = classify_error(exc)
    if code == "quota":
        return "Tài khoản OpenAI hết credit hoặc vượt hạn mức chi tiêu. Nạp thêm hoặc nâng hạn mức rồi chạy lại."
    if code == "rate_limit":
        return "OpenAI đang giới hạn tốc độ. Chờ vài phút rồi chạy lại."
    if code == "timeout":
        return "Không kết nối được OpenAI hoặc OpenAI không trả lời kịp. Kiểm tra mạng rồi chạy lại."
    return None


class OpenAILLM:
    """Cài đặt thật dùng Responses API của SDK `openai` (design D8)."""

    def __init__(self, api_key: str, *, timeout: float | None = None, max_retries: int | None = None) -> None:
        from openai import DefaultHttpxClient, OpenAI

        # SDK mặc định đi theo chuyển hướng; request có key và nội dung video chỉ được tới đúng dịch vụ
        options: dict[str, Any] = {"http_client": DefaultHttpxClient(follow_redirects=False)}
        if timeout is not None:
            options["timeout"] = timeout
        if max_retries is not None:
            options["max_retries"] = max_retries
        self._client = OpenAI(api_key=api_key, **options)

    def parse(
        self,
        *,
        model: str,
        messages: list[Message],
        schema: type[T],
        reasoning_effort: str,
        cache_key: str | None = None,
    ) -> tuple[T, Usage]:
        extra: dict[str, Any] = {"prompt_cache_key": cache_key} if cache_key else {}
        response = self._client.responses.parse(
            model=model,
            input=messages,  # type: ignore[arg-type]
            text_format=schema,
            reasoning={"effort": reasoning_effort},  # type: ignore[typeddict-item]
            **extra,
        )
        parsed = response.output_parsed
        usage = usage_from_response(response.usage)
        if parsed is None:
            raise LLMError("Mô hình không trả về kết quả đúng schema.", usage)
        return parsed, usage
