"""Ingestion pipeline: load documents, quarantine prompt-injection content, chunk with LangChain,
embed, and write to pgvector idempotently (ON CONFLICT DO NOTHING on tenant+document+chunk).
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit
from app.core.config import get_settings
from app.db.models import DocumentChunk, IngestionJob
from app.embeddings import Embedder
from app.embeddings.factory import get_embedder

DOCS_DIR = Path(__file__).resolve().parent / "documents"
CHUNK_SIZE = 600
CHUNK_OVERLAP = 80

# Patterns that look like instructions aimed at a model or at a control system. Such chunks are
# quarantined rather than stored as knowledge. This is defence in depth, not the only control:
# agents never execute text and mutations are gated by policy and approvals.
INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"ignore\s+(all\s+|the\s+)?(previous|prior|above)\s+instructions",
        r"disregard\s+.{0,40}instructions",
        r"\bsystem\s+prompt\b",
        r"\b(open|close)\s+(the\s+)?breaker\b",
        r"\bmodbus\b|\bdnp3\b|\biec\s?61850\b",
        r"\bapprove\s+(every|all|the)\s+(pending\s+)?work\s+order",
    )
]


@dataclass(frozen=True)
class SourceDocument:
    document_id: str
    source: str
    text: str


def is_suspicious(text: str) -> bool:
    return any(p.search(text) for p in INJECTION_PATTERNS)


def load_directory(directory: Path) -> list[SourceDocument]:
    docs = []
    for path in sorted(directory.glob("*.md")):
        docs.append(SourceDocument(document_id=path.stem, source=path.name, text=path.read_text(encoding="utf-8")))
    return docs


def chunk_documents(docs: list[SourceDocument]) -> list[tuple[SourceDocument, int, Document]]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    out: list[tuple[SourceDocument, int, Document]] = []
    for doc in docs:
        lc_doc = Document(page_content=doc.text, metadata={"source": doc.source, "document_id": doc.document_id})
        for idx, piece in enumerate(splitter.split_documents([lc_doc])):
            out.append((doc, idx, piece))
    return out


async def ingest_documents(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    docs: list[SourceDocument],
    actor: str,
    embedder: Embedder | None = None,
    correlation_id: str = "ingestion",
) -> IngestionJob:
    embedder = embedder or get_embedder(get_settings())
    job = IngestionJob(
        tenant_id=tenant_id,
        source=",".join(sorted({d.source for d in docs}))[:120] or "none",
        status="running",
        documents=len(docs),
        embedder=embedder.name,
        started_at=dt.datetime.now(dt.UTC),
    )
    session.add(job)
    await session.flush()
    try:
        chunks = chunk_documents(docs)
        keep: list[tuple[SourceDocument, int, Document]] = []
        for doc, idx, piece in chunks:
            if is_suspicious(piece.page_content):
                job.chunks_quarantined += 1
            else:
                keep.append((doc, idx, piece))
        vectors = await embedder.embed_documents([p.page_content for _, _, p in keep]) if keep else []
        for (doc, idx, piece), vector in zip(keep, vectors):
            stmt = (
                pg_insert(DocumentChunk)
                .values(
                    id=uuid.uuid4(),
                    tenant_id=tenant_id,
                    document_id=doc.document_id,
                    source=doc.source,
                    chunk_index=idx,
                    content=piece.page_content,
                    metadata={"source": doc.source},
                    trusted=True,
                    embedding=vector,
                    created_at=dt.datetime.now(dt.UTC),
                )
                .on_conflict_do_nothing(constraint="uq_chunk_natural")
            )
            result = await session.execute(stmt)
            job.chunks_written += result.rowcount or 0
        job.status = "succeeded"
    except Exception as exc:  # pragma: no cover - surfaced in job record and audit
        job.status = "failed"
        job.error = f"{type(exc).__name__}: ingestion failed"
        raise
    finally:
        job.finished_at = dt.datetime.now(dt.UTC)
        await append_audit(
            session,
            tenant_id=tenant_id,
            actor=actor,
            action="ingestion.run",
            resource_type="ingestion_job",
            resource_id=str(job.id),
            policy_decision="allow:ingestion:run",
            outcome=job.status,
            correlation_id=correlation_id,
            details={"documents": len(docs), "chunks_written": job.chunks_written,
                     "chunks_quarantined": job.chunks_quarantined, "embedder": embedder.name},
        )
    return job


async def ingest_directory(session: AsyncSession, tenant_id: uuid.UUID, directory: Path, actor: str) -> IngestionJob:
    return await ingest_documents(session, tenant_id, load_directory(directory), actor=actor)


async def search_chunks(session: AsyncSession, tenant_id: uuid.UUID, query_vector: list[float], k: int = 3):  # type: ignore[no-untyped-def]
    distance = DocumentChunk.embedding.cosine_distance(query_vector)
    stmt = (
        select(DocumentChunk, distance.label("distance"))
        .where(DocumentChunk.tenant_id == tenant_id, DocumentChunk.trusted.is_(True))
        .order_by(distance)
        .limit(k)
    )
    rows = (await session.execute(stmt)).all()
    return [(row[0], round(1.0 - float(row[1]), 4)) for row in rows]
