"""Provider setup for the conversational agent."""
import os
import logging

from fastapi import HTTPException

from src.config import groq_model

logger = logging.getLogger(__name__)

MAX_MODEL_COMPLETION_TOKENS = 512


def create_chat_model():
    configured = bool(os.getenv("GROQ_API_KEY"))
    model_name = groq_model()
    logger.info("Groq provider initialization requested: model=%s api_key_configured=%s", model_name, configured)
    if not configured:
        logger.error("Groq initialization failed: GROQ_API_KEY is absent from this backend process environment")
        raise HTTPException(status_code=503, detail="Genie AI is not configured; set GROQ_API_KEY")
    from langchain_groq import ChatGroq

    try:
        # Keep SDK retries disabled here; the agent's shared policy paces and
        # bounds retries across every model/tool-calling round.
        return ChatGroq(
            model=model_name,
            temperature=0.1,
            timeout=30.0,
            max_retries=0,
            max_tokens=MAX_MODEL_COMPLETION_TOKENS,
            reasoning_format="hidden",
        )
    except Exception as error:
        logger.error("Groq client initialization failed: exception_type=%s", type(error).__name__)
        raise
