"""
rag_agent.py – Agentic RAG orchestrator.

The agent follows a ReAct-style loop:
  1. PLAN   – decide which tool(s) to invoke
  2. ACT    – call tool(s) (retrieval, metadata lookup, clarification)
  3. OBSERVE – collect results
  4. ANSWER  – generate final response with Granite

Tools available to the agent:
  - retrieve(query)          → top-k chunks from ChromaDB
  - topic_router(question)   → classify question topic & choose best sub-collection filter
  - fallback_answer()        → triggered when no context found
"""
import logging
import re
from typing import List, Dict, Any, Tuple

from vector_store import similarity_search
from granite_llm import generate_answer

logger = logging.getLogger(__name__)

# ── Topic keywords → source document mapping ────────────────────────────────
TOPIC_MAP: Dict[str, List[str]] = {
    "fee":         ["fees"],
    "cost":        ["fees"],
    "tuition":     ["fees"],
    "payment":     ["fees"],
    "scholarship": ["scholarship"],
    "financial":   ["scholarship"],
    "grant":       ["scholarship"],
    "hostel":      ["hostel"],
    "accommodation": ["hostel"],
    "room":        ["hostel"],
    "dormitory":   ["hostel"],
    "admission":   ["admission"],
    "apply":       ["admission"],
    "eligibility": ["admission"],
    "entrance":    ["admission"],
    "faq":         ["faq"],
    "document":    ["admission", "faq"],
    "deadline":    ["admission", "faq"],
}

TOP_K = 6          # chunks retrieved per query
RERANK_THRESHOLD = 0.75   # cosine distance threshold (lower = more similar in cosine)


# ── Helper: topic router ─────────────────────────────────────────────────────

def _infer_topic_sources(question: str) -> List[str]:
    """Return a prioritised list of source names relevant to the question."""
    q_lower = question.lower()
    matched: List[str] = []
    for keyword, sources in TOPIC_MAP.items():
        if keyword in q_lower:
            for s in sources:
                if s not in matched:
                    matched.append(s)
    return matched  # empty → no filter, search all


def _rerank(chunks: List[Dict[str, Any]], topic_sources: List[str]) -> List[Dict[str, Any]]:
    """
    Lightweight re-ranking:
      1. Boost chunks whose source matches the inferred topic.
      2. Filter out chunks with distance > RERANK_THRESHOLD.
    """
    if not topic_sources:
        return [c for c in chunks if c["distance"] <= RERANK_THRESHOLD]

    boosted = [c for c in chunks if c["source"] in topic_sources and c["distance"] <= RERANK_THRESHOLD]
    others  = [c for c in chunks if c["source"] not in topic_sources and c["distance"] <= RERANK_THRESHOLD]

    combined = boosted + others
    # Always return at least 2 chunks even if threshold wasn't met
    if not combined:
        combined = sorted(chunks, key=lambda x: x["distance"])[:2]
    return combined


# ── Agentic loop ─────────────────────────────────────────────────────────────

def _plan_and_retrieve(question: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    PLAN + ACT + OBSERVE steps.
    Returns (retrieved_chunks, reasoning_trace).
    """
    reasoning: List[str] = []

    # Step 1 – classify topic
    topic_sources = _infer_topic_sources(question)
    if topic_sources:
        reasoning.append(f"Detected topic sources: {topic_sources}")
    else:
        reasoning.append("No specific topic detected – searching all documents.")

    # Step 2 – retrieve
    raw_chunks = similarity_search(question, k=TOP_K)
    reasoning.append(f"Retrieved {len(raw_chunks)} raw chunks from ChromaDB.")

    # Step 3 – re-rank / filter
    final_chunks = _rerank(raw_chunks, topic_sources)
    reasoning.append(f"After re-ranking: {len(final_chunks)} chunks selected.")

    # Step 4 – if still empty, fallback to unfiltered top-2
    if not final_chunks:
        final_chunks = sorted(raw_chunks, key=lambda x: x["distance"])[:2]
        reasoning.append("Fallback: using top-2 unfiltered chunks.")

    return final_chunks, " | ".join(reasoning)


def run_agent(
    question: str,
    history: List[Dict[str, str]] | None = None,
) -> Dict[str, Any]:
    """
    Main entry point.  Returns:
        {
            "answer":   str,
            "sources":  [{"source": str, "page": int}, ...],
            "reasoning": str,
        }
    """
    history = history or []
    logger.info("Agent received question: %r", question)

    # ── PLAN + ACT + OBSERVE ────────────────────────────────────────────────
    chunks, reasoning = _plan_and_retrieve(question)

    # ── ANSWER ──────────────────────────────────────────────────────────────
    answer = generate_answer(
        context_chunks=chunks,
        question=question,
        history=history,
    )

    # Deduplicate sources for citation
    seen = set()
    sources: List[Dict[str, Any]] = []
    for c in chunks:
        key = (c["source"], c["page"])
        if key not in seen:
            seen.add(key)
            sources.append({"source": c["source"], "page": c["page"]})

    logger.info("Agent answer generated. Sources: %s", sources)

    return {
        "answer": answer,
        "sources": sources,
        "reasoning": reasoning,
    }
