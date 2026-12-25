"""
Models — package init

导入所有模型类，使 Alembic 能通过 `Base.metadata` 发现全部表。

用法：
    from app.models import User, Product, Order, Ticket, ...
"""

from app.models.base import BaseModel
from app.models.user import User
from app.models.product import Product, ReturnPolicy
from app.models.order import Order, OrderItem, Logistics
from app.models.ticket import Ticket, TicketRecord, RefundRequest, ApprovalTask
from app.models.knowledge import KnowledgeBase, Document, DocumentChunk
from app.models.agent import AgentRun, ToolCall
from app.models.conversation import Conversation, Message
from app.models.evaluation import EvaluationCase, EvaluationResult

__all__ = [
    # base
    "BaseModel",
    # user
    "User",
    # product
    "Product",
    "ReturnPolicy",
    # order
    "Order",
    "OrderItem",
    "Logistics",
    # ticket
    "Ticket",
    "TicketRecord",
    "RefundRequest",
    "ApprovalTask",
    # knowledge
    "KnowledgeBase",
    "Document",
    "DocumentChunk",
    # agent
    "AgentRun",
    "ToolCall",
    # conversation
    "Conversation",
    "Message",
    # evaluation
    "EvaluationCase",
    "EvaluationResult",
]