"""Optional Azure OpenAI embedding adapter (text-embedding-3-small).

Never required: used only when FEATURE_AZURE_OPENAI_EMBEDDINGS=true. Requests the configured
dimension so the pgvector column keeps its width. Tests use an httpx MockTransport; no live call is made.
A response whose vector count or width differs from the configured dimension is rejected.
"""

from __future__ import annotations

import httpx

API_VERSION = "2024-06-01"


class AzureOpenAIEmbedder:
    name = "azure-openai-text-embedding-3-small"

    def __init__(self, endpoint: str, api_key: str, deployment: str, dim: int, client: httpx.AsyncClient | None = None) -> None:
        if not endpoint or not api_key:
            raise ValueError("AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY are required for this adapter")
        self.endpoint = endpoint.rstrip("/")
        self.api_key = api_key
        self.deployment = deployment
        self.dim = dim
        self._client = client

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        url = f"{self.endpoint}/openai/deployments/{self.deployment}/embeddings?api-version={API_VERSION}"
        body = {"input": texts, "dimensions": self.dim}
        client = self._client or httpx.AsyncClient(timeout=20.0)
        try:
            response = await client.post(url, json=body, headers={"api-key": self.api_key})
            response.raise_for_status()
        finally:
            if self._client is None:
                await client.aclose()
        data = sorted(response.json()["data"], key=lambda d: d["index"])
        vectors = [d["embedding"] for d in data]
        if len(vectors) != len(texts) or any(len(v) != self.dim for v in vectors):
            raise ValueError(f"embedding response does not match the configured dimension {self.dim}")
        return vectors

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return await self._embed(texts)

    async def embed_query(self, text: str) -> list[float]:
        return (await self._embed([text]))[0]
