# Phase 3.1：商品管理与售后政策 CRUD

> 学完这一节你应该能：
> 1. 独立写出一个 FastAPI CRUD 模块（model → schema → service → router → test）
> 2. 理解 Alembic 迁移的全流程（改 model → generate → apply）
> 3. 理解权限分层（无 Token=401, customer=403, admin=200）
> 4. 会写"DB 不可达自动跳过"的 Pytest 测试

---

## 一、系统架构在这一层的位置

```
client → api/products.py → services/product.py → models/product.py → PostgreSQL
                ↑                  ↑
           schemas/          models/user.py（权限校验）
         product.py
```

四个文件的分工：

| 文件 | 职责 | 关键问题 |
|------|------|----------|
| `models/product.py` | 定义 SQLAlchemy 模型（表结构） | 这个表在数据库里长什么样子？ |
| `schemas/product.py` | 定义 Pydantic 模型（请求/响应的 JSON 形状） | 客户端发什么字段？服务端回什么字段？ |
| `services/product.py` | 业务逻辑（CRUD + 规则校验） | 创建前要检查什么？（SKU 唯一性） |
| `api/products.py` | 路由（URL → 权限检查 → 调用 service → 返回 JSON） | 谁可以访问？（admin 才能写） |

**面试要点**：为什么要把逻辑拆成四层？答：单一职责原则——模型只定义表结构，schema 只定义输入输出形状，service 只写业务逻辑，路由只做参数校验和权限。如果业务规则变了（比如 SKU 命名规则），只改 service 就行，不影响 API 签名和数据库结构。

---

## 二、模型设计（models/product.py）

### 2.1 Product 商品表

```python
class Product(BaseModel):
    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, comment="SKU 编码"
    )
    name: Mapped[str] = mapped_column(
        String(256), nullable=False, comment="商品名称"
    )
    category: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="商品分类"
    )
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, comment="单价"
    )
    return_policy_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("return_policies.id"), comment="关联售后政策"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, comment="是否上架"
    )
    # 关系
    return_policy: Mapped["ReturnPolicy | None"] = relationship(
        "ReturnPolicy", back_populates="products"
    )
    order_items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem", back_populates="product"
    )
```

**设计要点**：

- **`sku` 加 `unique=True`**：告诉数据库 SKU 必须唯一。这是数据库层约束，即使程序有 bug 忘记检查唯一性，DB 也会拒绝重复插入。
- **`price` 用 `Numeric(10, 2)` 而非 `Float`**：金融数据必须精确。Float 是 IEEE 754 近似存储，`0.1 + 0.2 ≠ 0.3`；Numeric 是定点小数，`99.00` 就是 `99.00`。
- **`return_policy_id` 可为空**：商品可以不绑定售后政策，一条通用政策通过 `category` 匹配（后面会讲到）。
- **`is_active` 实现「软删除」**：下架商品 = `is_active=False`，数据库里不真删。为什么？真删会导致关联的订单历史数据找不回商品信息。

**面试连环炮**：

> **Q: 为什么删除不用 `DELETE` 而用 `is_active=False`？**
> A: 这叫软删除（Soft Delete）。电商场景下，历史订单里还引用着要删的商品。真删违反了外键引用完整性，或者（没加外键时）会导致订单详情页展示「商品已不存在」。软删除保留了所有关联数据可追溯。

> **Q: `Numeric(10, 2)` 的 `(10, 2)` 是什么意思？**
> A: 10 = 总位数（含小数），2 = 小数位数。范围 `-99,999,999.99` 到 `99,999,999.99`。如果超过这个精度，插入会报错。

### 2.2 ReturnPolicy 售后政策表

```python
class ReturnPolicy(BaseModel):
    __tablename__ = "return_policies"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(
        String(64), nullable=False, comment="适用商品类别"
    )
    description: Mapped[str | None] = mapped_column(Text)
    return_window_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=7, comment="可退货天数"
    )
    requires_unopened: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, comment="是否需未拆封"
    )
    refund_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="full",
        comment="full / partial / exchange_only"
    )
    conditions: Mapped[str | None] = mapped_column(
        Text, comment="适用条件（JSON）"
    )
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="匹配优先级"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # 关系
    products: Mapped[list["Product"]] = relationship(
        "Product", back_populates="return_policy"
    )
```

**设计要点**：

