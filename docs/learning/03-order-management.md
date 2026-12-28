# 3.2：订单管理 CRUD — 多表事务与状态机

> 学完这一节你应能：
> 1. 独立实现一个多表事务写入（订单 + 明细 + 金额汇总）
> 2. 理解快照模式（Snapshot Pattern）及为什么订单要保存单价
> 3. 理解 `flush()` vs `commit()` 的作用
> 4. 实现一个带状态机的审批流转（pending → paid → shipped → delivered）
> 5. 区分 Flat 响应（`OrderResponse`）和 Wrapped 响应（`{code, data}`）

---

## 一、架构位置

```
client → api/orders.py → services/order.py → models/order.py
              ↑                  ↑                 ├── Order
         schemas/             services/            ├── OrderItem
         order.py            product.py            └── Logistics
```

三张表的操作集中在一个 Service 方法中，**一个事务写所有表**。

---

## 二、快照模式（Snapshot Pattern）

### 2.1 为什么 order_items 不通过外键查询价格？

```
❌ 错误设计
OrderItem.product_id → products.price（实时关联）

✅ 正确设计  
OrderItem.unit_price = 下单时的 products.price（快照）
```

**如果没有快照**：三个月后商品降价 200 元，老订单查明细时显示的也是新价格——用户可能要求退还差价，引发纠纷。

```python
# service 中的快照实现
for item_data in data.items:
    product = products[item_data.product_id]
    unit_price = product.price           # 锁定当前价格
    subtotal = unit_price * item_data.quantity

    order_item = OrderItem(
        order_id=order.id,
        product_id=item_data.product_id,
        unit_price=unit_price,           # ← 存快照
        subtotal=subtotal,
    )
```

`unit_price` 写在 `order_items` 表中，未来不管 `products.price` 怎么变，历史订单的价格永远不变。

**面试要点**：快照模式在电商中普遍存在——订单金额、收货地址、税率都应该在创建时快照，否则审计时无法还原下单时的业务上下文。

---

## 三、flush() vs commit()

| | flush() | commit() |
|------|------|------|
| **SQL 发送** | ✅ 发送到 DB | ✅ 发送到 DB |
| **事务状态** | 未提交 | 提交（释放事务） |
| **外部可见** | ❌ 其他连接看不到 | ✅ 其他连接可以看到 |
| **当前事务可见** | ✅ 当前 session 可见 | ✅ 不可再访问 |
| **获取自增 ID** | ✅ flush 后即可拿到 DB 生成的值 | commit 后不能再 query |

在这个服务中，`flush()` 的作用：

```python
db.add(order)                         # order.id = None
await db.flush()                      # 发送 INSERT，但不提交事务
                                      # 现在 order.id 有了（UUID）
order_item = OrderItem(
    order_id=order.id,                # ← 需要 order.id
    ...
)
db.add(order_item)
await db.commit()                     # 一次提交所有 pending 操作
```

**为什么不用 `commit()` 代替？** `commit()` 结束事务。如果 `commit()` 后 `OrderItem` 写入失败，`Order` 已经持久化了——出现"有订单没明细"的数据不一致问题。`flush()` 在事务内完成所有写入，`commit()` 最后一次性提交，保证原子性。

---

## 四、订单状态机

### 4.1 状态定义

```
pending → paid → shipped → delivered → completed
   ↓
cancelled（只能从 pending 取消）
```

### 4.2 实现

```python
VALID_TRANSITIONS = {
    "pending": ["paid"],
    "paid": ["shipped"],
    "shipped": ["delivered"],
    "delivered": ["completed"],
}

def update_order_status(self, order: Order, new_status: str):
    allowed = VALID_TRANSITIONS.get(order.status, [])
    if new_status not in allowed:
        raise BusinessException(
            f"不能将订单从 '{order.status}' 变更为 '{new_status}'"
        )
    order.status = new_status
    await db.commit()
```

**为什么不用 Enum？** 如果用 Python `Enum`, 新增一个状态时你需要改代码重新部署。String 类型允许业务方在 DB 层面灵活调整状态的枚举值，不会在 Python 端报错。如果未来需要严格枚举，可以新增一个 `OrderStatus` 表做参照完整性检查。

**面试要点**：状态机校验要在后端做（不能在客户端做），因为状态变更的来源不只有 HTTP 请求——后台定时任务、数据库迁移脚本也可能触发状态变更。后端的状态机是唯一的正确性守护。

---

## 五、Flat vs Wrapped 响应

### 5.1 两种返回格式

| 方式 | 样例 | 使用场景 |
|------|------|------|
| Flat | `{"id": "...", "status": "pending", ...}` | 实体 CRUD 端点（订单、商品、政策） |
| Wrapped (code+message+data) | `{"code": 20000, "message": "登录成功", "data": {...}}` | 用户交互端点（注册、登录） |

**为什么有两种？** Flat 格式节省流量，RESTful 标准——直接用 HTTP 状态码判断操作结果。Wrapped 格式给前端一个统一的 JSON 消息层，便于统一弹框显示提示语。

### 5.2 在测试中如何断言

