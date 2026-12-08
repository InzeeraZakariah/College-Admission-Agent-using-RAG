"""
vector_store.py – ChromaDB wrapper.
Handles embedding, ingestion, filtered similarity search and source listing.
Embeddings use Chroma's built-in ONNX build of all-MiniLM-L6-v2 (no PyTorch,
so it fits in ~512 MB of RAM).
"""
import logging
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_chroma_client: Optional[chromadb.PersistentClient] = None
_collection: Optional[chromadb.Collection] = None
_embedder = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        logger.info("Loading ONNX embedding model (all-MiniLM-L6-v2)")
        _embedder = DefaultEmbeddingFunction()
    return _embedder


def _embed(texts: List[str], batch_size: int = 16) -> List[List[float]]:
    """Embed texts in small batches to keep peak memory low."""
    ef = _get_embedder()
    out: List[List[float]] = []
    for i in range(0, len(texts), batch_size):
        for v in ef(texts[i : i + batch_size]):
            out.append(v.tolist() if hasattr(v, "tolist") else list(v))
    return out


def _get_collection() -> chromadb.Collection:
    global _chroma_client, _collection
    if _collection is None:
        _chroma_client = chromadb.PersistentClient(
            path=settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        _collection = _chroma_client.get_or_create_collection(
            name=settings.chroma_collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "ChromaDB collection '%s' ready (%d docs)",
            settings.chroma_collection_name,
            _collection.count(),
        )
    return _collection


# ── Public API ───────────────────────────────────────────────────────────────

def warm_up() -> None:
    """Load the embedding model and open the collection (call at startup)."""
    _get_collection()
    _get_embedder()


def collection_is_populated() -> bool:
    return _get_collection().count() > 0


def collection_count() -> int:
    return _get_collection().count()


def reset_collection() -> None:
    """Delete and recreate the collection (removes stale chunks before re-ingest)."""
    global _collection
    _get_collection()  # make sure the client exists
    _chroma_client.delete_collection(settings.chroma_collection_name)
    _collection = None
    _get_collection()
    logger.info("Collection reset.")


def ingest_chunks(chunks: List[Dict[str, Any]]) -> None:
    """Embed and upsert chunks into ChromaDB."""
    if not chunks:
        return
    collection = _get_collection()

    texts = [c["text"] for c in chunks]
    logger.info("Embedding %d chunks…", len(texts))
    embeddings = _embed(texts)

    ids = [f"{c['source']}_p{c['page']}_c{c['chunk_index']}" for c in chunks]
    metadatas = [
        {"source": c["source"], "page": c["page"], "chunk_index": c["chunk_index"]}
        for c in chunks
    ]

    batch_size = 500
    for i in range(0, len(ids), batch_size):
        collection.upsert(
            ids=ids[i : i + batch_size],
            embeddings=embeddings[i : i + batch_size],
            documents=texts[i : i + batch_size],
            metadatas=metadatas[i : i + batch_size],
        )
    logger.info("Ingestion complete. Total docs in collection: %d", collection.count())


def similarity_search(
    query: str,
    k: int = 5,
    sources: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Top-k chunks for *query*, optionally restricted to the given source names.
    Each result: text, source, page, distance (cosine; lower = more similar).
    """
    collection = _get_collection()
    total = collection.count()
    if total == 0:
        return []

    query_embedding = _embed([query])

    kwargs: Dict[str, Any] = {}
    if sources:
        kwargs["where"] = {"source": {"$in": list(sources)}}

    results = collection.query(
        query_embeddings=query_embedding,
        n_results=min(k, total),
        include=["documents", "metadatas", "distances"],
        **kwargs,
    )

    hits: List[Dict[str, Any]] = []
    if results and results.get("documents") and results["documents"][0]:
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            hits.append({
                "text": doc,
                "source": meta.get("source", "unknown"),
                "page": meta.get("page", 0),
                "distance": round(dist, 4),
            })
    return hits


def list_sources() -> List[str]:
    """Distinct document sources actually stored in the collection."""
    data = _get_collection().get(include=["metadatas"])
    return sorted({m.get("source", "unknown") for m in (data.get("metadatas") or [])})