- **`category` vs `description`**：`category` 是精确匹配字段（用于查「电子产品的退货政策是什么？」），`description` 是给人看的文字说明。
- **`priority` 字段**：一个商品可能匹配多条政策（比如「电子产品」和「手机」），`priority` 决定谁的优先级更高。数字越大越优先。
- **`refund_type` 枚举值**：`full`=全额退款，`partial`=部分退款，`exchange_only`=仅换货不退款。这是业务规则的关键字段，后续退款资格判断直接读它。

**面试要点**：`priority` 字段为什么不用外键——当多个政策对同一商品可能同时匹配时，需要一个「打分」机制。这不是常见的 DB 设计模式，但在售后场景很实用。

---

## 三、Schema 设计（schemas/product.py）

Pydantic 模型分三类：

| 类名 | 作用 | 什么时候用 |
|------|------|-----------|
| `ProductCreate` | 创建请求的 JSON 形状 | 客户端 POST 时 |
| `ProductUpdate` | 更新请求的 JSON 形状（所有字段可选） | 客户端 PUT 时 |
| `ProductResponse` | 响应的 JSON 形状（含 id/created_at 等） | 服务端返回时 |

```python
# 关键区别 —— Create 和 Update：
class ProductCreate(ProductBase):
    """所有必填字段都有，用 Field(...) 约束"""
    pass  # 继承自 Base，所有字段必填

class ProductUpdate(BaseModel):
    """每个字段都是 Optional，只更新传了值的字段"""
    sku: str | None = None
    name: str | None = None
    price: Decimal | None = None
    # ...

class ProductResponse(ProductBase):
    """多了 id、created_at——这些是服务端生成的，客户端不能设"""
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}  # 让 Pydantic 从 ORM 对象读取属性
```

**面试要点**：为什么 `Update` 不用 `ProductBase`？因为 PUT 请求应该只更新传了的字段。如果用户只想改 `name`，不传 `price`，用 `ProductBase` 会导致 Pydantic 报「缺少必填字段」。所以 `Update` 里所有字段都设 `None` 默认值。

**`from_attributes=True`**：这是 Pydantic v2 的配置。没有它，`ProductResponse.model_validate(product)` 找不到 SQLAlchemy 对象的属性时就报错。

---

## 四、Service 层（services/product.py）

### 4.1 查询列表（分页 + 筛选）

```python
async def list_products(
    db: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 20,
    category: str | None = None,
    keyword: str | None = None,
    is_active: bool | None = True,
) -> tuple[list[Product], int]:
    base = select(Product)
    conditions = []

    if category:
        conditions.append(Product.category == category)
    if keyword:
        conditions.append(or_(
            Product.name.ilike(f"%{keyword}%"),
            Product.sku.ilike(f"%{keyword}%"),
            Product.description.ilike(f"%{keyword}%"),
        ))
    if is_active is not None:
        conditions.append(Product.is_active == is_active)

    if conditions:
        base = base.where(*conditions)

    # 先 count，再分页
    count_stmt = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        base
        .options(selectinload(Product.return_policy))
        .order_by(Product.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = (await db.execute(stmt)).scalars().unique().all()
    return list(items), total
```

**三要素解析**：

1. **`base.subquery()`**：在不改原 SQL 的前提下，把筛选条件「封装」成子查询再 count。如果直接 `select(func.count()).where(...)` 然后再加 `offset/limit`，count 也会受分页影响，得到错误的 `total`。

2. **`selectinload()`**：用 `IN` 语句一次加载关联的 `return_policy`（而非 N+1 查询）。不加这个的话，每次访问 `product.return_policy` 都会发一条 SQL，100 个商品 = 101 条 SQL。

3. **`.unique()`**：`selectinload` 会产生重复行（JOIN 的自然结果），`.unique()` 去掉重复的 Python 对象。

### 4.2 创建商品（含 SKU 唯一性校验）

```python
async def create_product(db: AsyncSession, data: ProductCreate) -> Product:
    # 1. 检查 SKU 唯一性
    existing = (await db.execute(
        select(Product).where(Product.sku == data.sku)
    )).scalar_one_or_none()
    if existing:
        raise ConflictException(f"SKU '{data.sku}' 已存在")

    # 2. 创建对象
    product = Product(**data.model_dump())
    db.add(product)
    await db.commit()
    await db.refresh(product)  # 刷新以获取 DB 生成的 id、created_at
    return product
```

**关键细节**：`model_dump()` 把 Pydantic 模型转成 dict，传给 SQLAlchemy 的 `**kwargs` 构造器。这保证类型安全——Parser 层校验过的干净数据直接进入 ORM。

