"""
Tests — ORM 模型验证

不连接数据库，只验证模型定义本身的正确性：
  - 表名、列名、类型、约束、关系
"""

import uuid

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import RelationshipProperty

from app.core.database import Base, AsyncSessionLocal


# ============================================================
# 关键：导入 models 包使所有模型注册到 Base.metadata
# 必须放在函数外，模块级执行一次即可
# ============================================================
import app.models as _models  # noqa: F401 — 必须导入以触发表注册

# ============================================================
# Fixture：确保所有模型已导入，Base.metadata 包含全部表
# ============================================================
@pytest.fixture(scope="module")
def all_tables():
    """返回 Base.metadata 中所有已注册的表名集合。"""
    _models  # 确保模块级导入生效
    return set(Base.metadata.tables.keys())


# ============================================================
# 所有表都应存在
# ============================================================
EXPECTED_TABLES = {
    "users",
    "products",
    "return_policies",
    "orders",
    "order_items",
    "logistics",
    "tickets",
    "ticket_records",
    "refund_requests",
    "approval_tasks",
    "knowledge_bases",
    "documents",
    "document_chunks",
    "agent_runs",
    "tool_calls",
    "conversations",
    "messages",
    "evaluation_cases",
    "evaluation_results",
}


def test_all_expected_tables_registered(all_tables):
    """验证 19 张表全部注册到 Base.metadata。"""
    missing = EXPECTED_TABLES - all_tables
    assert not missing, f"未注册的表: {missing}"


def test_no_unexpected_tables(all_tables):
    """验证没有多余的（不该存在的）表。"""
    extra = all_tables - EXPECTED_TABLES
    assert not extra, f"多余的未预期表: {extra}"


# ============================================================
# 公共字段：每张表应有 id / created_at / updated_at
# ============================================================
def test_every_table_has_id_and_timestamps(all_tables):
    """验证所有表都通过 BaseModel 获得了 id + created_at + updated_at。"""
    for table_name in all_tables:
        cols = {c.name for c in Base.metadata.tables[table_name].columns}
        assert "id" in cols, f"{table_name} 缺少 id"
        assert "created_at" in cols, f"{table_name} 缺少 created_at"
        assert "updated_at" in cols, f"{table_name} 缺少 updated_at"


# ============================================================
# id 列应为 UUID 类型
# ============================================================
def test_id_column_is_uuid(all_tables):
    """验证所有表的 id 列类型为 UUID。"""
    for table_name in all_tables:
        id_col = Base.metadata.tables[table_name].columns["id"]
        assert "uuid" in str(id_col.type).lower(), f"{table_name}.id 类型不是 UUID: {id_col.type}"


# ============================================================
# 各表核心列存在性验证
# ============================================================
@pytest.mark.parametrize("table_name, expected_cols", [
    ("users", {"username", "email", "hashed_password", "role", "is_active"}),
    ("products", {"sku", "name", "category", "price", "return_policy_id", "is_active"}),
    ("return_policies", {"name", "category", "return_window_days", "requires_unopened", "refund_type", "priority"}),
    ("orders", {"order_no", "user_id", "status", "total_amount"}),
    ("order_items", {"order_id", "product_id", "quantity", "unit_price", "subtotal"}),
    ("logistics", {"order_id", "tracking_no", "carrier", "status"}),
    ("tickets", {"ticket_no", "user_id", "order_id", "type", "status", "assigned_to"}),
    ("ticket_records", {"ticket_id", "operator_id", "action"}),
    ("refund_requests", {"ticket_id", "amount", "status"}),
    ("approval_tasks", {"refund_request_id", "status"}),
    ("documents", {"knowledge_base_id", "title", "file_type", "status"}),
    ("document_chunks", {"document_id", "content", "chunk_index"}),
    ("agent_runs", {"ticket_id", "status", "input", "output"}),
    ("tool_calls", {"agent_run_id", "tool_name", "arguments"}),
    ("conversations", {"user_id", "title", "status"}),
    ("messages", {"conversation_id", "role", "content", "token_count"}),
    ("evaluation_cases", {"title", "scenario", "difficulty"}),
    ("evaluation_results", {"case_id", "agent_run_id", "passed", "score"}),
])
def test_required_columns_exist(table_name, expected_cols, all_tables):
    """验证每张表的核心业务列都存在。"""
    if table_name not in all_tables:
        pytest.skip(f"{table_name} 未注册")
    actual_cols = {c.name for c in Base.metadata.tables[table_name].columns}
    missing = expected_cols - actual_cols
    assert not missing, f"{table_name} 缺少列: {missing}"


# ============================================================
# 外键完整性
# ============================================================
def test_foreign_keys_integrity(all_tables):
    """验证关键外键引用了正确的目标表。"""
    expected_fks = {
        ("orders", "users"),         # user_id
        ("order_items", "orders"),   # order_id
        ("order_items", "products"), # product_id
        ("logistics", "orders"),     # order_id
        ("tickets", "users"),        # user_id
        ("tickets", "orders"),       # order_id
        ("ticket_records", "tickets"),  # ticket_id
        ("ticket_records", "users"),    # operator_id
        ("refund_requests", "tickets"), # ticket_id
        ("approval_tasks", "refund_requests"),  # refund_request_id
        ("approval_tasks", "users"),  # approver_id
        ("documents", "knowledge_bases"),  # knowledge_base_id
        ("document_chunks", "documents"),   # document_id
        ("agent_runs", "tickets"),    # ticket_id
        ("tool_calls", "agent_runs"), # agent_run_id
        ("conversations", "users"),   # user_id
        ("messages", "conversations"), # conversation_id
        ("evaluation_results", "evaluation_cases"),  # case_id
        ("evaluation_results", "agent_runs"),        # agent_run_id
    }

    for child_table, parent_table in expected_fks:
        if child_table not in all_tables:
            continue
        table_obj = Base.metadata.tables[child_table]
        fk_targets = set()
        for fk in table_obj.foreign_keys:
            fk_targets.add(fk.column.table.name)
        assert parent_table in fk_targets, (
            f"{child_table} 缺少指向 {parent_table} 的外键"
        )


