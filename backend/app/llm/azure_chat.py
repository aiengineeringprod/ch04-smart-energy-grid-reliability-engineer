"""Azure OpenAI chat adapter behind the provider-neutral LLMClient interface.

Used only when FEATURE_AZURE_OPENAI_CHAT=true. The system prompt constrains the model to summarising the
structured facts it is given. Its output is narrative text only; it cannot authorise an action.
Tests use an httpx MockTransport; no live call is made.
"""

from __future__ import annotations

import httpx

API_VERSION = "2024-06-01"


class AzureOpenAIChat:
    name = "azure-openai-chat"

    def __init__(self, endpoint: str, api_key: str, deployment: str, client: httpx.AsyncClient | None = None) -> None:
        if not endpoint or not api_key:
            raise ValueError("AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY are required for this adapter")
        self.endpoint = endpoint.rstrip("/")
        self.api_key = api_key
        self.deployment = deployment
        self._client = client

    async def complete(self, *, system: str, user: str) -> str:
        url = f"{self.endpoint}/openai/deployments/{self.deployment}/chat/completions?api-version={API_VERSION}"
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": 300,
        }
        client = self._client or httpx.AsyncClient(timeout=20.0)
        try:
            response = await client.post(url, json=body, headers={"api-key": self.api_key})
            response.raise_for_status()
        finally:
            if self._client is None:
                await client.aclose()
        return str(response.json()["choices"][0]["message"]["content"]).strip()
