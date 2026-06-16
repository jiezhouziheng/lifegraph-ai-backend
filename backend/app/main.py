from __future__ import annotations

import logging

from fastapi import FastAPI, Response, status

from app.llm_client import create_llm_client
from app.schemas import ApiResponse, HealthResponse, LLMChatRequest

AI_SERVICE_ERROR_CODE = 10001

logger = logging.getLogger(__name__)

app = FastAPI(title="Life Graph API", version="0.1.0")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/api/v1/ai/chat", response_model=ApiResponse)
async def chat(request: LLMChatRequest, response: Response) -> ApiResponse:
    try:
        llm_client = create_llm_client()
        chat_response = await llm_client.chat(request)
    except Exception:
        logger.exception("AI chat failed.")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ApiResponse(
            code=AI_SERVICE_ERROR_CODE,
            message="AI assistant service unavailable.",
            data=None,
        )

    return ApiResponse(data=chat_response)
