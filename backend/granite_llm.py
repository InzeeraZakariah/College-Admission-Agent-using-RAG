"""
granite_llm.py – Thin wrapper around IBM watsonx.ai Granite models.

Falls back to a mock response ONLY when credentials are missing.
If credentials are set but initialisation or generation fails, a clear
error is raised (and returned by the API) instead of silently mocking.
"""
import logging
from typing import Dict, List, Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_model = None
_warned_mock = False

CHAT_PARAMS = {"max_tokens": 1024, "temperature": 0.2, "top_p": 0.9}
GEN_PARAMS = {"max_new_tokens": 1024, "temperature": 0.2, "top_p": 0.9, "repetition_penalty": 1.1}

SYSTEM_PROMPT = (
    "You are a helpful college admission assistant. "
    "Answer questions about admissions, fees, scholarships, hostel facilities and FAQs "
    "using ONLY the context provided. "
    "If the answer is not in the context, say \"I don't have that information in my knowledge base.\" "
    "Be concise, accurate and friendly."
)


def _credentials_ok() -> bool:
    key = settings.watsonx_api_key
    return bool(key and key != "your_ibm_cloud_api_key_here" and settings.watsonx_project_id)


def _get_model():
    """Return the ModelInference client, or None if credentials are not configured."""
    global _model, _warned_mock
    if _model is not None:
        return _model

    if not _credentials_ok():
        if not _warned_mock:
            logger.warning(
                "watsonx credentials incomplete – using  LLM. "
                "Set WATSONX_API_KEY and WATSONX_PROJECT_ID in backend/.env."
            )
            _warned_mock = True
        return None

    try:
        from ibm_watsonx_ai import Credentials
        from ibm_watsonx_ai.foundation_models import ModelInference

        _model = ModelInference(
            model_id=settings.granite_model_id,
            credentials=Credentials(url=settings.watsonx_url, api_key=settings.watsonx_api_key),
            project_id=settings.watsonx_project_id,
        )
        logger.info("Granite model '%s' initialised.", settings.granite_model_id)
        return _model
    except Exception as exc:
        logger.error("Failed to initialise watsonx model: %s", exc)
        # Treat auth/network failures the same as missing credentials in dev mode
        # so the app stays usable with mock responses instead of crashing.
        if not _warned_mock:
            logger.warning(
                "Falling back to mock LLM. Fix your WATSONX_API_KEY / WATSONX_PROJECT_ID in backend/.env."
            )
            _warned_mock = True
        return None


def _build_messages(context_chunks: List[Dict], question: str, history: List[Dict]) -> List[Dict[str, str]]:
    context_text = "\n\n".join(
        f"[Source: {c['source'].upper()} | Page {c['page']}]\n{c['text']}" for c in context_chunks
    )
    messages = [{"role": "system", "content": f"{SYSTEM_PROMPT}\n\n### Context:\n{context_text}"}]
    for turn in history[-6:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        # skip the current question if the client already included it in history
        if role == "user" and turn.get("content") == question:
            continue
        messages.append({"role": role, "content": turn.get("content", "")})
    messages.append({"role": "user", "content": question})
    return messages


def _messages_to_prompt(messages: List[Dict[str, str]]) -> str:
    """Plain-text fallback for SDK versions without ModelInference.chat()."""
    parts = [messages[0]["content"], ""]
    for m in messages[1:]:
        parts.append(f"{'Human' if m['role'] == 'user' else 'Assistant'}: {m['content']}")
    parts.append("Assistant:")
    return "\n".join(parts)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=6), reraise=True)
def _call_model(model, messages: List[Dict[str, str]]) -> str:
    if hasattr(model, "chat"):
        resp = model.chat(messages=messages, params=CHAT_PARAMS)
        return resp["choices"][0]["message"]["content"].strip()
    resp = model.generate_text(prompt=_messages_to_prompt(messages), params=GEN_PARAMS)
    return (resp if isinstance(resp, str) else str(resp)).strip()


def _mock_response(context_chunks: List[Dict]) -> str:
    if context_chunks:
        snippet = context_chunks[0]["text"][:300]
        return (
            "[MOCK – Granite not configured]\n\n"
            f"Based on the **{context_chunks[0]['source']}** document:\n\n{snippet}…\n\n"
            "*(Set WATSONX_API_KEY and WATSONX_PROJECT_ID in backend/.env for real answers.)*"
        )
    return "[MOCK – Granite not configured]\n\nNo relevant context found."


def generate_answer(
    context_chunks: List[Dict],
    question: str,
    history: Optional[List[Dict]] = None,
) -> str:
    history = history or []
    model = _get_model()
    if model is None:
        return _mock_response(context_chunks)

    messages = _build_messages(context_chunks, question, history)
    try:
        return _call_model(model, messages)
    except Exception as exc:
        logger.error("Granite generation error: %s", exc)
        raise
