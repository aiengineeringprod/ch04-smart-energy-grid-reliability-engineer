"""Knowledge retrieval over pgvector (MCP group: knowledge). Retrieved text is untrusted data."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.embeddings.factory import get_embedder
from app.ingestion.pipeline import search_chunks
from app.llm.prompting import untrusted_block
from app.tools.registry import ToolContext, ToolSpec, register


class SearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    k: int = Field(default=3, ge=1, le=10)


class Hit(BaseModel):
    document_id: str
    source: str
    chunk_index: int
    score: float
    content_untrusted: str


class SearchOut(BaseModel):
    query: str
    hits: list[Hit]


async def _search_knowledge(ctx: ToolContext, inp: SearchIn) -> SearchOut:
    vector = await get_embedder(get_settings()).embed_query(inp.query)
    rows = await search_chunks(ctx.session, ctx.principal.tenant_id, vector, k=inp.k)
    return SearchOut(query=inp.query, hits=[
        Hit(document_id=c.document_id, source=c.source, chunk_index=c.chunk_index, score=score,
            content_untrusted=untrusted_block(c.content, source=f"{c.document_id}#{c.chunk_index}"))
        for c, score in rows])


search_knowledge = register(ToolSpec(
    name="search_knowledge",
    description="Semantic search over ingested engineering guides in pgvector. Read-only.",
    permission="knowledge:read", side_effect="read", idempotent=True, timeout_s=10.0,
    input_model=SearchIn, output_model=SearchOut, handler=_search_knowledge,
))
