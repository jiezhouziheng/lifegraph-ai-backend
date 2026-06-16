# Life Graph Backend

Life Graph 后端，基于 FastAPI 实现，当前主要用于 AI 助手对话功能。

## 项目概览

后端接收移动端 Agent 发来的 `messages + tools`，调用 LLM，并返回 `text` 或 `tool_calls`。后端不直接访问移动端 SQLite 数据 — 用户本地数据仍由移动端 Agent 通过本地 repositories 查询。

## 目录结构

```
backend/
  app/
    __init__.py
    main.py           # FastAPI 应用与接口定义
    schemas.py        # 请求/响应 DTO
    llm_client.py     # Mock LLM 与 OpenAI-compatible LLM provider
  tests/
    test_ai_chat.py   # 后端接口测试
  requirements.txt
  .env.local          # 本地私密配置，不提交到 Git
```

## 快速开始

### 安装依赖

在 `backend/` 目录下运行：

```
pip install -r requirements.txt
```

### 启动服务

在 `backend/` 目录下运行：

```
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

启动后可访问健康检查接口：

```
http://127.0.0.1:8000/health
```

正常返回：

```json
{
  "status": "ok"
}
```

### 运行测试

在 `backend/` 目录下运行：

```
python -m pytest tests
```

测试中会强制使用 mock provider，避免访问真实 LLM API。

## Android 真机 USB 联调

如果移动端通过 USB 真机运行 Expo，需要使用 `adb reverse` 将手机端口转发到后端：

```
adb reverse tcp:8000 tcp:8000
```

移动端 `.env.development` 应配置：

```
EXPO_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

然后重启 Expo：

```
npx expo start
```

> **注意**：`10.0.2.2` 主要用于 Android 模拟器，不适合 USB 真机联调方式。

## LLM Provider 配置

后端默认使用 **mock provider**，不会访问真实模型。Mock provider 根据用户问题中的关键词（情绪词、统计词、人物词等）返回预设的 tool_calls。

### 接入真实大模型

在 `.env.local` 中配置以下环境变量：

```
LIFEGRAPH_LLM_PROVIDER=openai_compatible
LIFEGRAPH_LLM_BASE_URL=你的服务商 base url
LIFEGRAPH_LLM_API_KEY=你的 API key
LIFEGRAPH_LLM_MODEL=你的模型名
```

示例（OpenAI）：

```
LIFEGRAPH_LLM_PROVIDER=openai_compatible
LIFEGRAPH_LLM_BASE_URL=https://api.openai.com
LIFEGRAPH_LLM_API_KEY=sk-xxxx
LIFEGRAPH_LLM_MODEL=gpt-4o-mini
```

> **安全提醒**：`.env.local` 是私密配置文件，不应提交到 Git。不要把 LLM API key 写入任何 `EXPO_PUBLIC_` 环境变量 — Expo 前端环境变量会进入客户端 bundle。

## 接口说明

### `GET /health`

健康检查接口。

**响应：**

```json
{
  "status": "ok"
}
```

### `POST /api/v1/ai/chat`

AI 助手对话接口。

**请求示例：**

```json
{
  "messages": [
    {
      "role": "user",
      "content": "我记录了多少人物和事件？"
    }
  ],
  "tools": [
    {
      "name": "countPersons",
      "description": "获取活跃人物总数",
      "parameters": {
        "type": "object",
        "properties": {},
        "required": []
      }
    }
  ]
}
```

**返回最终文本：**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "kind": "text",
    "content": "这是最终回答。"
  }
}
```

**返回工具调用：**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "kind": "tool_calls",
    "tool_calls": [
      {
        "id": "call_1",
        "name": "countPersons",
        "arguments": {}
      }
    ]
  }
}
```

**LLM 服务异常时返回：**

```json
{
  "code": 10001,
  "message": "AI assistant service unavailable.",
  "data": null
}
```

### 统一响应格式

所有接口返回统一的 `ApiResponse` 结构：

| 字段      | 类型     | 说明                       |
| --------- | -------- | -------------------------- |
| `code`    | `int`    | 业务状态码，`0` 表示成功   |
| `message` | `str`    | 状态描述                   |
| `data`    | `object` | 响应数据，异常时为 `null`  |

## AI 助手架构

```
┌──────────────┐     messages + tools      ┌──────────────┐
│              │ ─────────────────────────> │              │
│   移动端      │                            │   FastAPI    │
│  (Expo App)  │ <───────────────────────── │   后端       │
│              │    text / tool_calls        │              │
└──────┬───────┘                            └──────────────┘
       │
       │ 执行本地 tool
       │ (repository 查询)
       │
```

1. 移动端 UI 接收用户问题
2. 移动端 `AIAssistantService` 维护对话循环
3. 移动端把 `messages + tools` 发送到后端 `/api/v1/ai/chat`
4. 后端 LLM 返回 `tool_calls` 或最终 `text`
5. 如果返回 `tool_calls`，移动端执行本地 repository 工具
6. 移动端把工具结果作为 `tool` role message 再次发给后端
7. LLM 根据工具结果生成最终回答

后端在整个流程中**不直接访问**用户本地数据库。

## 常见问题

### 1. 手机请求不到后端

确认以下三点：

- 后端已启动：`python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`
- ADB 端口转发已配置：`adb reverse tcp:8000 tcp:8000`
- 移动端 `.env.development` 中 `EXPO_PUBLIC_API_BASE_URL=http://127.0.0.1:8000`

修改 `.env.development` 后需要重启 Expo。

### 2. 真实 LLM 不生效

确认 `.env.local` 存在，并包含以下四项配置：

```
LIFEGRAPH_LLM_PROVIDER=openai_compatible
LIFEGRAPH_LLM_BASE_URL=...
LIFEGRAPH_LLM_API_KEY=...
LIFEGRAPH_LLM_MODEL=...
```

修改 `.env.local` 后需要重启 FastAPI。

### 3. 返回 "AI assistant service unavailable."

说明后端捕获到了 LLM provider 异常。常见原因：

- API key 无效
- base URL 配置错误
- model 名称错误
- 服务商网络不可用
- LLM 返回结构不符合 OpenAI-compatible 格式

可查看 FastAPI 终端日志中的 `AI chat failed.` 详细异常信息。

## Provider 架构

`create_llm_client()` 工厂函数根据 `LIFEGRAPH_LLM_PROVIDER` 环境变量创建对应的 LLM 客户端：

| Provider 值             | 客户端类                     | 说明                       |
| ----------------------- | ---------------------------- | -------------------------- |
| `mock` / `local` / 空  | `MockLLMClient`              | 默认，关键词匹配返回结果   |
| `openai_compatible`     | `OpenAICompatibleLLMClient`  | 调用 OpenAI 兼容 API       |

添加新 provider 只需实现 `LLMClient` 协议（`async def chat(request) -> LLMChatResponse`），然后在 `create_llm_client()` 中注册即可。

## 后续计划

当前后端是 AI 助手 MVP，已支持：

- Mock provider（关键词匹配）
- OpenAI-compatible provider
- Tool calls 协议转换
- 统一错误响应（`ApiResponse`）
- 请求校验（Pydantic 模型）

后续可优化方向：

- 流式输出（SSE）
- 更细的 provider 错误分类
- 请求超时配置环境变量化
- 更完整的日志与 trace id
- 生产环境 CORS 白名单
- 接口鉴权
