"""HealthBridge AI - Document ingestion and RAG pipeline."""

import asyncio
import json
import os
from typing import List, Optional, Dict, Any

import chromadb
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Policy


class ChromaCollectionManager:
    """Manage ChromaDB collections for policy documents."""

    def __init__(self):
        self.client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)
        self._embedding_model = None

    @property
    def embedding_model(self):
        """Lazy-load the embedding model (heavy download on first use)."""
        if self._embedding_model is None:
            from sentence_transformers import SentenceTransformer
            self._embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
        return self._embedding_model

    def _get_or_create_collection(self, name: str):
        """Get or create a ChromaDB collection (sync)."""
        try:
            return self.client.get_collection(name=name)
        except Exception:
            return self.client.create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"}
            )

    async def get_or_create_collection(self, name: str):
        """Get or create a ChromaDB collection (async wrapper)."""
        return await asyncio.to_thread(self._get_or_create_collection, name)

    async def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
    ):
        """Add documents to a ChromaDB collection."""

        def _add():
            collection = self._get_or_create_collection(collection_name)
            embeddings = self.embedding_model.encode(documents).tolist()
            collection.add(
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
                ids=ids,
            )

        await asyncio.to_thread(_add)
        return len(ids)

    async def search(
        self,
        collection_name: str,
        query: str,
        n_results: int = 5,
    ) -> Dict[str, Any]:
        """Search for similar documents."""

        def _query():
            collection = self._get_or_create_collection(collection_name)
            query_embedding = self.embedding_model.encode([query])[0].tolist()
            return collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
            )

        return await asyncio.to_thread(_query)


# Singleton (lazy - model loads on first use)
chroma_manager = ChromaCollectionManager()


def _chunk_text(
    text: str,
    chunk_size: int = 500,
) -> List[Dict[str, Any]]:
    """Split policy text into chunks with metadata.

    Returns a list of {"content": str, "section": int, "index": int}.
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    chunks: List[Dict[str, Any]] = []
    current_index = 0

    for para_idx, paragraph in enumerate(paragraphs):
        sentences = paragraph.split(". ")
        current_chunk = ""

        for sentence in sentences:
            if len(current_chunk) + len(sentence) > chunk_size and current_chunk:
                chunks.append({
                    "content": current_chunk.strip(),
                    "section": para_idx,
                    "index": current_index,
                })
                current_index += 1
                current_chunk = sentence + ". "
            else:
                current_chunk += sentence + ". "

        if current_chunk.strip():
            chunks.append({
                "content": current_chunk.strip(),
                "section": para_idx,
                "index": current_index,
            })
            current_index += 1

    return chunks


async def ingest_policy(
    db_session: AsyncSession,
    policy_id: int,
) -> Dict[str, Any]:
    """Ingest a policy document into the RAG pipeline.

    This chunks the policy text, generates embeddings, and stores them
    in ChromaDB for later retrieval.
    """
    # Get policy from DB
    result = await db_session.execute(
        select(Policy).where(Policy.id == policy_id)
    )
    policy = result.scalar_one_or_none()

    if not policy:
        raise ValueError(f"Policy {policy_id} not found")

    # Check if already ingested
    if policy.embedding and isinstance(policy.embedding, dict) \
            and policy.embedding.get("status") == "ingested":
        return {
            "status": "already_ingested",
            "policy_id": policy_id,
            "total_chunks": policy.embedding.get("chunks", 0),
        }

    text = policy.content or ""
    if not text.strip():
        return {"status": "empty_content", "policy_id": policy_id, "total_chunks": 0}

    # Chunk the text
    chunks = _chunk_text(text)

    if chunks:
        documents = [c["content"] for c in chunks]
        metadatas = [
            {
                "policy_id": policy_id,
                "policy_name": policy.name,
                "chunk_index": c["index"],
                "source_section": f"section_{c['section']}",
                "source_type": "policy",
            }
            for c in chunks
        ]
        ids = [f"chunk_{policy_id}_{c['index']}" for c in chunks]

        await chroma_manager.add_documents(
            collection_name="healthbridge_policies",
            documents=documents,
            metadatas=metadatas,
            ids=ids,
        )

        # Update policy embedding marker
        policy.embedding = {"status": "ingested", "chunks": len(chunks)}
        await db_session.commit()

    return {
        "status": "ingested",
        "policy_id": policy_id,
        "total_chunks": len(chunks),
        "chunk_count": len(chunks),
    }


async def search_policy_clauses(
    query: str,
    n_results: int = 5,
    policy_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Search for relevant policy clauses using RAG.

    Returns chunks with content and metadata, sorted by relevance.
    """
    results = await chroma_manager.search(
        collection_name="healthbridge_policies",
        query=query,
        n_results=n_results,
    )

    # Format results
    formatted = []
    ids = results.get("ids") or []
    if ids and ids[0]:
        documents = (results.get("documents") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]

        for i in range(len(ids[0])):
            distance = distances[i] if i < len(distances) else 1.0
            formatted.append({
                "id": ids[0][i],
                "content": documents[i] if i < len(documents) else "",
                "metadata": metadatas[i] if i < len(metadatas) else {},
                "score": 1.0 - float(distance),
            })

    # Optionally filter by policy
    if policy_id is not None:
        formatted = [
            f for f in formatted
            if f.get("metadata", {}).get("policy_id") == policy_id
        ]

    return formatted


async def get_source_grounded_answer(
    question: str,
    n_context_chunks: int = 3,
) -> Dict[str, Any]:
    """Get a citation-grounded answer to a question about policies.

    This retrieves relevant policy chunks and formats them for LLM prompting.
    If no embeddings exist yet (e.g., sentence-transformers model unavailable),
    returns an empty context so the workflow can degrade gracefully.
    """
    try:
        chunks = await search_policy_clauses(
            query=question,
            n_results=n_context_chunks,
        )
    except Exception:
        # RAG backend unavailable - degrade gracefully
        chunks = []

    # Build context string with citations
    context_parts = []
    citations = []

    for i, chunk in enumerate(chunks):
        citation_marker = f"[Policy Clause {i+1}]"
        citations.append(citation_marker)
        context_parts.append(f"{citation_marker}: {chunk['content']}")

    context = "\n\n".join(context_parts)

    return {
        "question": question,
        "context": context,
        "citations": citations,
        "retrieved_chunks": len(chunks),
    }
