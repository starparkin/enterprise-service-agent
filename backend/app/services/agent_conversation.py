"""会话消息持久化与对外 DTO 映射。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, update

from app.core.database import AsyncSessionLocal
from app.core.exceptions import NotFoundException
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.schemas.agent import (
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
    MessageResponse,
)


def _message_response(message: Message) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        role=message.role,
        content=message.content or "",
        token_count=message.token_count or 0,
        metadata=message.metadata_ or None,
        created_at=message.created_at,
    )


def _conversation_response(
    conversation: Conversation,
    *,
    message_count: int = 0,
    preview: str | None = None,
) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        title=conversation.title,
        status=conversation.status,
        message_count=message_count,
        last_message_preview=preview,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


async def list_conversations(
    user_id: uuid.UUID,
    *,
    page: int = 1,
    page_size: int = 20,
) -> ConversationListResponse:
    async with AsyncSessionLocal() as db:
        base = select(Conversation).where(
            Conversation.user_id == user_id,
            Conversation.is_deleted.is_(False),
        )
        total = (
            await db.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        result = await db.execute(
            base.order_by(Conversation.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        conversations = result.scalars().all()
        items: list[ConversationResponse] = []
        for conversation in conversations:
            msgs = (
                await db.execute(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation.id,
                        Message.is_deleted.is_(False),
                    )
                    .order_by(Message.created_at.desc(), Message.id.desc())
                )
            ).scalars().all()
            preview = next(
                (
                    (m.content or "").strip()[:80]
                    for m in msgs
                    if m.content and m.content.strip()
                ),
                None,
            )
            items.append(
                _conversation_response(
                    conversation,
                    message_count=len(msgs),
                    preview=preview,
                )
            )
        return ConversationListResponse(
            items=items, total=total, page=page, page_size=page_size
        )


async def create_conversation(
    user_id: uuid.UUID, data: ConversationCreateRequest
) -> ConversationResponse:
    async with AsyncSessionLocal() as db:
        conversation = Conversation(
            user_id=user_id,
            title=(data.title or "").strip() or "新会话",
            status="active",
        )
        db.add(conversation)
        await db.commit()
        await db.refresh(conversation)
        return _conversation_response(conversation)


async def get_conversation_detail(
    user_id: uuid.UUID, conversation_id: uuid.UUID
) -> ConversationDetailResponse:
    async with AsyncSessionLocal() as db:
        conversation = (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    Conversation.is_deleted.is_(False),
                )
            )
        ).scalar_one_or_none()
        if conversation is None:
            raise NotFoundException("会话不存在")
        messages = (
            await db.execute(
                select(Message)
                .where(
                    Message.conversation_id == conversation_id,
                    Message.is_deleted.is_(False),
                )
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        ).scalars().all()
        preview = next(
            (m.content.strip()[:80] for m in reversed(messages) if m.content.strip()),
            None,
        )
        base = _conversation_response(
            conversation, message_count=len(messages), preview=preview
        )
        return ConversationDetailResponse(
            **base.model_dump(),
            messages=[_message_response(m) for m in messages],
        )


async def list_messages(
    user_id: uuid.UUID, conversation_id: uuid.UUID
) -> list[MessageResponse]:
    detail = await get_conversation_detail(user_id, conversation_id)
    return detail.messages


async def delete_conversation(
    user_id: uuid.UUID, conversation_id: uuid.UUID
) -> None:
    async with AsyncSessionLocal() as db:
        conversation = (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    Conversation.is_deleted.is_(False),
                )
            )
        ).scalar_one_or_none()
        if conversation is None:
            raise NotFoundException("会话不存在")
        conversation.is_deleted = True
        await db.execute(
            update(Message)
            .where(Message.conversation_id == conversation_id)
            .values(is_deleted=True, updated_at=datetime.now(timezone.utc))
        )
        await db.commit()


async def load_history_messages(conversation_id: uuid.UUID) -> list[Message]:
    """读取按时间正序的持久化消息（用于恢复运行时内存上下文）。"""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.is_deleted.is_(False),
            )
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
        return list(result.scalars().all())


def runtime_history(messages: list[Message]) -> list[dict[str, Any]]:
    """ORM 消息转 OpenAI 风格历史，保留工具调用链但跳过展示用空消息。"""
    history: list[dict[str, Any]] = []
    for m in messages:
        metadata = m.metadata_ or {}
        if m.role == "user":
            history.append({"role": "user", "content": m.content})
        elif m.role == "assistant":
            tool_calls = metadata.get("tool_calls")
            if tool_calls:
                history.append(
                    {"role": "assistant", "content": m.content or None, "tool_calls": tool_calls}
                )
            elif m.content:
                history.append({"role": "assistant", "content": m.content})
        elif m.role == "tool":
            tool_call_id = metadata.get("tool_call_id")
            if tool_call_id:
                history.append(
                    {
                        "role": "tool",
                        "content": m.content,
                        "tool_call_id": tool_call_id,
                        "name": metadata.get("name"),
                    }
                )
    return history


def serialize_new_messages(
    conversation_id: uuid.UUID, new_messages: list[dict[str, Any]]
) -> list[Message]:
    rows: list[Message] = []
    for index, raw in enumerate(new_messages):
        metadata: dict[str, Any] = {}
        for key in ("tool_calls", "tool_call_id", "name"):
            if raw.get(key):
                metadata[key] = raw[key]
        rows.append(
            Message(
                conversation_id=conversation_id,
                role=raw["role"],
                content=raw.get("content") or "",
                token_count=0,
                metadata_=metadata or None,
                created_at=datetime.now(timezone.utc),
            )
        )
    return rows


async def persist_agent_turn(
    conversation_id: uuid.UUID,
    new_messages: list[dict[str, Any]],
    usage: dict[str, int],
) -> bool:
    """持久化一轮 Agent 新增消息；返回会话当前是否仍有效。"""
    async with AsyncSessionLocal() as db:
        conversation = (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.is_deleted.is_(False),
                )
            )
        ).scalar_one_or_none()
        if conversation is None:
            return False
        rows = serialize_new_messages(conversation_id, new_messages)
        if rows:
            first_user = next((r for r in rows if r.role == "user"), None)
            if first_user and conversation.title in (None, "", "新会话"):
                conversation.title = first_user.content.strip().replace("\n", " ")[:50] or "新会话"
            # 汇总本轮 usage 放在最终 assistant 展示消息上，便于审计。
            final_row = next(
                (
                    r
                    for r in reversed(rows)
                    if r.role == "assistant" and (r.content or "").strip() and not r.metadata_
                ),
                None,
            )
            if final_row is not None:
                final_row.token_count = int(usage.get("total_tokens", 0) or 0)
            db.add_all(rows)
            conversation.updated_at = datetime.now(timezone.utc)
        await db.commit()
        return True
