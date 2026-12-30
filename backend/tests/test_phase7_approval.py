"""
Phase 7 新增功能测试：审批查询 / 退款幂等 / 审批超时

覆盖：
- GET  /api/v1/approvals          （分页、状态筛选、RBAC）
- POST /api/v1/tickets/{id}/refund （idempotency_key 去重）
- ApprovalTask.expires_at           （创建时默认 72h；过期自动标记 expired）
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text, select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.user import User
from app.models.ticket import ApprovalTask, RefundRequest


# ============================================================
# 辅助函数（与 test_tickets.py 风格一致）
# ============================================================

@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _db_is_reachable() -> bool:
    try:
        async with AsyncSessionLocal() as s:
            await s.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _seed_user(db, role: str = "customer") -> User:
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


async def _login(client: AsyncClient, username: str, password: str) -> str:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    data = resp.json()
    if "data" in data and data["data"]:
        return data["data"]["access_token"]
    return data.get("access_token", "")


async def _create_refund_ticket(client: AsyncClient, token: str) -> str:
    """创建一张退款类型工单，返回 ticket_id（不创建退款申请）。"""
    create_resp = await client.post(
        "/api/v1/tickets",
        json={"type": "refund", "reason": "Phase7 退款测试工单"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert create_resp.status_code == 201, create_resp.text
    return create_resp.json()["id"]


async def _post_refund(
    client: AsyncClient,
    token: str,
    ticket_id: str,
    idempotency_key: str | None = None,
) -> dict:
    """为指定工单提交退款申请，断言 201 并返回响应 JSON。"""
    payload: dict = {"amount": 88.00, "reason": "Phase7 退款测试"}
    if idempotency_key:
        payload["idempotency_key"] = idempotency_key
    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/refund",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_refund(client: AsyncClient, token: str) -> tuple[str, str]:
    """创建退款工单 + 退款申请，返回 (ticket_id, refund_id)。"""
    ticket_id = await _create_refund_ticket(client, token)
    refund = await _post_refund(client, token, ticket_id)
    return ticket_id, refund["id"]


async def _get_approval(refund_id: str) -> ApprovalTask:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(ApprovalTask).where(ApprovalTask.refund_request_id == uuid.UUID(refund_id))
        )
        return result.scalar_one()


async def _find_in_approval_list(
    client: AsyncClient,
    token: str,
    approval_id: str,
    status: str | None = None,
) -> dict | None:
    """分页遍历审批列表，返回指定 id 的审批项；找不到返回 None。"""
    page = 1
    while True:
        url = f"/api/v1/approvals?page={page}&page_size=100"
        if status:
            url += f"&status={status}"
        resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        for item in data["items"]:
            if item["id"] == approval_id:
                return item
        if page * data["page_size"] >= data["total"]:
            return None
        page += 1


# ============================================================
# 无需数据库
# ============================================================

@pytest.mark.asyncio
async def test_list_approvals_no_auth():
    """未登录查询审批列表 → 401。"""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/approvals")
        assert resp.status_code == 401


# ============================================================
# 审批查询
# ============================================================

@pytest.mark.asyncio
async def test_list_approvals_approver_sees_pending_with_expires_at():
    """审批员查询待审批列表 → 能看到新建任务，且 expires_at 约为 72h 后。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        customer = await _seed_user(db, role="customer")
        approver = await _seed_user(db, role="approver")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        customer_token = await _login(client, customer.username, "pass123")
        approver_token = await _login(client, approver.username, "pass123")

        _, refund_id = await _create_refund(client, customer_token)
        approval = await _get_approval(refund_id)
        approval_id = str(approval.id)

        item = await _find_in_approval_list(
            client, approver_token, approval_id, status="pending"
        )
        assert item is not None, "审批员应能在待审批列表中看到新建任务"
        assert item["status"] == "pending"
        assert item["refund_request_id"] == refund_id
        assert item["approver_id"] is None
        assert item["expires_at"] is not None

        expires_at = datetime.fromisoformat(item["expires_at"])
        delta = expires_at - datetime.now(timezone.utc)
        assert timedelta(hours=71) < delta < timedelta(hours=73), (
            f"expires_at 应约为 72h 后，实际差 {delta}"
        )