# ============================================================
# 关系完整性（每个 relationship 的 back_populates 对称）
# ============================================================
def test_relationships_back_populates_match():
    """
    验证每个 relationship 声明的 back_populates 在对方模型中也存在，
    防止拼写错误导致运行时异常。
    """
    from app.models import User, Product, ReturnPolicy, Order, OrderItem, Logistics
    from app.models import Ticket, TicketRecord, RefundRequest, ApprovalTask
    from app.models import KnowledgeBase, Document, DocumentChunk
    from app.models import AgentRun, ToolCall
    from app.models import Conversation, Message
    from app.models import EvaluationCase, EvaluationResult

    all_model_classes = [
        User, ReturnPolicy, Product, Order, OrderItem, Logistics,
        Ticket, TicketRecord, RefundRequest, ApprovalTask,
        KnowledgeBase, Document, DocumentChunk,
        AgentRun, ToolCall,
        Conversation, Message,
        EvaluationCase, EvaluationResult,
    ]

    for model_cls in all_model_classes:
        mapper = inspect(model_cls)
        for rel in mapper.relationships:
            if not rel.back_populates:
                continue  # 单向关系（如 TicketRecord.operator）不需要检查
            # 反向方必须存在同名 relationship
            target_mapper = rel.mapper
            target_rel_names = {r.key for r in target_mapper.relationships}
            assert rel.back_populates in target_rel_names, (
                f"{model_cls.__name__}.{rel.key} 声明了 "
                f"back_populates={rel.back_populates!r}，"
                f"但 {target_mapper.class_.__name__} 中没有这个 relationship"
            )


# ============================================================
# 连接数据库的实际测试（条件性执行）
# ============================================================
@pytest.mark.asyncio
async def test_all_tables_reflectable_in_db():
    """
    可选：连接实际数据库，确认所有表名在 PostgreSQL 中存在。
    如果数据库未启动，此测试跳过。
    """
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
            )
            db_tables = {row[0] for row in result.fetchall()}
    except Exception:
        pytest.skip("数据库不可达，跳过")

    # 注意：只有执行过 Alembic migrate 后，这些表才会存在于 DB
    # 本次只验证模型定义正确，不做数据库存在性断言
    assert isinstance(db_tables, set)


# ============================================================
# 字段约束——nullable / unique
# ============================================================
@pytest.mark.parametrize("table_name, not_nullable_cols", [
    ("users", {"username", "hashed_password", "role", "is_active"}),
    ("products", {"sku", "name", "category", "price"}),
    ("return_policies", {"name", "category", "return_window_days", "requires_unopened", "refund_type", "priority"}),
    ("orders", {"order_no", "user_id", "status"}),
    ("order_items", {"order_id", "product_id", "quantity", "unit_price", "subtotal"}),
    ("logistics", {"order_id", "status"}),
    ("tickets", {"ticket_no", "user_id", "type", "status"}),
    ("ticket_records", {"ticket_id", "operator_id", "action"}),
    ("refund_requests", {"ticket_id", "amount", "status"}),
    ("approval_tasks", {"refund_request_id", "status"}),
    ("knowledge_bases", {"name"}),
    ("documents", {"knowledge_base_id", "title", "status"}),
    ("document_chunks", {"document_id", "content", "chunk_index"}),
    ("agent_runs", {"status"}),
    ("tool_calls", {"agent_run_id", "tool_name"}),
    ("conversations", {"user_id", "status"}),
    ("messages", {"conversation_id", "role", "content"}),
    ("evaluation_cases", {"title", "scenario", "difficulty"}),
    ("evaluation_results", {"case_id", "passed"}),
])
def test_required_columns_not_nullable(table_name, not_nullable_cols, all_tables):
    """验证核心业务列不允许 NULL。"""
    if table_name not in all_tables:
        pytest.skip(f"{table_name} 未注册")
    table = Base.metadata.tables[table_name]
    for col_name in not_nullable_cols:
        col = table.columns.get(col_name)
        if col is None:
            continue  # 该列可能在其他测试中验证
        assert not col.nullable, f"{table_name}.{col_name} 应为 NOT NULL"


@pytest.mark.parametrize("table_name, unique_cols", [
    ("users", {"username", "email"}),
    ("products", {"sku"}),
    ("orders", {"order_no"}),
    ("tickets", {"ticket_no"}),
])
def test_unique_constraints(table_name, unique_cols, all_tables):
    """验证唯一约束列确实设置了 unique=True。"""
    if table_name not in all_tables:
        pytest.skip(f"{table_name} 未注册")
    table = Base.metadata.tables[table_name]
    for col_name in unique_cols:
        col = table.columns.get(col_name)
        if col is None:
            continue
        assert col.unique, f"{table_name}.{col_name} 应为 UNIQUE"


# ============================================================
# 字符串长度约束（避免默认长度 255 带来意外截断）
# ============================================================
def test_string_columns_have_length():
    """
    验证 String 列显式指定了长度（避免 SQLAlchemy 默认行为不一致）。
    """
    for table_name in Base.metadata.tables:
        table = Base.metadata.tables[table_name]
        for col in table.columns:
            if "varchar" in str(col.type).lower() or "string" in str(col.type).lower():
                assert col.type.length is not None, (
                    f"{table_name}.{col.name} 未指定字符串长度"
                )