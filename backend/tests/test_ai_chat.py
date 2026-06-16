from __future__ import annotations

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient


os.environ["LIFEGRAPH_LLM_PROVIDER"] = "mock"
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402

import app.main as main_module  # noqa: E402
from app.schemas import LLMChatRequest  # noqa: E402


client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_chat_returns_default_text_response() -> None:
    response = client.post(
        "/api/v1/ai/chat",
        json={
            "messages": [{"role": "user", "content": "你好"}],
            "tools": [],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    assert payload["message"] == "ok"
    assert payload["data"]["kind"] == "text"
    assert "生活脉络" in payload["data"]["content"]


def test_chat_returns_tool_calls_for_stat_question() -> None:
    response = client.post(
        "/api/v1/ai/chat",
        json={
            "messages": [{"role": "user", "content": "我记录了多少人物和事件？"}],
            "tools": [
                {
                    "name": "countPersons",
                    "description": "获取活跃人物总数",
                    "parameters": {"type": "object", "properties": {}, "required": []},
                },
                {
                    "name": "countEvents",
                    "description": "获取活跃事件总数",
                    "parameters": {"type": "object", "properties": {}, "required": []},
                },
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    assert payload["data"]["kind"] == "tool_calls"

    tool_names = [tool_call["name"] for tool_call in payload["data"]["tool_calls"]]
    assert tool_names == ["countPersons", "countEvents"]


def test_chat_returns_final_text_after_tool_message() -> None:
    response = client.post(
        "/api/v1/ai/chat",
        json={
            "messages": [
                {"role": "user", "content": "我记录了多少事件？"},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "name": "countEvents",
                            "arguments": {},
                        },
                    ],
                },
                {
                    "role": "tool",
                    "content": "3",
                    "tool_call_id": "call_1",
                },
            ],
            "tools": [],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    assert payload["data"]["kind"] == "text"
    assert "本地工具返回的数据" in payload["data"]["content"]


def test_chat_rejects_invalid_message_role() -> None:
    response = client.post(
        "/api/v1/ai/chat",
        json={
            "messages": [{"role": "bad_role", "content": "你好"}],
            "tools": [],
        },
    )

    assert response.status_code == 422


class FailingLLMClient:
    async def chat(self, _request: LLMChatRequest):
        raise RuntimeError("provider failed")


def test_chat_returns_api_error_when_llm_client_fails(monkeypatch) -> None:
    monkeypatch.setattr(
        main_module,
        "create_llm_client",
        lambda: FailingLLMClient(),
    )

    response = client.post(
        "/api/v1/ai/chat",
        json={
            "messages": [{"role": "user", "content": "你好"}],
            "tools": [],
        },
    )

    assert response.status_code == 503
    assert response.json() == {
        "code": 10001,
        "message": "AI assistant service unavailable.",
        "data": None,
    }