### 4.3 更新商品（只更新传入的字段）

```python
async def update_product(db, product_id, data: ProductUpdate):
    product = await get_product(db, product_id)

    # 如果更新了 SKU，检查唯一性
    if data.sku and data.sku != product.sku:
        existing = (await db.execute(
            select(Product).where(Product.sku == data.sku, Product.id != product_id)
        )).scalar_one_or_none()
        if existing:
            raise ConflictException(f"SKU '{data.sku}' 已被其他商品使用")

    # 只更新传了值的字段
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)

    await db.commit()
    await db.refresh(product)
    return product
```

**`exclude_unset=True`**：Pydantic 的魔法——只有客户端主动传了值的字段会被包含。比如客户端只传 `{"name": "新名字"}`，`model_dump(exclude_unset=True)` 返回 `{"name": "新名字"}`，`price` 保持原值不变。

**面试要点**：Partial Update 为什么用 PUT 而不是 PATCH？这是 REST 最佳实践之争。本项目用 PUT @ `/{id}` 传全量可空字段实现部分更新，语义上更简单；PATCH 需要你另外约定 JSON Merge 还是 JSON Patch（RFC 6902）。

---

## 五、API 路由（api/products.py）

### 5.1 权限三层

```python
product_router = APIRouter(prefix="/api/v1/products", tags=["商品管理"])
policy_router = APIRouter(prefix="/api/v1/return-policies", tags=["售后政策"])

def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise ForbiddenException("仅管理员可执行此操作")

# 查询接口 —— 已认证即可
@product_router.get("", response_model=ProductListResponse)
async def list_products(..., _user: User = Depends(get_current_user)):
    ...  # 不检查角色

# 管理接口 —— admin 专属
@product_router.post("", response_model=ProductResponse, status_code=201)
async def create_product(..., user: User = Depends(get_current_user)):
    _require_admin(user)
    ...
```

**权限矩阵**：

| 角色 | GET /products | POST /products | POST /return-policies |
|------|---------------|-----------------|-----------------------|
| 未登录 | 401 | 401 | 401 |
| customer | 200 | 403 | 403 |
| admin | 200 | 201 | 201 |

**Header(None) 的改进**：原先用 `Header(...)` 导致缺少 Authorization header 时 FastAPI 返回 422（参数校验失败），改了 `Header(None)` 并手动 raise 401 后，返回语义正确的 401。

---

## 六、执行流程：一个创建商品请求的全过程

```
客户端 POST /api/v1/products
    {"sku":"PHONE-01","name":"iPhone 15","category":"电子产品","price":999.00}
         │
         ▼
  [1] FastAPI 路由匹配 → @product_router.post("")
         │
         ▼
  [2] Pydantic 校验：ProductCreate 验证 sku 长度≤64、price>0 等
      失败 → 422（含详细错误字段）
         │
         ▼
  [3] 依赖注入 get_current_user
      ├─ 无 Authorization header → 401
      ├─ Token 无效/过期 → 401
      └─ 成功 → User 对象注入 user 参数
         │
         ▼
  [4] _require_admin(user)
      角色 != "admin" → 403
         │
         ▼
  [5] ProductService.create_product(db, data)
      ├─ select(Product).where(sku="PHONE-01") → 查唯一性
      │   已存在 → 409 ConflictException
      ├─ Product(**data.model_dump()) → ORM 对象
      ├─ db.add() → 标记待插入
      ├─ db.commit() → INSERT INTO products ...
      └─ db.refresh() → 读回 DB 生成的 id、created_at
         │
         ▼
  [6] ProductResponse.model_validate(product) → JSON
      {"data":{"id":"...","sku":"PHONE-01",...,"created_at":"..."},"status":201}
```

**面试要点**：为什么要 refresh？`id` 和 `created_at` 是 DB 端生成的（UUID + `server_default`），Python 对象在执行 `add()` 时还没有。`commit()` 后 `id` 被填上了，但 `created_at` 可能还没——`refresh` 保证从 DB 读回最新状态。

---

## 七、Alembic 迁移实战

当模型变更时（本次：ReturnPolicy 新增 category / return_window_days 等，Product 新增 is_active），三步走：

```
1. 修改 model（改 models/product.py）
2. 创建迁移（alembic revision --autogenerate -m "message"）
3. 应用迁移（alembic upgrade head）
```

本次手动编写了迁移 `3a1b2c3d4e5f`：