```python
# Flat 响应：直接取字段
resp = await client.post("/api/v1/orders", ...)
data = resp.json()           # ← 直接 Libre
print(data["status"])        # "pending"

# Wrapped 响应：先取 data
resp = await client.post("/api/v1/auth/login", ...)
print(resp.json()["data"]["access_token"])  # Token 字符串
```

---

## 六、权限矩阵

| 端点 | Guest | Customer | Admin |
|------|------|------|------|
| POST `/orders` | 401 | 201 | 201 |
| GET `/orders` | 401 | 只能看自己的 | 看全部 |
| GET `/orders/{id}` | 401 | 只能看自己的 | 看全部 |
| PATCH `/orders/{id}/cancel` | 401 | 只能取消自己的 | 可取消任意 |
| PATCH `/orders/{id}/status` | 401 | 403 | 200 |

**关键实现**：`list_orders` 接口用同一个端点实现两种权限

```python
@router.get("")
async def list_orders(user: User = Depends(get_current_user)):
    filter_user_id = None if user.role == "admin" else user.id
    items, total = await order_service.list_orders(db, user_id=filter_user_id)
```

不写两个端点（`/my-orders` 和 `/admin/orders`），减少路由数量同时保持权限清晰。

---

## 七、完整请求流：一个下单请求的全过程

```
客户端 POST /api/v1/orders
    {"items": [{"product_id": "p1", "quantity": 2}], ...}
         │
         ▼
 [1] FastAPI 路由匹配 → @router.post("")
         │
         ▼
 [2] Pydantic 校验 OrderCreate
      ├─ items 非空（min_length=1）
      ├─ quantity > 0 每个
      └─ 正常 → OrderCreate 对象
         │
         ▼
 [3] get_current_user（从 Authorization header 解码 JWT）
     ├─ 无 header → 401
     └─ 有效 → User 对象（已含 role 字段）
         │
         ▼
 [4] OrderService.create_order(db, user.id, data) ← 事务开始
     │
     ├─ 去重检查（同一 product_id 出现多次 → 400）
     │
     ├─ select(Product).where(id.in_([p1])) 
     │    → 校验商品存在且 is_active=True，否则 400
     │
     ├─ Order(id=uuid4(), order_no="ORD-...", user_id=..., status="pending")
     │   db.add() → db.flush() → order.id 现在可用
     │
     ├─ 每个 item: OrderItem(order_id=order.id, ...)
     │   unit_price = product.price（快照）
     │   subtotal = unit_price × quantity
     │   db.add(order_item)
     │
     ├─ order.total_amount = sum(subtotals)
     │
     └─ db.commit() ← 事务结束
         │
         ▼
 [5] OrderResponse.model_validate(order) → 返回 Flat JSON
     {"id": "...", "order_no": "ORD-...", "status": "pending", ...}
```

---

## 八、测试策略

### 8.1 直接 DB 写测试数据

不通过 HTTP API 创建测试数据——避免权限问题和测试耦合：

```python
async with AsyncSessionLocal() as db:
    user = User(id=..., username="test", role="customer", ...)
    db.add(user)
    await db.commit()
```

### 8.2 四个测试层次

| 层次 | 测试用例 | 为什么 |
|------|------|------|
| 无 DB | `test_create_order_no_auth` → 401 | 验证路由/鉴权逻辑时不需要 DB |
| DB+seed | `test_create_order_success` → 201 | 验证业务流程和数据状态 |
| DB+seed | `test_cannot_see_others_order` → 403 | 验证权限逻辑 |
| DB+seed | `test_admin_update_order_status` → 200 | 验证状态机合法性 |

---

## 九、文件变更

| 文件 | 操作 | 说明 |
|------|------|------|
| `app/schemas/order.py` | 新建 | 6 个 Pydantic 模型 |
| `app/services/order.py` | 新建 | 5 个业务方法（含快照+状态机） |
| `app/api/orders.py` | 新建 | 5 个路由端点，2 种权限策略 |
| `app/main.py` | 修改 | 注册 orders_router |
| `tests/test_orders.py` | 新建 | 12 个测试（1 个无 DB + 11 个 DB） |
| `alembic/` | 应用 | `alembic upgrade head`（补应用 3a1b2c3d4e5f） |

---

## 十、面试速查

| 知识点 | 位置 | 会怎么问 |
|--------|------|------|
| 多表事务原子性 | `services/order.py:flush+commit` | "订单写入失败如何保证明细不被持久化？" |
| 快照模式 | `unit_price` 取值逻辑 | "为什么订单表不 JOIN 查最新价格？" |
| flush vs commit | `db.flush()` 获取 UUID | "flush 和 commit 有什么区别？你能设计一个案例吗？" |
| 状态机 | `valid_transitions` dict | "电商订单状态变更要怎么校验？用枚举还是字符串？" |
| Flat vs Wrapped 响应 | 返回值直接是 Pydantic 对象 | "为什么登录用 `{code, data}` 而订单返回 `{id, status}`？" |
| 权限复用 | list_orders 一个入口两个过滤 | "用户和 admin 的订单列表接口可以用同一个端点吗？" |