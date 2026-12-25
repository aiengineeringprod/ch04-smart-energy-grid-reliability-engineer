"""Document ingestion (LangChain splitter -> embeddings -> pgvector) and knowledge search."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import (
    COMMON_ERRORS,
    PagingDep,
    PrincipalDep,
    SessionDep,
    correlation_id,
)
from app.core.config import get_settings
from app.core.guard import authorize
from app.db.models import IngestionJob
from app.domain.schemas import IngestionJobOut, KnowledgeHit, Page
from app.embeddings.factory import get_embedder
from app.ingestion.pipeline import (
    DOCS_DIR,
    SourceDocument,
    ingest_directory,
    ingest_documents,
    search_chunks,
)
from app.llm.prompting import untrusted_block

router = APIRouter(tags=["Ingestion and knowledge"])


class DocumentIn(BaseModel):
    document_id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9._-]+$")
    source: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=200_000)


class IngestionRequest(BaseModel):
    documents: list[DocumentIn] = Field(default_factory=list, max_length=100,
                                        description="Empty list ingests the bundled engineering guides")


def _job(j: IngestionJob) -> IngestionJobOut:
    return IngestionJobOut(id=j.id, source=j.source, status=j.status, documents=j.documents,
                           chunks_written=j.chunks_written, chunks_quarantined=j.chunks_quarantined,
                           embedder=j.embedder, error=j.error, started_at=j.started_at, finished_at=j.finished_at)


@router.post("/v1/ingestion/jobs", response_model=IngestionJobOut, status_code=201,
             summary="Run the ingestion pipeline (bundled guides or posted documents)",
             description="Chunks with LangChain's RecursiveCharacterTextSplitter, quarantines chunks that look like "
                         "instructions aimed at models or control systems, embeds the rest and writes to pgvector "
                         "idempotently.",
             responses=COMMON_ERRORS)
async def run_ingestion(body: IngestionRequest, session: SessionDep, principal: PrincipalDep) -> IngestionJobOut:
    await authorize(session, principal, "ingestion:run", correlation_id=correlation_id(),
                    resource_type="ingestion_job", resource_id="new")
    if body.documents:
        docs = [SourceDocument(document_id=d.document_id, source=d.source, text=d.text) for d in body.documents]
        job = await ingest_documents(session, principal.tenant_id, docs, actor=principal.subject,
                                     correlation_id=correlation_id())
    else:
        job = await ingest_directory(session, principal.tenant_id, DOCS_DIR, actor=principal.subject)
    await session.commit()
    return _job(job)


@router.get("/v1/ingestion/jobs", response_model=Page[IngestionJobOut], summary="List ingestion jobs (paged)", responses=COMMON_ERRORS)
async def list_jobs(session: SessionDep, principal: PrincipalDep, paging: PagingDep) -> Page[IngestionJobOut]:
    await authorize(session, principal, "ingestion:read", correlation_id=correlation_id(),
                    resource_type="ingestion_job", resource_id="*")
    base = select(IngestionJob).where(IngestionJob.tenant_id == principal.tenant_id)
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await session.scalars(base.order_by(IngestionJob.started_at.desc()).limit(paging.limit).offset(paging.offset))).all()
    return Page[IngestionJobOut](items=[_job(j) for j in rows], total=int(total), limit=paging.limit, offset=paging.offset)


@router.get("/v1/knowledge/search", response_model=list[KnowledgeHit], summary="Semantic search over trusted guides (pgvector)", responses=COMMON_ERRORS)
async def search(session: SessionDep, principal: PrincipalDep,
                 q: Annotated[str, Query(min_length=3, max_length=500)],
                 k: Annotated[int, Query(ge=1, le=10)] = 3) -> list[KnowledgeHit]:
    await authorize(session, principal, "knowledge:read", correlation_id=correlation_id(),
                    resource_type="knowledge", resource_id="search")
    vector = await get_embedder(get_settings()).embed_query(q)
    rows = await search_chunks(session, principal.tenant_id, vector, k=k)
    return [KnowledgeHit(document_id=c.document_id, source=c.source, chunk_index=c.chunk_index, content=c.content,
                         score=score, trusted=c.trusted,
                         delimited_content=untrusted_block(c.content, source=f"{c.document_id}#{c.chunk_index}"))
            for c, score in rows]


_ = uuid  # keep import explicit for OpenAPI type resolution
