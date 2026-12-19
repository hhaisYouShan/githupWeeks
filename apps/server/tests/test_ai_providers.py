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
