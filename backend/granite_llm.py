"""
granite_llm.py – Thin wrapper around IBM watsonx.ai Granite models.

Uses ibm-watsonx-ai SDK.  Falls back to a mock response when credentials
are not configured (useful for local dev / UI testing without watsonx).
"""
import logging
from typing import List, Dict

from tenacity import retry, stop_after_attempt, wait_exponential

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# ── Lazy singleton ───────────────────────────────────────────────────────────
_model = None


def _get_model():
    global _model
    if _model is not None:
        return _model

    if not settings.watsonx_api_key or settings.watsonx_api_key == "your_ibm_cloud_api_key_here":
        logger.warning(
            "watsonx credentials not set – using MOCK LLM. "
            "Set WATSONX_API_KEY and WATSONX_PROJECT_ID in .env to enable Granite."
        )
        return None

    try:
        from ibm_watsonx_ai import Credentials
        from ibm_watsonx_ai.foundation_models import ModelInference
        from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as Params

        creds = Credentials(
            url=settings.watsonx_url,
            api_key=settings.watsonx_api_key,
        )

        _model = ModelInference(
            model_id=settings.granite_model_id,
            credentials=creds,
            project_id=settings.watsonx_project_id,
            params={
                Params.MAX_NEW_TOKENS: 1024,
                Params.TEMPERATURE: 0.2,
                Params.TOP_P: 0.9,
                Params.REPETITION_PENALTY: 1.1,
                Params.STOP_SEQUENCES: ["Human:", "User:"],
            },
        )
        logger.info("Granite model '%s' initialised.", settings.granite_model_id)
    except Exception as exc:
        logger.error("Failed to initialise watsonx model: %s", exc)
        _model = None

    return _model


# ── Prompt builder ───────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a helpful college admission assistant.
You answer questions about college admissions, fees, scholarships, hostel facilities, and FAQs
using ONLY the context provided below.
If the answer is not in the context, say "I don't have that information in my knowledge base."
Be concise, accurate and friendly.
"""


def _build_prompt(context_chunks: List[Dict], question: str, history: List[Dict]) -> str:
    """Construct a Granite-compatible prompt with system instructions, context and conversation history."""

    context_text = "\n\n".join(
        f"[Source: {c['source'].upper()} | Page {c['page']}]\n{c['text']}"
        for c in context_chunks
    )

    # Build conversation history block (last 6 turns max to stay within token budget)
    history_block = ""
    for turn in history[-6:]:
        role = turn.get("role", "user")
        content = turn.get("content", "")
        if role == "user":
            history_block += f"Human: {content}\n"
        else:
            history_block += f"Assistant: {content}\n"

    prompt = (
        f"{SYSTEM_PROMPT}\n"
        f"### Context:\n{context_text}\n\n"
        f"### Conversation:\n{history_block}"
        f"Human: {question}\n"
        f"Assistant:"
    )
    return prompt


# ── Mock fallback ────────────────────────────────────────────────────────────

def _mock_response(context_chunks: List[Dict], question: str) -> str:
    """Return a deterministic mock answer when no watsonx credentials are set."""
    if context_chunks:
        snippet = context_chunks[0]["text"][:300]
        source = context_chunks[0]["source"]
        return (
            f"[MOCK – Granite not configured]\n\n"
            f"Based on the **{source}** document:\n\n{snippet}…\n\n"
            f"*(Configure WATSONX_API_KEY in .env to get real Granite responses.)*"
        )
    return (
        "[MOCK – Granite not configured]\n\n"
        "No relevant context found for your question. "
        "Please configure WATSONX_API_KEY in .env."
    )


# ── Main entry point ─────────────────────────────────────────────────────────

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def generate_answer(
    context_chunks: List[Dict],
    question: str,
    history: List[Dict] | None = None,
) -> str:
    """
    Call Granite via watsonx.ai and return the generated answer text.
    Falls back to mock response if credentials are absent.
    """
    history = history or []
    model = _get_model()

    if model is None:
        return _mock_response(context_chunks, question)

    prompt = _build_prompt(context_chunks, question, history)

    try:
        response = model.generate_text(prompt=prompt)
        # ibm-watsonx-ai returns a plain string from generate_text
        return response.strip() if isinstance(response, str) else str(response)
    except Exception as exc:
        logger.error("Granite generation error: %s", exc)
        raise
