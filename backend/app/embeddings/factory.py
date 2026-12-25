"""Select the embedder from feature flags. Hashing is the default; Azure OpenAI needs FEATURE_AZURE_OPENAI_EMBEDDINGS."""

from __future__ import annotations

from app.core.config import Settings
from app.core.features import Features, get_features
from app.embeddings.azure_openai import AzureOpenAIEmbedder
from app.embeddings.hashing import HashingEmbedder


def embedding_provider(features: Features | None = None) -> str:
    features = features or get_features()
    return "azure_openai" if features.azure_openai_embeddings else "hashing"


def get_embedder(settings: Settings, features: Features | None = None):  # type: ignore[no-untyped-def]
    features = features or get_features()
    if features.azure_openai_embeddings:
        return AzureOpenAIEmbedder(
            endpoint=settings.azure_openai_endpoint or "",
            api_key=settings.azure_openai_api_key or "",
            deployment=settings.azure_openai_embedding_deployment,
            dim=settings.embedding_dim,
        )
    return HashingEmbedder(dim=settings.embedding_dim)
