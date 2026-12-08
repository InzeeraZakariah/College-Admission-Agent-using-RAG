"""
main.py – FastAPI application entry point.

Routes:
  POST /api/chat    – send a message, receive an answer
  GET  /api/health  – liveness + vector-store status
  POST /api/ingest  – (re)ingest PDFs (admin key required outside development)
  GET  /api/sources – list ingested document sources
"""
import asyncio
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import get_settings
from pdf_loader import load_pdfs
from rag_agent import run_agent
from vector_store import (
    collection_count,
    collection_is_populated,
    ingest_chunks,
    list_sources,
    reset_collection,
    warm_up,
)

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan: warm up models + auto-ingest on first run ──────────────────────
def _startup_work() -> None:
    warm_up()
    if collection_is_populated():
        logger.info("ChromaDB already populated – skipping auto-ingestion.")
        return
    logger.info("ChromaDB empty – ingesting PDFs from '%s'…", settings.pdf_data_dir)
    try:
        chunks = load_pdfs(settings.pdf_data_dir)
        if chunks:
            ingest_chunks(chunks)
            logger.info("Auto-ingestion complete: %d chunks.", len(chunks))
        else:
            logger.warning("No chunks found during auto-ingestion.")
    except Exception as exc:
        logger.error("Auto-ingestion failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Application startup…")
    await asyncio.to_thread(_startup_work)   # don't block the event loop
    yield
    logger.info("Application shutdown.")


app = FastAPI(
    title="College Admission RAG Assistant",
    description="RAG chatbot powered by IBM Granite & ChromaDB",
    version="1.1.0",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ── Schemas ──────────────────────────────────────────────────────────────────
class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    history: List[ChatMessage] = Field(default_factory=list, max_length=20)


class SourceRef(BaseModel):
    source: str
    page: int


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceRef]
    reasoning: str


# ── Auth for admin routes ────────────────────────────────────────────────────
def require_admin(x_api_key: Optional[str] = Header(default=None)) -> None:
    if settings.admin_key:
        if not x_api_key or not secrets.compare_digest(x_api_key, settings.admin_key):
            raise HTTPException(status_code=403, detail="Forbidden")
    elif settings.app_env != "development":
        raise HTTPException(status_code=403, detail="Admin key not configured")


# ── Routes (plain `def` → FastAPI runs them in a threadpool) ─────────────────
@app.get("/api/health", tags=["System"])
def health():
    try:
        docs = collection_count()
    except Exception:
        docs = -1
    return {"status": "ok", "model": settings.granite_model_id, "documents": docs}


@app.post("/api/chat", response_model=ChatResponse, tags=["Chat"])
def chat(req: ChatRequest):
    try:
        history = [m.model_dump() for m in req.history]
        result = run_agent(question=req.question, history=history)
        return ChatResponse(
            answer=result["answer"],
            sources=[SourceRef(**s) for s in result["sources"]],
            reasoning=result["reasoning"],
        )
    except Exception:
        logger.exception("Chat error")
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while generating the answer. Please try again.",
        )


@app.post("/api/ingest", tags=["Admin"], dependencies=[Depends(require_admin)])
def trigger_ingest(force: bool = False):
    """Ingest PDFs. Pass ?force=true to wipe and rebuild the collection."""
    if collection_is_populated() and not force:
        return {"status": "already_populated", "message": "Use ?force=true to re-ingest."}
    try:
        chunks = load_pdfs(settings.pdf_data_dir)
        if force:
            reset_collection()
        ingest_chunks(chunks)
        return {"status": "ok", "chunks_ingested": len(chunks)}
    except Exception:
        logger.exception("Ingest error")
        raise HTTPException(status_code=500, detail="Ingestion failed. Check server logs.")


@app.get("/api/sources", tags=["Admin"])
def sources():
    return {"sources": list_sources()}


# ── Frontend ─────────────────────────────────────────────────────────────────
# index.html must reference /static/style.css and /static/app.js
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index():
        index_path = FRONTEND_DIR / "index.html"
        if index_path.exists():
            return FileResponse(str(index_path))
        return {"message": "Place index.html in the frontend/ directory."}
else:
    @app.get("/", include_in_schema=False)
    def root():
        return {"message": "College Admission RAG API running. Frontend directory not found."}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
