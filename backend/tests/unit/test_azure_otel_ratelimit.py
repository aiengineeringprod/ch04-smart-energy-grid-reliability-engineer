"""Flag-gated adapters with mock transports (no live Azure call), OTLP wiring with an in-memory exporter,
and the rate-limit fallback path."""

from __future__ import annotations

import json

import httpx
import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.core import middleware, ratelimit
from app.core.config import Settings
from app.core.features import load_features
from app.core.telemetry import build_tracer_provider
from app.embeddings.azure_openai import AzureOpenAIEmbedder
from app.embeddings.factory import embedding_provider, get_embedder
from app.embeddings.hashing import HashingEmbedder
from app.llm.azure_chat import AzureOpenAIChat
from app.llm.client import FakeLLMClient, get_llm

pytestmark = pytest.mark.unit

ENDPOINT = "https://aoai.test.internal"
AZURE_SETTINGS = Settings(azure_openai_endpoint=ENDPOINT, azure_openai_api_key="key-test-123", embedding_dim=16)


def _features(**env):  # type: ignore[no-untyped-def]
    return load_features({f"FEATURE_{k}": v for k, v in env.items()})


# ---- embeddings -----------------------------------------------------------

async def test_azure_embedder_posts_to_deployment_with_dimensions_and_sorts_by_index():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("api-key")
        seen["body"] = json.loads(request.content)
        data = [{"index": 1, "embedding": [0.0] * 16}, {"index": 0, "embedding": [1.0] + [0.0] * 15}]
        return httpx.Response(200, json={"data": data})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    embedder = AzureOpenAIEmbedder(ENDPOINT, "key-test-123", "text-embedding-3-small", 16, client=client)
    vectors = await embedder.embed_documents(["a", "b"])
    assert seen["url"].startswith(f"{ENDPOINT}/openai/deployments/text-embedding-3-small/embeddings?api-version=")
    assert seen["key"] == "key-test-123"
    assert seen["body"] == {"input": ["a", "b"], "dimensions": 16}
    assert vectors[0][0] == 1.0


async def test_azure_embedder_rejects_a_vector_of_the_wrong_width():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.1] * 8}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    embedder = AzureOpenAIEmbedder(ENDPOINT, "k", "dep", 16, client=client)
    with pytest.raises(ValueError, match="configured dimension"):
        await embedder.embed_query("x")


def test_embedder_selection_follows_the_flag():
    assert embedding_provider(_features()) == "hashing"
    assert isinstance(get_embedder(AZURE_SETTINGS, _features()), HashingEmbedder)
    azure = get_embedder(AZURE_SETTINGS, _features(AZURE_OPENAI_EMBEDDINGS="true"))
    assert isinstance(azure, AzureOpenAIEmbedder)
    assert embedding_provider(_features(AZURE_OPENAI_EMBEDDINGS="true")) == "azure_openai"


# ---- chat -----------------------------------------------------------------

async def test_azure_chat_returns_message_content_and_sends_system_and_user_roles():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": " Summary. "}}]})

    chat = AzureOpenAIChat(ENDPOINT, "key-test-123", "gpt-4o-mini",
                           client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    text = await chat.complete(system="Summarise structured facts only.", user="FACT: rank 1 x")
    assert text == "Summary."
    roles = [m["role"] for m in seen["body"]["messages"]]
    assert roles == ["system", "user"] and seen["body"]["temperature"] == 0


def test_llm_selection_follows_the_flag(monkeypatch):
    import app.llm.client as llm_client

    monkeypatch.setattr(llm_client, "get_settings", lambda: AZURE_SETTINGS)
    assert isinstance(get_llm(_features()), FakeLLMClient)
    assert get_llm(_features(AZURE_OPENAI_CHAT="true")).name == "azure-openai-chat"


# ---- OpenTelemetry --------------------------------------------------------

def test_otel_flag_on_exports_spans_to_the_configured_exporter():
    exporter = InMemorySpanExporter()
    provider = build_tracer_provider(
        Settings(otel_exporter_otlp_endpoint="http://otel.test:4318/v1/traces"),
        _features(OTEL_EXPORTER="true"), otlp_exporter=exporter,
    )
    with provider.get_tracer("smart-energy-grid").start_as_current_span("workflow.node") as span:
        span.set_attribute("agent_name", "quality")
    provider.force_flush()
    names = [s.name for s in exporter.get_finished_spans()]
    assert names == ["workflow.node"]


def test_otel_flag_off_adds_no_exporter():
    exporter = InMemorySpanExporter()
    provider: TracerProvider = build_tracer_provider(Settings(), _features(), extra_processors=[SimpleSpanProcessor(exporter)])
    with provider.get_tracer("smart-energy-grid").start_as_current_span("local"):
        pass
    provider.force_flush()
    assert [s.name for s in exporter.get_finished_spans()] == ["local"]


# ---- rate limit -----------------------------------------------------------

async def test_shared_limit_outage_falls_back_to_in_process_window(monkeypatch):
    class Broken:
        async def check(self, key, limit, now=None):  # type: ignore[no-untyped-def]
            raise ConnectionError("redis down")

    settings = Settings(redis_url="redis://unused:6379/0", rate_limit_per_minute=2)
    monkeypatch.setattr(middleware, "get_features", lambda: _features(SHARED_RATE_LIMIT="true"))
    monkeypatch.setattr(middleware, "shared_limiter", lambda url: Broken())
    middleware.reset_rate_limits()
    assert await middleware._limit("tok:fallback", settings) is None
    assert await middleware._limit("tok:fallback", settings) is None
    assert await middleware._limit("tok:fallback", settings) is not None
    middleware.reset_rate_limits()


def test_redis_limiter_script_is_the_sliding_window_definition():
    assert "ZREMRANGEBYSCORE" in ratelimit.SLIDING_WINDOW_LUA and "ZCARD" in ratelimit.SLIDING_WINDOW_LUA
