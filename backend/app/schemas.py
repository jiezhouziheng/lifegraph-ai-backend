from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, Field


class LLMToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class LLMMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None
    tool_calls: list[LLMToolCall] | None = None
    tool_call_id: str | None = None


class LLMTool(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]


class LLMChatRequest(BaseModel):
    messages: list[LLMMessage]
    tools: list[LLMTool] = Field(default_factory=list)


class LLMTextResponse(BaseModel):
    kind: Literal["text"]
    content: str


class LLMToolCallsResponse(BaseModel):
    kind: Literal["tool_calls"]
    tool_calls: list[LLMToolCall]


LLMChatResponse = LLMTextResponse | LLMToolCallsResponse


class ApiResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: LLMChatResponse | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"]