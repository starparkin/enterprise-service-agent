"""智能客服会话、Agent 对话与执行监控的响应模型。"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(None, max_length=256, description="会话标题")


class ConversationResponse(BaseModel):
    id: uuid.UUID
    title: str | None
    status: str
    message_count: int = 0
    last_message_preview: str | None = None
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    total: int
    page: int
    page_size: int


class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    token_count: int = 0
    metadata: dict[str, Any] | None = None
    created_at: datetime


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse] = []


class AgentChatRequest(BaseModel):
    conversation_id: uuid.UUID | None = Field(None, description="会话 ID，不传则自动创建")
    message: str = Field(..., min_length=1, max_length=4000, description="用户消息")


class ToolCallResponse(BaseModel):
    id: uuid.UUID
    tool_name: str
    arguments: dict[str, Any] | None = None
    result: Any = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None


class AgentRunResponse(BaseModel):
    id: uuid.UUID
    ticket_id: uuid.UUID | None = None
    conversation_id: str | None = None
    user_id: str | None = None
    message: str | None = None
    status: str
    input: dict[str, Any] | None = None
    output: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    token_usage: dict[str, Any] | None = None
    tool_calls: list[ToolCallResponse] = []
    created_at: datetime


class AgentRunListResponse(BaseModel):
    items: list[AgentRunResponse]
    total: int
    page: int
    page_size: int


class TodayStats(BaseModel):
    total_runs: int
    successful_runs: int
    failed_runs: int
    interrupted_runs: int
    running_runs: int
    success_rate: float
    avg_duration_ms: int


class TokenUsageStats(BaseModel):
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    total_cost_usd: float


class ToolUsageItem(BaseModel):
    name: str
    count: int


class ToolStats(BaseModel):
    total: int
    top_tools: list[ToolUsageItem]


class MonitoringStatsResponse(BaseModel):
    today: TodayStats
    token_usage: TokenUsageStats
    tool_calls: ToolStats


class CostsResponse(TokenUsageStats):
    pricing_configured: bool = False
    note: str = "尚未配置模型单价，total_cost_usd 为 0，不代表免费。"


class TrajectoryStep(BaseModel):
    index: int
    type: str
    title: str
    detail: str | None = None
    status: str
    timestamp: datetime | None = None
    duration_ms: int | None = None


class TrajectoryResponse(BaseModel):
    agent_run_id: uuid.UUID
    status: str
    steps: list[TrajectoryStep]
