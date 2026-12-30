"""Agent 对话 SSE 接口。

事件级流式：通过 POST 返回 text/event-stream，依次推送 thinking / tool_call /
tool_result / message / approval_required / error / done。模型调用本身暂不启用
token 级流式，message 事件一次性携带完整回复，避免伪分片。
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict, deque
from contextlib import suppress
from datetime import datetime, timezone
from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.agents import agent as agent_runtime
from app.agents.conversation import conversations as memory_conversations
from app.api.deps import get_current_user
from app.core.database import AsyncSessionLocal
from app.core.exceptions import NotFoundException
from app.models.agent import AgentRun, ToolCall
from app.models.user import User
from app.schemas.agent import AgentChatRequest, ConversationCreateRequest
from app.services import agent_conversation as conversation_service

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/v1/agent", tags=["agent"])

_conversation_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def _sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


def _json_safe(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


async def _create_run(
    conversation_id: uuid.UUID, user_id: uuid.UUID, message: str
) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        run = AgentRun(
            status="running",
            input={
                "message": message,
                "user_id": str(user_id),
                "conversation_id": str(conversation_id),
            },
            started_at=datetime.now(timezone.utc),
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        return run.id


async def _finish_run(run_id: uuid.UUID, response: agent_runtime.AgentResponse) -> None:
    async with AsyncSessionLocal() as db:
        run = await db.get(AgentRun, run_id)
        if run is None:
            return
        if response.ticket_id:
            with suppress(ValueError):
                run.ticket_id = uuid.UUID(response.ticket_id)
        run.status = response.status
        run.output = response.message
        run.error_message = response.error
        run.token_usage = dict(response.usage)
        run.finished_at = datetime.now(timezone.utc)
        await db.commit()


async def _mark_failed(run_id: uuid.UUID, message: str) -> None:
    async with AsyncSessionLocal() as db:
        run = await db.get(AgentRun, run_id)
        if run is None:
            return
        run.status = "failed"
        run.error_message = message
        run.finished_at = datetime.now(timezone.utc)
        await db.commit()


async def _mark_interrupted(run_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        run = await db.get(AgentRun, run_id)
        if run is None or run.status != "running":
            return
        run.status = "interrupted"
        run.error_message = "客户端在 Agent 执行完成前断开了连接。"
        run.finished_at = datetime.now(timezone.utc)
        await db.commit()


async def _start_tool_call(
    run_id: uuid.UUID, tool: str, params: dict[str, Any]
) -> uuid.UUID:
    async with AsyncSessionLocal() as db:
        tool_call = ToolCall(
            agent_run_id=run_id,
            tool_name=tool,
            arguments=_json_safe(params),
            started_at=datetime.now(timezone.utc),
        )
        db.add(tool_call)
        await db.commit()
        await db.refresh(tool_call)
        return tool_call.id


async def _finish_tool_call(
    tool_call_id: uuid.UUID, payload: dict[str, Any]
) -> None:
    async with AsyncSessionLocal() as db:
        tool_call = await db.get(ToolCall, tool_call_id)
        if tool_call is None:
            return
        success = bool(payload.get("success"))
        tool_call.result = _json_safe(
            {"success": success, "data": payload.get("result")}
        )
        tool_call.error_message = payload.get("error")
        tool_call.finished_at = datetime.now(timezone.utc)
        await db.commit()


@router.post("/chat")
async def chat(
    data: AgentChatRequest,
    user: User = Depends(get_current_user),
):
    """发送消息并返回 SSE 事件流。会话语义上必须属于当前用户。"""
    user_id = user.id
    if data.conversation_id is None:
        created = await conversation_service.create_conversation(
            user_id, ConversationCreateRequest(title="新会话")
        )
        conversation_id = created.id
    else:
        conversation_id = data.conversation_id
        # 在打开 SSE 前完成存在性与归属校验，失败时返回正常 JSON 404。
        await conversation_service.get_conversation_detail(user_id, conversation_id)

    lock = _conversation_locks[str(conversation_id)]

    async def event_stream():
        run_id: uuid.UUID | None = None
        runner: asyncio.Task | None = None
        finished_normally = False
        queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
        pending_tools: dict[str, deque[uuid.UUID]] = defaultdict(deque)
        approval_payload: dict[str, Any] | None = None

        async def emit(event: str, payload: dict[str, Any]) -> None:
            await queue.put((event, payload))

        async def produce() -> None:
            try:
                # 等待同一会话的上一轮完成后，从数据库重建上下文。
                history_rows = await conversation_service.load_history_messages(
                    conversation_id
                )
                memory_conversations.clear(str(conversation_id))
                for raw in conversation_service.runtime_history(history_rows):
                    memory_conversations.add(
                        str(conversation_id),
                        raw["role"],
                        raw.get("content"),
                        tool_calls=raw.get("tool_calls"),
                        tool_call_id=raw.get("tool_call_id"),
                        name=raw.get("name"),
                    )
                response = await agent_runtime.run_agent(
                    data.message,
                    str(user_id),
                    str(conversation_id),
                    on_event=emit,
                )
                await queue.put(("__response__", response))
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # 流已开始后不能改 HTTP 状态，改为 SSE error
                logger.exception("agent_chat_failed", error=str(exc))
                await queue.put(("__exception__", str(exc) or type(exc).__name__))
            finally:
                await queue.put(("__end__", None))

        await lock.acquire()
        try:
            run_id = await _create_run(conversation_id, user_id, data.message)
            runner = asyncio.create_task(produce())
            while True:
                event, payload = await queue.get()
                if event == "__end__":
                    break
                if event == "__exception__":
                    if run_id:
                        await _mark_failed(run_id, str(payload))
                    error_payload = {
                        "message": "服务执行异常，请稍后重试。",
                        "code": "AGENT_ERROR",
                    }
                    yield _sse("error", error_payload)
                    final_text = "抱歉，服务执行异常，请稍后重试。"
                    yield _sse("message", {"content": final_text, "chunk": False})
                    yield _sse(
                        "done",
                        {
                            "agent_run_id": str(run_id) if run_id else None,
                            "conversation_id": str(conversation_id),
                            "ticket_id": None,
                            "status": "failed",
                        },
                    )
                    finished_normally = True
                    continue
                if event == "__response__":
                    response: agent_runtime.AgentResponse = payload
                    try:
                        await conversation_service.persist_agent_turn(
                            conversation_id,
                            response.new_messages,
                            response.usage,
                        )
                        await _finish_run(run_id, response)
                    except Exception as exc:
                        logger.exception("agent_persist_failed", error=str(exc))
                        await _mark_failed(run_id, f"保存执行结果失败：{exc}")
                    # 先让前端看到最终回复，再发送审批提示与终止事件。
                    yield _sse(
                        "message",
                        {"content": response.message, "chunk": False, "final": True},
                    )
                    if response.requires_approval and approval_payload is not None:
                        yield _sse("approval_required", approval_payload)
                    yield _sse(
                        "done",
                        {
                            "agent_run_id": str(run_id),
                            "conversation_id": str(conversation_id),
                            "ticket_id": response.ticket_id,
                            "refund_id": response.refund_id,
                            "status": response.status,
                        },
                    )
                    finished_normally = True
                    continue

                if event == "tool_call":
                    tool_name = payload.get("tool", "")
                    params = payload.get("params") or {}
                    call_id = await _start_tool_call(run_id, tool_name, params)
                    pending_tools[tool_name].append(call_id)
                elif event == "tool_result":
                    tool_name = payload.get("tool", "")
                    if pending_tools[tool_name]:
                        await _finish_tool_call(pending_tools[tool_name].popleft(), payload)
                    if (
                        tool_name == "submit_refund_request"
                        and payload.get("success")
                        and isinstance(payload.get("result"), dict)
                    ):
                        info = payload["result"]
                        approval_payload = {
                            "ticket_id": info.get("ticket_id"),
                            "refund_id": info.get("refund_id"),
                            "type": "refund",
                            "reason": f"退款金额 {info.get('amount', '')} 元需人工审批",
                        }
                yield _sse(event, payload)
        finally:
            if runner is not None and not runner.done():
                runner.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await runner
            if not finished_normally and run_id is not None:
                # 响应生成器被客户端断开时会进入这里。
                with suppress(Exception):
                    await asyncio.wait_for(_mark_interrupted(run_id), timeout=3)
            lock.release()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
