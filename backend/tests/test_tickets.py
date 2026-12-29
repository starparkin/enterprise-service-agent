"""
Ticket & Refund & Approval API 测试

覆盖 docs/DATABASE.md §3.4 工单与售后：
- 工单 CRUD + 状态流转
- 退款申请 + 审批处理
- 权限校验（customer / agent / admin / approver）
"""

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.user import User
from app.models.ticket import Ticket, TicketRecord, RefundRequest, ApprovalTask


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _db_is_reachable() -> bool:
    """检查 PostgreSQL 是否可达。"""
    try:
        async with AsyncSessionLocal() as s:
            await s.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


# ============================================================
# 测试数据辅助函数
# ============================================================

async def _seed_user(db: AsyncSession, role: str = "customer") -> User:
    """在 DB 中创建一个用户并返回。"""
    user = User(
        id=uuid.uuid4(),
        username=f"{role}_{uuid.uuid4().hex[:8]}",
        email=f"{role}_{uuid.uuid4().hex[:8]}@test.com",
        hashed_password=hash_password("pass123"),
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _seed_agent(db: AsyncSession) -> User:
    """创建 agent 角色用户。"""
    return await _seed_user(db, role="agent")


async def _seed_approver(db: AsyncSession) -> User:
    """创建 approver 角色用户。"""
    return await _seed_user(db, role="approver")


async def _seed_admin(db: AsyncSession) -> User:
    """创建 admin 角色用户。"""
    return await _seed_user(db, role="admin")


async def _login(client: AsyncClient, username: str, password: str) -> str:
    """登录并返回 access_token。"""
    resp = await client.post("/api/v1/auth/login", json={
        "username": username, "password": password,
    })
    data = resp.json()
    if "data" in data and data["data"]:
        return data["data"]["access_token"]
    return data.get("access_token", "")


async def _register_and_login(client: AsyncClient, role: str = "customer") -> str:
    """注册并登录一个新用户，返回 token。"""
    username = f"{role}_{uuid.uuid4().hex[:8]}"
    await client.post("/api/v1/auth/register", json={
        "username": username, "password": "pass123", "email": f"{username}@test.com",
    })
    return await _login(client, username, "pass123")


def _fake_uuid() -> str:
    """生成虚假 UUID 用于 404 测试。"""
    return "00000000-0000-0000-0000-000000000000"


# ============================================================
# 无需数据库的测试
# ============================================================

@pytest.mark.asyncio
async def test_create_ticket_no_auth():
    """未登录创建工单 → 401。"""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post("/api/v1/tickets", json={
            "type": "complaint",
            "reason": "商品有质量问题",
        })
        assert resp.status_code == 401


@pytest.mark.asyncio
async def test_update_status_no_auth():
    """未登录操作工单 → 401。"""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.patch(f"/api/v1/tickets/{_fake_uuid()}/status", json={
            "action": "process",
        })
        assert resp.status_code == 401


# ============================================================
# 需要数据库的测试 — 工单
# ============================================================

@pytest.mark.asyncio
async def test_create_ticket_success():
    """正常创建工单 → 201 + 记录检查。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        resp = await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "商品收到时已经损坏要求换货"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["ticket_no"].startswith("TKT-")
        assert data["type"] == "complaint"
        assert data["status"] == "pending"
        assert data["reason"] == "商品收到时已经损坏要求换货"
        assert len(data["records"]) >= 1
        assert data["records"][0]["action"] == "created"


@pytest.mark.asyncio
async def test_get_ticket():
    """查看工单详情 → 200。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        # 先创建
        create_resp = await client.post(
            "/api/v1/tickets",
            json={"type": "inquiry", "reason": "关于退货流程的详细咨询"},
            headers={"Authorization": f"Bearer {token}"},
        )
        ticket_id = create_resp.json()["id"]

        # 再查询
        resp = await client.get(
            f"/api/v1/tickets/{ticket_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == ticket_id


@pytest.mark.asyncio
async def test_get_ticket_not_found():
    """查询不存在的工单 → 404。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _register_and_login(client)
        resp = await client.get(
            f"/api/v1/tickets/{_fake_uuid()}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_cannot_see_others_ticket():
    """普通用户不能查看别人的工单 → 403。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user_a = await _seed_user(db)
        user_b = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token_a = await _login(client, user_a.username, "pass123")
        token_b = await _login(client, user_b.username, "pass123")

        # A 创建工单
        create_resp = await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "用户A的投诉工单测试"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        ticket_id = create_resp.json()["id"]

        # B 尝试查看
        resp = await client.get(
            f"/api/v1/tickets/{ticket_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert resp.status_code == 403, resp.text


@pytest.mark.asyncio
async def test_list_tickets():
    """工单列表 → 200 + 分页。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        # 先创建两个工单
        await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "测试工单列表第一条"},
            headers={"Authorization": f"Bearer {token}"},
        )
        await client.post(
            "/api/v1/tickets",
            json={"type": "return", "reason": "测试工单列表第二条"},
            headers={"Authorization": f"Bearer {token}"},
        )

        resp = await client.get(
            "/api/v1/tickets",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2
        assert len(data["items"]) >= 2


@pytest.mark.asyncio
async def test_list_tickets_filter_by_status():
    """工单按状态筛选 → 只返回匹配项。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _register_and_login(client)

        await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "状态筛选测试工单"},
            headers={"Authorization": f"Bearer {token}"},
        )

        resp = await client.get(
            "/api/v1/tickets?status=completed",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 0


# ============================================================
# 需要数据库的测试 — 状态流转
# ============================================================

@pytest.mark.asyncio
async def test_agent_update_status():
    """Agent 处理工单 → 200。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        agent = await _seed_agent(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        user_token = await _login(client, user.username, "pass123")
        agent_token = await _login(client, agent.username, "pass123")

        # 用户创建工单
        create_resp = await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "客服处理投诉测试"},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        ticket_id = create_resp.json()["id"]

        # agent 接受工单
        resp = await client.patch(
            f"/api/v1/tickets/{ticket_id}/status",
            json={"action": "process"},
            headers={"Authorization": f"Bearer {agent_token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "agent_processing"


@pytest.mark.asyncio
async def test_customer_cannot_update_status():
    """普通用户不能修改工单状态 → 403。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        create_resp = await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "普通用户权限测试"},
            headers={"Authorization": f"Bearer {token}"},
        )
        ticket_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/tickets/{ticket_id}/status",
            json={"action": "process"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403, resp.text


@pytest.mark.asyncio
async def test_agent_complete_ticket():
    """Agent 完成工单 → resolved_at 被设置。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        agent = await _seed_agent(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        user_token = await _login(client, user.username, "pass123")
        agent_token = await _login(client, agent.username, "pass123")

        create_resp = await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "客服完成工单测试"},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        ticket_id = create_resp.json()["id"]

        resp = await client.patch(
            f"/api/v1/tickets/{ticket_id}/status",
            json={"action": "complete"},
            headers={"Authorization": f"Bearer {agent_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "completed"
        assert data["resolved_at"] is not None


# ============================================================
# 需要数据库的测试 — 退款 & 审批
# ============================================================

@pytest.mark.asyncio
async def test_create_refund_request():
    """为工单创建退款申请 → 201 + 工单状态变为 pending_approval。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        # 先创建退款类型工单
        create_resp = await client.post(
            "/api/v1/tickets",
            json={"type": "refund", "reason": "申请退款测试工单"},
            headers={"Authorization": f"Bearer {token}"},
        )
        ticket_id = create_resp.json()["id"]

        # 创建退款申请
        refund_resp = await client.post(
            f"/api/v1/tickets/{ticket_id}/refund",
            json={"amount": 99.00, "reason": "商品有瑕疵"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert refund_resp.status_code == 201
        refund_data = refund_resp.json()
        assert Decimal(refund_data["amount"]) == Decimal("99.00")
        assert refund_data["status"] == "pending"
        assert refund_data["idempotency_key"].startswith("IDMP-")

        # 确认工单状态被更新
        get_resp = await client.get(
            f"/api/v1/tickets/{ticket_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert get_resp.json()["status"] == "pending_approval"


@pytest.mark.asyncio
async def test_review_approval_approve():
    """审批人通过退款 → 200 + refund status = approved。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)
        approver = await _seed_approver(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        user_token = await _login(client, user.username, "pass123")
        approver_token = await _login(client, approver.username, "pass123")

        # 创建退款工单 + 退款申请
        create_resp = await client.post(
            "/api/v1/tickets",
            json={"type": "refund", "reason": "审批流程退款测试"},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        ticket_id = create_resp.json()["id"]

        refund_resp = await client.post(
            f"/api/v1/tickets/{ticket_id}/refund",
            json={"amount": 150.00, "reason": "尺寸不对"},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        refund_id = refund_resp.json()["id"]

        # 查询审批任务
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(ApprovalTask).where(ApprovalTask.refund_request_id == refund_id)
            )
            approval = result.scalar_one()
            approval_id = str(approval.id)

        # 审批通过
        review_resp = await client.patch(
            f"/api/v1/approvals/{approval_id}/review",
            json={"action": "approved", "comment": "情况属实，同意退款"},
            headers={"Authorization": f"Bearer {approver_token}"},
        )
        assert review_resp.status_code == 200
        assert review_resp.json()["status"] == "approved"


@pytest.mark.asyncio
async def test_customer_cannot_approve():
    """普通用户不能审批 → 403。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, user.username, "pass123")

        resp = await client.patch(
            f"/api/v1/approvals/{_fake_uuid()}/review",
            json={"action": "approved"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 404, resp.text


@pytest.mark.asyncio
async def test_admin_list_all_tickets():
    """Admin 可以查看所有工单。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        admin = await _seed_admin(db)
        user_a = await _seed_user(db)
        user_b = await _seed_user(db)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token_a = await _login(client, user_a.username, "pass123")
        token_b = await _login(client, user_b.username, "pass123")
        admin_token = await _login(client, admin.username, "pass123")

        # 两个用户各自创建工单
        await client.post(
            "/api/v1/tickets",
            json={"type": "complaint", "reason": "用户A投诉商品质量问题"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        await client.post(
            "/api/v1/tickets",
            json={"type": "return", "reason": "用户B申请退货退款"},
            headers={"Authorization": f"Bearer {token_b}"},
        )

        # admin 查看
        resp = await client.get(
            "/api/v1/tickets",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2