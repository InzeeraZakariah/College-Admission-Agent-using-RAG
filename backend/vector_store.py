"""
vector_store.py – ChromaDB wrapper.
Handles embedding, ingestion and similarity search.
Embeddings are produced by sentence-transformers (all-MiniLM-L6-v2) locally,
keeping costs zero and latency low for retrieval.
"""
import logging
from typing import List, Dict, Any, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

# ── Singleton instances ──────────────────────────────────────────────────────
_chroma_client: Optional[chromadb.PersistentClient] = None
_collection: Optional[chromadb.Collection] = None
_embedder: Optional[SentenceTransformer] = None


def _get_embedder() -> SentenceTransformer:
    global _embedder
    if _embedder is None:
        logger.info("Loading embedding model: %s", settings.embedding_model)
        _embedder = SentenceTransformer(settings.embedding_model)
    return _embedder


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

def collection_is_populated() -> bool:
    """Return True if the collection already contains documents."""
    return _get_collection().count() > 0


def ingest_chunks(chunks: List[Dict[str, Any]]) -> None:
    """
    Embed and insert chunks into ChromaDB.
    Safe to call multiple times – uses upsert so duplicates are overwritten.
    """
    collection = _get_collection()
    embedder = _get_embedder()

    texts = [c["text"] for c in chunks]
    logger.info("Embedding %d chunks…", len(texts))

    embeddings = embedder.encode(texts, batch_size=64, show_progress_bar=False).tolist()

    ids = [
        f"{c['source']}_p{c['page']}_c{c['chunk_index']}"
        for c in chunks
    ]
    metadatas = [
        {"source": c["source"], "page": c["page"], "chunk_index": c["chunk_index"]}
        for c in chunks
    ]

    # Upsert in batches of 500 to stay within ChromaDB limits
    batch_size = 500
    for i in range(0, len(ids), batch_size):
        collection.upsert(
            ids=ids[i : i + batch_size],
            embeddings=embeddings[i : i + batch_size],
            documents=texts[i : i + batch_size],
            metadatas=metadatas[i : i + batch_size],
        )

    logger.info("Ingestion complete. Total docs in collection: %d", collection.count())


def similarity_search(query: str, k: int = 5) -> List[Dict[str, Any]]:
    """
    Return the top-k most relevant chunks for *query*.
    Each result dict has keys: text, source, page, distance.
    """
    collection = _get_collection()
    embedder = _get_embedder()

    query_embedding = embedder.encode([query]).tolist()

    results = collection.query(
        query_embeddings=query_embedding,
        n_results=min(k, collection.count() or 1),
        include=["documents", "metadatas", "distances"],
    )

    hits: List[Dict[str, Any]] = []
    if results and results["documents"]:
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
