"""
rag_agent.py – RAG orchestrator.

Pipeline:
  1. CONTEXTUALIZE – fold the previous user turn into short follow-up questions
  2. ROUTE         – infer which source documents are relevant (keyword router)
  3. RETRIEVE      – filtered vector search (falls back to unfiltered)
  4. FILTER        – drop chunks that are too dissimilar
  5. ANSWER        – generate the final response with Granite
"""
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from granite_llm import generate_answer
from vector_store import similarity_search

logger = logging.getLogger(__name__)

TOPIC_MAP: Dict[str, List[str]] = {
    "fee":           ["fees"],
    "cost":          ["fees"],
    "tuition":       ["fees"],
    "payment":       ["fees"],
    "scholarship":   ["scholarship"],
    "merit":         ["scholarship"],
    "waiver":        ["scholarship"],
    "financial":     ["scholarship"],
    "grant":         ["scholarship"],
    "hostel":        ["hostel"],
    "accommodation": ["hostel"],
    "room":          ["hostel"],
    "dorm":          ["hostel"],
    "mess":          ["hostel"],
    "admission":     ["admission"],
    "apply":         ["admission"],
    "application":   ["admission"],
    "eligibility":   ["admission"],
    "entrance":      ["admission"],
    "course":        ["admission"],
    "courses":       ["admission"],
    "programme":     ["admission"],
    "programs":      ["admission"],
    "degree":        ["admission"],
    "branch":        ["admission"],
    "intake":        ["admission"],
    "b.e":           ["admission"],
    "b.tech":        ["admission", "fees"],
    "faq":           ["faq"],
    "document":      ["admission", "faq"],
    "deadline":      ["admission", "faq"],
}

# Match at the start of a word only ("room" won't match "classroom")
_TOPIC_PATTERNS = {kw: re.compile(rf"\b{re.escape(kw)}", re.IGNORECASE) for kw in TOPIC_MAP}

TOP_K = 8
MAX_DISTANCE = 0.82   # raised: relevant chunks for synonym queries sit at 0.63–0.70

NO_INFO_ANSWER = (
    "I don't have that information in my knowledge base. "
    "You could try rephrasing, or contact the admission office directly."
)


def _infer_topic_sources(question: str) -> List[str]:
    q = question.lower()
    matched: List[str] = []
    for kw, pattern in _TOPIC_PATTERNS.items():
        if pattern.search(q):
            for s in TOPIC_MAP[kw]:
                if s not in matched:
                    matched.append(s)
    return matched


def _contextualize(question: str, history: List[Dict[str, str]]) -> str:
    """For short follow-ups ('what about hostel?'), prepend the previous user question."""
    if len(question.split()) >= 8:
        return question
    prev = [m["content"] for m in history if m.get("role") == "user" and m.get("content") != question]
    return f"{prev[-1]} {question}" if prev else question


def _plan_and_retrieve(question: str, history: List[Dict[str, str]]) -> Tuple[List[Dict[str, Any]], str]:
    trace: List[str] = []

    search_q = _contextualize(question, history)
    if search_q != question:
        trace.append(f"Follow-up detected; searching with: {search_q!r}")

    topic_sources = _infer_topic_sources(search_q)
    trace.append(f"Topic sources: {topic_sources}" if topic_sources else "No topic detected – searching all documents.")

    raw = similarity_search(search_q, k=TOP_K, sources=topic_sources or None)
    if topic_sources and len(raw) < 2:
        trace.append("Too few filtered hits – retrying without filter.")
        raw = similarity_search(search_q, k=TOP_K)
    trace.append(f"Retrieved {len(raw)} chunks.")

    chunks = sorted((c for c in raw if c["distance"] <= MAX_DISTANCE), key=lambda c: c["distance"])
    trace.append(f"{len(chunks)} chunks within distance {MAX_DISTANCE}.")

    return chunks, " | ".join(trace)


def run_agent(question: str, history: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    """Returns {"answer": str, "sources": [{"source", "page"}], "reasoning": str}."""
    history = history or []
    logger.info("Agent received question: %r", question)

    chunks, reasoning = _plan_and_retrieve(question, history)

    if not chunks:
        return {"answer": NO_INFO_ANSWER, "sources": [], "reasoning": reasoning}

    answer = generate_answer(context_chunks=chunks, question=question, history=history)

    seen = set()
    sources: List[Dict[str, Any]] = []
    for c in chunks:
        key = (c["source"], c["page"])
        if key not in seen:
            seen.add(key)
            sources.append({"source": c["source"], "page": c["page"]})

    logger.info("Answer generated. Sources: %s", sources)
    return {"answer": answer, "sources": sources, "reasoning": reasoning}
