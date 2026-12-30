"""会话管理 API（仅会话所属用户可访问）。"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.agent import (
    ConversationCreateRequest,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
    MessageResponse,
)
from app.services import agent_conversation as conversation_service

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
):
    return await conversation_service.list_conversations(
        user.id, page=page, page_size=page_size
    )


@router.post("", status_code=201, response_model=ConversationResponse)
async def create_conversation(
    data: ConversationCreateRequest,
    user: User = Depends(get_current_user),
):
    return await conversation_service.create_conversation(user.id, data)


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
):
    return await conversation_service.get_conversation_detail(user.id, conversation_id)


@router.delete("/{conversation_id}")
async def delete_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
):
    await conversation_service.delete_conversation(user.id, conversation_id)
    return {"deleted": True}


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
async def list_messages(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
):
    return await conversation_service.list_messages(user.id, conversation_id)