@pytest.mark.asyncio
async def test_list_approvals_response_shape():
    """审批列表返回结构：items/total/page/page_size，分页参数生效。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        approver = await _seed_user(db, role="approver")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        approver_token = await _login(client, approver.username, "pass123")

        resp = await client.get(
            "/api/v1/approvals?page=1&page_size=1",
            headers={"Authorization": f"Bearer {approver_token}"},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert {"items", "total", "page", "page_size"} <= set(data.keys())
        assert data["page"] == 1
        assert data["page_size"] == 1
        assert isinstance(data["total"], int)
        assert len(data["items"]) <= 1


@pytest.mark.asyncio
async def test_list_approvals_status_filter():
    """按 status 筛选 → 只返回匹配状态的审批任务。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        customer = await _seed_user(db, role="customer")
        approver = await _seed_user(db, role="approver")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        customer_token = await _login(client, customer.username, "pass123")
        approver_token = await _login(client, approver.username, "pass123")

        _, refund_id = await _create_refund(client, customer_token)
        approval = await _get_approval(refund_id)
        approval_id = str(approval.id)

        # 审批通过
        review_resp = await client.patch(
            f"/api/v1/approvals/{approval_id}/review",
            json={"action": "approved", "comment": "同意退款"},
            headers={"Authorization": f"Bearer {approver_token}"},
        )
        assert review_resp.status_code == 200, review_resp.text
        assert review_resp.json()["status"] == "approved"
        assert review_resp.json()["expires_at"] is not None

        # approved 筛选应包含它
        approved_item = await _find_in_approval_list(
            client, approver_token, approval_id, status="approved"
        )
        assert approved_item is not None
        assert approved_item["status"] == "approved"

        # pending 筛选不应包含它
        pending_item = await _find_in_approval_list(
            client, approver_token, approval_id, status="pending"
        )
        assert pending_item is None


@pytest.mark.asyncio
async def test_list_approvals_rbac_customer_only_own():
    """普通用户只能看到自己工单的审批；审批员能看到全部。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        user_a = await _seed_user(db, role="customer")
        user_b = await _seed_user(db, role="customer")
        approver = await _seed_user(db, role="approver")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token_a = await _login(client, user_a.username, "pass123")
        token_b = await _login(client, user_b.username, "pass123")
        approver_token = await _login(client, approver.username, "pass123")

        _, refund_a = await _create_refund(client, token_a)
        approval_a_id = str((await _get_approval(refund_a)).id)

        # A 能看到自己的
        assert await _find_in_approval_list(client, token_a, approval_a_id) is not None

        # B 看不到 A 的
        assert await _find_in_approval_list(client, token_b, approval_a_id) is None

        # 审批员能看到 A 的
        assert await _find_in_approval_list(client, approver_token, approval_a_id) is not None


# ============================================================
# 退款幂等
# ============================================================

@pytest.mark.asyncio
async def test_refund_idempotency_key_dedup():
    """相同 idempotency_key 重复提交 → 返回同一条退款记录，不重复创建。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        customer = await _seed_user(db, role="customer")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, customer.username, "pass123")
        ticket_id = await _create_refund_ticket(client, token)

        idem_key = f"TEST-IDEM-{uuid.uuid4().hex[:12]}"
        first = await _post_refund(client, token, ticket_id, idempotency_key=idem_key)
        assert first["idempotency_key"] == idem_key
        assert first["status"] == "pending"

        second = await _post_refund(client, token, ticket_id, idempotency_key=idem_key)
        assert second["id"] == first["id"], "相同幂等键应返回同一退款记录"
        assert second["idempotency_key"] == idem_key

        # 数据库里只应存在一条该幂等键的退款记录
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(RefundRequest).where(RefundRequest.idempotency_key == idem_key)
            )
            rows = result.scalars().all()
            assert len(rows) == 1, f"期望 1 条退款记录，实际 {len(rows)} 条"