```python
def upgrade() -> None:
    # 改名：max_days → return_window_days
    op.alter_column("return_policies", "max_days",
                    new_column_name="return_window_days",
                    existing_type=sa.Integer(), existing_nullable=False)
    # 新增列
    op.add_column("return_policies", sa.Column("category", sa.String(64),
        nullable=False, server_default="general"))
    op.add_column("return_policies", sa.Column("requires_unopened",
        sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("return_policies", sa.Column("refund_type",
        sa.String(32), nullable=False, server_default="full"))
    op.add_column("return_policies", sa.Column("priority",
        sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column("products", sa.Column("is_active",
        sa.Boolean(), nullable=False, server_default=sa.text("true")))
```

**`server_default` vs `default`**：

| | server_default | default |
|---|---|---|
| 在哪里执行 | PostgreSQL（ALTER TABLE DEFAULT ...） | Python（SQLAlchemy 端） |
| 效果 | 新列已有数据的行立刻获得默认值 | 只在 Python 端插入时设置 |
| 迁移安全 | ✅ 安全，不需要 UPDATE | ⚠️ 已有数据的行不会自动获得默认值 |

**面试要点**：新增 NOT NULL 列但没有默认值时，`alembic upgrade` 会失败（已有行没有值）。`server_default` 解决这个问题——DB 端用默认值填充已有行。

---

## 八、测试编写

### 8.1 DB 不可达自动跳过

```python
async def _db_is_reachable() -> bool:
    try:
        async with AsyncSessionLocal() as s:
            await s.execute(text("SELECT 1"))
        return True
    except Exception:
        return False

@pytest.mark.asyncio
async def test_product_not_found():
    if not await _db_is_reachable():
        pytest.skip("数据库不可达")
    # ... 测试逻辑
```

**面试要点**：CI/CD 中经常遇到「数据库没启动就跑了测试」。`pytest.skip()` 让测试灰显而非红显，不记入失败数。

### 8.2 测试覆盖

本次 6 个测试覆盖 4 种场景：

| 测试 | 状态码 | 条件 |
|------|--------|------|
| `test_unauthorized_no_token` | 401 | 无 Authorization header |
| `test_product_not_found` | 404 | 已认证但 ID 不存在 |
| `test_return_policy_not_found` | 404 | 同上 |
| `test_customer_cannot_create_product` | 403 | 普通用户不能创建 |
| `test_customer_cannot_create_return_policy` | 403 | 同上 |
| `test_validation_422_with_auth` | 422 | 已认证但缺少必填字段 |

---

## 九、文件变更清单

| 文件 | 操作 | 说明 |
|------|------|------|
| `app/models/product.py` | 修改 | ReturnPolicy 对齐 DATABASE.md；Product 新增 is_active |
| `app/schemas/product.py` | 新建 | 14 个 Pydantic 模型 |
| `app/services/product.py` | 新建 | 10 个业务方法 |
| `app/api/products.py` | 新建 | 10 个路由端点 |
| `app/api/deps.py` | 修改 | Header(...) → Header(None)，手动 raise 401 |
| `app/main.py` | 修改 | 注册 product_router + policy_router |
| `alembic/versions/3a1b2c3d4e5f_*.py` | 新建 | 列改名 + 新增列 |
| `tests/test_products.py` | 新建 | 6 个测试 |
| `tests/test_models.py` | 修改 | 对齐 ReturnPolicy 新字段名 |
| `tests/test_auth.py` | 修改 | test_me_no_auth 422 → 401 |

---

## 十、面试知识点速查

| 知识点 | 本项目位置 | 面试会怎么问 |
|--------|-----------|-------------|
| N+1 问题 | `services/product.py` — `selectinload()` | 「查询商品列表时如何避免 N+1？」 |
| 软删除 | `Product.is_active` | 「为什么不用 DELETE 语句？」 |
| Decimal vs Float | `Product.price` — `Numeric(10,2)` | 「价格字段为什么不用 Float？」 |
| HTTP 语义 | API 路由返回 201/204/403/404 | 「POST 资源成功后应该返回什么状态码？」 |
| 403 vs 401 | `_require_admin()` vs `get_current_user()` | 「未登录和权限不足的区别？」 |
| Partial Update | `model_dump(exclude_unset=True)` | 「如何实现只更新传了值的字段？」 |
| server_default | Alembic 迁移 | 「新增 NOT NULL 列时已有行怎么办？」 |
| 依赖注入 | `Depends(get_db)` / `Depends(get_current_user)` | 「FastAPI 的 Depends 是如何工作的？」 |