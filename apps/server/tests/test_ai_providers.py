import httpx
import pytest

from github_weekly.modules.settings.providers import HTTPProvider, ProviderConfig, ProviderError


@pytest.mark.parametrize(
    "kind,url,response",
    [
        (
            "deepseek",
            "https://api.deepseek.com/chat/completions",
            {"choices": [{"message": {"content": "OK"}}]},
        ),
        ("ollama", "http://localhost:11434/api/chat", {"message": {"content": "OK"}}),
    ],
)
async def test_generate(monkeypatch, kind, url, response):
    provider = HTTPProvider(
        ProviderConfig(
            kind, url.rsplit("/", 2)[0] if kind == "deepseek" else "http://localhost:11434", "test"
        )
    )

    def handler(request):
        assert str(request.url) == url
        return httpx.Response(200, json=response)

    monkeypatch.setattr(
        provider, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    assert await provider.generate([{"role": "user", "content": "hello"}]) == "OK"


@pytest.mark.parametrize(
    "kind,response",
    [
        ("ollama", {"done": True, "done_reason": "length", "message": {"content": "项目用于"}}),
        (
            "openai_compatible",
            {"choices": [{"finish_reason": "length", "message": {"content": "项目用于"}}]},
        ),
    ],
)
async def test_reject_truncated_content(monkeypatch, kind, response):
    provider = HTTPProvider(ProviderConfig(kind, "http://localhost", "test"))
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=response))
    monkeypatch.setattr(provider, "_client", lambda: httpx.AsyncClient(transport=transport))
    with pytest.raises(ProviderError) as exc:
        await provider.generate([{"role": "user", "content": "生成介绍"}])
    assert exc.value.code == "INCOMPLETE_RESPONSE"


async def test_error_does_not_expose_upstream_secret(monkeypatch):
    provider = HTTPProvider(
        ProviderConfig("deepseek", "https://api.deepseek.com", "test", "secret-value")
    )
    monkeypatch.setattr(
        provider,
        "_client",
        lambda: httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(401, text="secret-value"))
        ),
    )
    with pytest.raises(ProviderError) as exc:
        await provider.test_connection()
    assert exc.value.code == "CREDENTIAL_REQUIRED"
    assert "secret-value" not in str(exc.value)
    assert "secret-value" not in repr(provider.config)


@pytest.mark.parametrize(
    "kind,body",
    [
        ("ollama", '{"message":{"content":"片段"},"done":true,"done_reason":"length"}'),
        (
            "deepseek",
            'data: {"choices":[{"delta":{"content":"片段"},"finish_reason":"length"}]}\n\n'
            "data: [DONE]",
        ),
    ],
)
async def test_stream_truncated_after_partial_output(monkeypatch, kind, body):
    provider = HTTPProvider(ProviderConfig(kind, "http://localhost", "test"))
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
    monkeypatch.setattr(provider, "_client", lambda: httpx.AsyncClient(transport=transport))
    stream = provider.stream([{"role": "user", "content": "如何安装？"}])
    assert await anext(stream) == "片段"
    with pytest.raises(ProviderError) as exc:
        await anext(stream)
    assert exc.value.code == "INCOMPLETE_RESPONSE"


@pytest.mark.parametrize("kind", ["deepseek", "ollama"])
@pytest.mark.parametrize("response", [[], None, {"error": "private upstream detail"}])
async def test_generate_rejects_invalid_response(monkeypatch, kind, response):
    provider = HTTPProvider(ProviderConfig(kind, "http://localhost", "test"))
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=response))
    monkeypatch.setattr(provider, "_client", lambda: httpx.AsyncClient(transport=transport))
    with pytest.raises(ProviderError) as exc:
        await provider.generate([{"role": "user", "content": "hello"}])
    assert exc.value.code == "UPSTREAM_UNAVAILABLE"
    assert "private upstream detail" not in str(exc.value)


@pytest.mark.parametrize("kind,body", [("ollama", "[]"), ("deepseek", "data: []\n\n")])
async def test_stream_rejects_non_object_response(monkeypatch, kind, body):
    provider = HTTPProvider(ProviderConfig(kind, "http://localhost", "test"))
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
    monkeypatch.setattr(provider, "_client", lambda: httpx.AsyncClient(transport=transport))
    with pytest.raises(ProviderError) as exc:
        await anext(provider.stream([{"role": "user", "content": "hello"}]))
    assert exc.value.code == "UPSTREAM_UNAVAILABLE"


@pytest.mark.parametrize(
    "kind,body,success",
    [
        ("deepseek", 'data: {"choices":[{"delta":{"content":"OK"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n', True),
        ("deepseek", 'data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n', False),
        ("ollama", '{"message":{"content":"OK"},"done":false}\n{"done":true,"done_reason":"stop"}\n', True),
        ("ollama", '{"message":{"content":"OK"},"done":false}\n', False),
    ],
)
async def test_stream_protocol_completion(monkeypatch, kind, body, success):
    provider = HTTPProvider(ProviderConfig(kind, "http://localhost", "test"))
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
    monkeypatch.setattr(provider, "_client", lambda: httpx.AsyncClient(transport=transport))
    stream = provider.stream([{"role": "user", "content": "hello"}])
    assert await anext(stream) == "OK"
    if success:
        with pytest.raises(StopAsyncIteration):
            await anext(stream)
    else:
        with pytest.raises(ProviderError):
            await anext(stream)