@pytest.mark.asyncio
async def test_refund_idempotency_key_returns_existing_across_tickets():
    """同一幂等键再次提交（另一张工单）→ 直接返回原退款记录。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        customer = await _seed_user(db, role="customer")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, customer.username, "pass123")

        idem_key = f"TEST-IDEM-{uuid.uuid4().hex[:12]}"

        ticket_a = await _create_refund_ticket(client, token)
        refund_a = await _post_refund(client, token, ticket_a, idempotency_key=idem_key)

        ticket_b = await _create_refund_ticket(client, token)
        refund_b = await _post_refund(client, token, ticket_b, idempotency_key=idem_key)

        assert refund_b["id"] == refund_a["id"], "相同幂等键应返回同一个退款记录"
        assert refund_b["ticket_id"] == refund_a["ticket_id"]


@pytest.mark.asyncio
async def test_refund_without_idempotency_key_generates_one():
    """不传 idempotency_key → 自动生成 IDMP- 前缀的幂等键。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        customer = await _seed_user(db, role="customer")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, customer.username, "pass123")
        ticket_id = await _create_refund_ticket(client, token)
        refund = await _post_refund(client, token, ticket_id)
        assert refund["idempotency_key"].startswith("IDMP-")


# ============================================================
# 审批超时
# ============================================================

@pytest.mark.asyncio
async def test_approval_expiry_default_72h():
    """创建退款后，审批任务 expires_at 默认约 72 小时。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        customer = await _seed_user(db, role="customer")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        token = await _login(client, customer.username, "pass123")
        _, refund_id = await _create_refund(client, token)

    approval = await _get_approval(refund_id)
    assert approval.expires_at is not None
    delta = approval.expires_at - datetime.now(timezone.utc)
    assert timedelta(hours=71) < delta < timedelta(hours=73), (
        f"expires_at 应约为 72h 后，实际差 {delta}"
    )


@pytest.mark.asyncio
async def test_expired_approval_auto_marked_on_list():
    """过期 pending 审批 → 查询列表时自动标记为 expired；且不可再审批。"""
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")

    async with AsyncSessionLocal() as db:
        customer = await _seed_user(db, role="customer")
        approver = await _seed_user(db, role="approver")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        customer_token = await _login(client, customer.username, "pass123")
        approver_token = await _login(client, approver.username, "pass123")

        _, refund_id = await _create_refund(client, customer_token)
        approval = await _get_approval(refund_id)
        approval_id = str(approval.id)

        # 手动把 expires_at 改成已过期
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(ApprovalTask).where(ApprovalTask.id == approval.id)
            )
            row = result.scalar_one()
            row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
            await db.commit()

        # 触发查询 → 自动过期
        expired_item = await _find_in_approval_list(
            client, approver_token, approval_id, status="expired"
        )
        assert expired_item is not None, "过期审批应被自动标记为 expired 并出现在 expired 筛选中"
        assert expired_item["status"] == "expired"

        # pending 筛选不应包含它
        assert await _find_in_approval_list(
            client, approver_token, approval_id, status="pending"
        ) is None

        # 确认数据库状态
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(ApprovalTask).where(ApprovalTask.id == approval.id)
            )
            assert result.scalar_one().status == "expired"

        # 过期后不可再审批
        review_resp = await client.patch(
            f"/api/v1/approvals/{approval_id}/review",
            json={"action": "approved", "comment": "过期后审批"},
            headers={"Authorization": f"Bearer {approver_token}"},
        )
        assert review_resp.status_code == 400, review_resp.text
