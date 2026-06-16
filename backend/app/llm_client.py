from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Protocol

import httpx
from dotenv import load_dotenv

from app.schemas import (
    LLMChatRequest,
    LLMChatResponse,
    LLMTextResponse,
    LLMTool,
    LLMToolCall,
    LLMToolCallsResponse,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_ROOT / ".env.local")


class LLMClient(Protocol):
    async def chat(self, request: LLMChatRequest) -> LLMChatResponse:
        """Return either final text or tool calls requested by the model."""


class MockLLMClient:
    """Deterministic local provider used before wiring a real model API."""

    async def chat(self, request: LLMChatRequest) -> LLMChatResponse:
        if any(message.role == "tool" for message in request.messages):
            return LLMTextResponse(
                kind="text",
                content="我已读取本地工具返回的数据。真实大模型接入后，这里会生成基于数据的自然语言回答。",
            )

        question = next(
            (
                message.content or ""
                for message in reversed(request.messages)
                if message.role == "user"
            ),
            "",
        )
        available_tool_names = {tool.name for tool in request.tools}
        tool_calls: list[LLMToolCall] = []

        def add_tool(name: str, arguments: dict[str, object] | None = None) -> None:
            if name in available_tool_names:
                tool_calls.append(
                    LLMToolCall(
                        id=f"call_{len(tool_calls) + 1}",
                        name=name,
                        arguments=arguments or {},
                    ),
                )

        if any(keyword in question for keyword in ["开心", "高兴", "快乐", "难过", "疲惫", "愤怒"]):
            add_tool("getEventsByEmotion", {"emotionName": question})
        elif any(keyword in question for keyword in ["多少", "几个", "统计", "数量"]):
            add_tool("countPersons")
            add_tool("countEvents")
        elif any(keyword in question for keyword in ["谁", "人", "朋友", "同学", "同事", "家人"]):
            add_tool("searchPersons", {"query": ""})
        elif any(keyword in question for keyword in ["事件", "活动", "回忆", "最近", "参加"]):
            add_tool("searchEvents", {"query": ""})

        if tool_calls:
            return LLMToolCallsResponse(kind="tool_calls", tool_calls=tool_calls)

        return LLMTextResponse(
            kind="text",
            content="你好，我可以帮你根据生活脉络里的本地人物、事件和关系记录回答问题。",
        )


class OpenAICompatibleLLMClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 60.0,
    ) -> None:
        normalized_base_url = base_url.rstrip("/")
        if normalized_base_url.endswith("/v1"):
            self.chat_url = f"{normalized_base_url}/chat/completions"
        else:
            self.chat_url = f"{normalized_base_url}/v1/chat/completions"

        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def chat(self, request: LLMChatRequest) -> LLMChatResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [format_message(message) for message in request.messages],
            "temperature": 0.2,
        }

        if request.tools:
            payload["tools"] = [format_tool(tool) for tool in request.tools]
            payload["tool_choice"] = "auto"

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                self.chat_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        return parse_openai_chat_response(data)

def create_llm_client() -> LLMClient:
    provider = os.getenv("LIFEGRAPH_LLM_PROVIDER", "mock").strip().lower()

    if provider in {"", "mock", "local"}:
        return MockLLMClient()

    if provider in {"openai", "openai_compatible", "openai-compatible"}:
        api_key = os.getenv("LIFEGRAPH_LLM_API_KEY", "").strip()
        model = os.getenv("LIFEGRAPH_LLM_MODEL", "").strip()
        base_url = os.getenv("LIFEGRAPH_LLM_BASE_URL", "https://api.openai.com").strip()

        if not api_key:
            raise RuntimeError("LIFEGRAPH_LLM_API_KEY is required.")
        if not model:
            raise RuntimeError("LIFEGRAPH_LLM_MODEL is required.")

        return OpenAICompatibleLLMClient(
            base_url=base_url,
            api_key=api_key,
            model=model,
        )

    raise RuntimeError(f"Unsupported LLM provider: {provider}")


def format_message(message) -> dict[str, Any]:
    if message.role == "assistant" and message.tool_calls:
        return {
            "role": "assistant",
            "content": message.content,
            "tool_calls": [
                {
                    "id": tool_call.id,
                    "type": "function",
                    "function": {
                        "name": tool_call.name,
                        "arguments": json.dumps(tool_call.arguments, ensure_ascii=False),
                    },
                }
                for tool_call in message.tool_calls
            ],
        }

    if message.role == "tool":
        return {
            "role": "tool",
            "content": message.content or "",
            "tool_call_id": message.tool_call_id,
        }

    return {
        "role": message.role,
        "content": message.content or "",
    }


def format_tool(tool: LLMTool) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


def parse_openai_chat_response(data: Any) -> LLMChatResponse:
    if not isinstance(data, dict):
        raise RuntimeError("LLM response must be an object.")

    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("LLM response choices are missing.")

    first_choice = choices[0]
    if not isinstance(first_choice, dict):
        raise RuntimeError("LLM response choice must be an object.")

    message = first_choice.get("message")
    if not isinstance(message, dict):
        raise RuntimeError("LLM response message is missing.")

    raw_tool_calls = message.get("tool_calls") or []
    if raw_tool_calls:
        if not isinstance(raw_tool_calls, list):
            raise RuntimeError("LLM tool_calls must be a list.")

        return LLMToolCallsResponse(
            kind="tool_calls",
            tool_calls=[parse_openai_tool_call(tool_call) for tool_call in raw_tool_calls],
        )

    content = message.get("content")
    return LLMTextResponse(kind="text", content=content if isinstance(content, str) else "")


def parse_openai_tool_call(data: Any) -> LLMToolCall:
    if not isinstance(data, dict):
        raise RuntimeError("LLM tool call must be an object.")

    tool_call_id = data.get("id")
    function = data.get("function")

    if not isinstance(tool_call_id, str) or not isinstance(function, dict):
        raise RuntimeError("LLM tool call shape is invalid.")

    name = function.get("name")
    raw_arguments = function.get("arguments") or "{}"

    if not isinstance(name, str) or not isinstance(raw_arguments, str):
        raise RuntimeError("LLM function call shape is invalid.")

    arguments = json.loads(raw_arguments)
    if not isinstance(arguments, dict):
        raise RuntimeError("LLM function arguments must be an object.")

    return LLMToolCall(
        id=tool_call_id,
        name=name,
        arguments=arguments,
    )