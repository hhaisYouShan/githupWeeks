"""AI provider transport; credentials are supplied by the caller, never persisted here."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol, TypedDict

import httpx


class ChatMessage(TypedDict):
    role: str
    content: str


class ProviderError(Exception):
    """Safe error without upstream response bodies or credentials."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class AIProvider(Protocol):
    async def generate(self, messages: Sequence[ChatMessage]) -> str: ...
    def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[str]: ...
    async def test_connection(self) -> None: ...


@dataclass(frozen=True)
class ProviderConfig:
    provider: Literal["deepseek", "ollama", "openai_compatible"]
    base_url: str
    model_name: str
    api_key: str | None = field(default=None, repr=False)
    timeout: float = 30.0
    parameters: dict[str, int | float] = field(default_factory=dict)


class HTTPProvider:
    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def _client(self) -> httpx.AsyncClient:
        headers = {}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return httpx.AsyncClient(
            headers=headers, timeout=self.config.timeout, follow_redirects=False
        )

    def _url(self) -> str:
        base = self.config.base_url.rstrip("/")
        if self.config.provider == "ollama":
            return base + ("/chat" if base.endswith("/api") else "/api/chat")
        return base + "/chat/completions"

    def _payload(self, messages: Sequence[ChatMessage], stream: bool) -> dict[str, object]:
        result: dict[str, object] = {
            "model": self.config.model_name,
            "messages": list(messages),
            "stream": stream,
        }
        allowed = (
            {"temperature", "top_p", "num_ctx", "num_predict"}
            if self.config.provider == "ollama"
            else {"temperature", "top_p", "max_tokens"}
        )
        options = {k: v for k, v in self.config.parameters.items() if k in allowed}
        if self.config.provider == "ollama":
            result["options"] = options
        else:
            result.update(options)
        return result

    @staticmethod
    def _check(response: httpx.Response) -> None:
        if response.is_success:
            return
        if response.status_code in (401, 403):
            raise ProviderError("CREDENTIAL_REQUIRED", "模型凭证验证失败")
        if response.status_code == 429:
            raise ProviderError("RATE_LIMITED", "模型服务限流")
        raise ProviderError("UPSTREAM_UNAVAILABLE", "模型服务请求失败")

    async def generate(self, messages: Sequence[ChatMessage]) -> str:
        try:
            async with asyncio.timeout(self.config.timeout), self._client() as client:
                response = await client.post(self._url(), json=self._payload(messages, False))
                self._check(response)
                data = response.json()
                if not isinstance(data, dict) or data.get("error"):
                    raise ValueError()
                if self.config.provider == "ollama":
                    if data.get("done") is False or data.get("done_reason", "stop") != "stop":
                        raise ProviderError("INCOMPLETE_RESPONSE", "模型输出未完成")
                    result = data["message"]["content"]
                else:
                    choice = data["choices"][0]
                    if (
                        not isinstance(choice, dict)
                        or choice.get("finish_reason", "stop") != "stop"
                    ):
                        raise ProviderError("INCOMPLETE_RESPONSE", "模型输出未完成")
                    result = choice["message"]["content"]
                if not isinstance(result, str):
                    raise ValueError()
                if not result.strip():
                    raise ProviderError("INCOMPLETE_RESPONSE", "模型输出为空")
                return result
        except (httpx.TimeoutException, TimeoutError):
            raise ProviderError("UPSTREAM_UNAVAILABLE", "模型请求超时") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError("UPSTREAM_UNAVAILABLE", "模型响应异常") from None

    async def stream(self, messages: Sequence[ChatMessage]) -> AsyncIterator[str]:
        import json

        try:
            # 仅限制首个响应和相邻片段间隔，持续有输出时不因总时长中断。
            async with self._client() as client:
                async with client.stream(
                    "POST", self._url(), json=self._payload(messages, True)
                ) as response:
                    self._check(response)
                    finished = False
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        if self.config.provider == "ollama":
                            data = json.loads(line)
                            if not isinstance(data, dict) or data.get("error"):
                                raise ValueError()
                            content = data.get("message", {}).get("content", "")
                            if not isinstance(content, str):
                                raise ValueError()
                            if content:
                                yield content
                            if data.get("done"):
                                if data.get("done_reason", "stop") != "stop":
                                    raise ProviderError("INCOMPLETE_RESPONSE", "模型输出未完成")
                                return
                        elif line.startswith("data:"):
                            payload = line[5:].strip()
                            if payload == "[DONE]":
                                if not finished:
                                    raise ProviderError("INCOMPLETE_RESPONSE", "模型输出未完成")
                                return
                            data = json.loads(payload)
                            if not isinstance(data, dict) or data.get("error"):
                                raise ValueError()
                            choices = data.get("choices", [])
                            if choices:
                                content = choices[0].get("delta", {}).get("content")
                                if content is not None and not isinstance(content, str):
                                    raise ValueError()
                                if content:
                                    yield content
                                if choices[0].get("finish_reason") == "stop":
                                    finished = True
                                if choices[0].get("finish_reason") not in (None, "stop"):
                                    raise ProviderError("INCOMPLETE_RESPONSE", "模型输出未完成")
                    raise ProviderError("UPSTREAM_UNAVAILABLE", "模型流意外中断")
        except (httpx.TimeoutException, TimeoutError):
            raise ProviderError("UPSTREAM_UNAVAILABLE", "模型请求超时") from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError("UPSTREAM_UNAVAILABLE", "模型响应异常") from None

    async def test_connection(self) -> None:
        await self.generate([{"role": "user", "content": "Reply OK."}])


def create_provider(config: ProviderConfig) -> AIProvider:
    return HTTPProvider(config)
