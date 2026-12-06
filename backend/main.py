"""
main.py – FastAPI application entry point.

Routes:
  POST /api/chat        – send a message, receive an answer
  GET  /api/health      – liveness probe
  GET  /api/ingest      – trigger PDF ingestion (admin)
  GET  /api/sources     – list ingested document sources
"""
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Optional

from config import get_settings
from pdf_loader import load_pdfs
from vector_store import ingest_chunks, collection_is_populated, similarity_search
from rag_agent import run_agent

# ── Logging ──────────────────────────────────────────────────────────────────
settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan: auto-ingest PDFs on startup ────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Application startup…")
    if not collection_is_populated():
        logger.info("ChromaDB empty – auto-ingesting PDFs from '%s'…", settings.pdf_data_dir)
        try:
            chunks = load_pdfs(settings.pdf_data_dir)
            if chunks:
                ingest_chunks(chunks)
                logger.info("Auto-ingestion complete: %d chunks loaded.", len(chunks))
            else:
                logger.warning("No chunks found during auto-ingestion.")
        except Exception as exc:
            logger.error("Auto-ingestion failed: %s", exc)
    else:
        logger.info("ChromaDB already populated – skipping auto-ingestion.")
    yield
    logger.info("Application shutdown.")


# ── App instance ─────────────────────────────────────────────────────────────
app = FastAPI(
    title="College Admission RAG Assistant",
    description="Agentic RAG chatbot powered by IBM Granite & ChromaDB",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS – allow frontend served from any origin during dev; tighten for prod
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ── Pydantic schemas ──────────────────────────────────────────────────────────
class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    history: Optional[List[ChatMessage]] = []


class SourceRef(BaseModel):
    source: str
    page: int


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceRef]
    reasoning: str


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/api/health", tags=["System"])
async def health():
    return {"status": "ok", "model": settings.granite_model_id}


@app.post("/api/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(req: ChatRequest):
    """
    Main chat endpoint. Accepts a question + optional conversation history.
    Returns a Granite-generated answer with source citations.
    """
    try:
        history = [m.model_dump() for m in (req.history or [])]
        result = run_agent(question=req.question, history=history)
        return ChatResponse(
            answer=result["answer"],
            sources=[SourceRef(**s) for s in result["sources"]],
            reasoning=result["reasoning"],
        )
    except Exception as exc:
        logger.exception("Chat error: %s", exc)
        raise HTTPException(status_code=500, detail=f"Internal error: {str(exc)}")


@app.get("/api/ingest", tags=["Admin"])
async def trigger_ingest(force: bool = False):
    """
    Re-trigger PDF ingestion.
    Pass ?force=true to re-ingest even if the collection is already populated.
    """
    if collection_is_populated() and not force:
        return {"status": "already_populated", "message": "Use ?force=true to re-ingest."}
    try:
        chunks = load_pdfs(settings.pdf_data_dir)
        ingest_chunks(chunks)
        return {"status": "ok", "chunks_ingested": len(chunks)}
    except Exception as exc:
        logger.exception("Ingest error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/sources", tags=["Admin"])
async def list_sources():
    """List all document sources available in the vector store."""
    sample = similarity_search("college admission", k=50)
    sources = sorted({c["source"] for c in sample})
    return {"sources": sources}


# ── Serve frontend static files ───────────────────────────────────────────────
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_index():
        index_path = FRONTEND_DIR / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
        return {"message": "Frontend not found. Place index.html in the frontend/ directory."}
else:
    @app.get("/", include_in_schema=False)
    async def root():
        return {"message": "College Admission RAG API running. Frontend directory not found."}


# ── Dev entry point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
