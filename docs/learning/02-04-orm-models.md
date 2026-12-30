# Phase 2-4：SQLAlchemy ORM 模型

> **教学时间**：2026-12-28  
> **对应源码**：`backend/app/models/*.py`（10 个文件，19 张表）

---

## 一、功能需求分析

### 做什么？

用 Python 类来描述数据库的 19 张表结构，让后面的代码**不用写一行 SQL 字符串**就能操作数据库。

### 为什么需要？

对比：

```python
# 没有 ORM：手写 SQL 字符串
sql = """
    SELECT o.id, o.order_no, o.total_amount, o.status
    FROM orders o
    JOIN users u ON o.user_id = u.id
    WHERE u.username = :username
    ORDER BY o.created_at DESC
"""
result = await session.execute(text(sql), {"username": "zhangsan"})
rows = result.fetchall()
for row in rows:   # row[0]=id, row[1]=order_no, row[2]=amount...
    # 字段靠行号，写错了没有提示，运行时才炸
```

```python
# 有 ORM：用 Python 对象
user = await session.get(User, user_id)
for order in user.orders:          # 不用写 JOIN
    print(order.order_no, order.total_amount)
    for item in order.items:       # 订单的商品
        print(f"  {item.product.name} x {item.quantity}")
```

| | 没有 ORM | 有 ORM |
|---|---|---|
| 查用户的订单 | `SELECT ... JOIN ... WHERE` | `user.orders` |
| 查订单的商品 | `SELECT ... JOIN ... WHERE` | `order.items[0].product.name` |
| 表名写错了 | 运行时炸 | IDE 标红 |
| 字段名写错了 | `row[5]` 静默取错列 | `order.total_amount` IDE 补全 |

---

## 二、核心技术讲解

### 2.1 `Mapped` + `mapped_column`：列定义

```python
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Integer, ForeignKey, DateTime, func
from app.models.base import BaseModel

class User(BaseModel):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )
```

每个部分的作用：

| 部分 | 含义 |
|------|------|
| `username: Mapped[str]` | 类型注解：这是个字符串列，IDE 自动补全 |
| `String(50)` | 数据库列类型：`VARCHAR(50)` |
| `unique=True` | 数据库唯一约束 |
| `nullable=False` | 数据库 NOT NULL |

### 2.2 为什么需要 `BaseModel`？

```python
# backend/app/models/base.py
class BaseModel(Base):
    __abstract__ = True   # 这个类本身不会映射成表

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),  # PostgreSQL 原生 UUID 生成
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),     # 每次 UPDATE 自动更新
        nullable=False,
    )
```

**每张表都有这些字段**（id、created_at、updated_at）。抽到 `BaseModel` 里：
- 不用在 19 张表里各写一遍 → 少写 ~50 行重复代码
- 改命名风格（比如 `created_at` → `gmt_created`），只需改一处

### 2.3 UUID 主键 vs 自增整数

```python
id: Mapped[uuid.UUID] = mapped_column(
    UUID(as_uuid=True),
    primary_key=True,
    server_default=func.gen_random_uuid(),
)
```

| 主键类型 | 优点 | 缺点 |
|----------|------|------|
| **自增整数** (`SERIAL`) | 快、短、按序 | 暴露数据量（`/users/1001` 就知道有多少用户） |
| **UUID** | 全局唯一、不暴露信息 | 长（36 字符 vs 1-10 数字）、索引慢一点 |

本项目选 UUID 的原因：后续 Agent 可能需要跨服务追踪（订单 ID 在另一个服务里也是唯一的），UUID 天然支持分布式。

### 2.4 `relationship`：关联关系

```python
class User(BaseModel):
    __tablename__ = "users"

    orders: Mapped[list["Order"]] = relationship(
        "Order",
        back_populates="user",
        lazy="selectin",   # 加载策略
    )

class Order(BaseModel):
    __tablename__ = "orders"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))

    user: Mapped["User"] = relationship(
        "User",
        back_populates="orders",
    )
```

双向绑定：
- `user.orders` → 这个用户的所有订单（一对多）
- `order.user` → 这个订单属于哪个用户（多对一）

使用：
```python
user = await session.get(User, user_id)
# user.orders 自动加载这个用户的所有订单，不需要手写 JOIN
for order in user.orders:
    print(order.order_no)
```

### 2.5 `lazy` 加载策略

| `lazy` 值 | 含义 |
|-----------|------|
| `"selectin"` | 用 `IN` 查询一次性加载所有关联对象（本项目默认） |
| `"select"` | 每次访问 `.orders` 时单独查一次（N+1 问题） |
| `"joined"` | 用 JOIN 一次性加载 |
| `"raise"` | 禁止懒加载，必须显式指定（生产推荐） |

**N+1 问题**：

```python
# 假设 lazy="select"
users = await session.execute(select(User))  # 1 次查询：拿到 100 个用户
for user in users:
    print(user.orders)  # 每个用户再查一次：100 次查询 = 总共 101 次！

# lazy="selectin"：
users = await session.execute(select(User))  # 1 次查询
# SQLAlchemy 自动追加：
# SELECT * FROM orders WHERE user_id IN (user_1_id, user_2_id, ..., user_100_id)
# 总共只查 2 次
```

本项目用 `selectin` 作为默认值，大多数场景下性能最好。

---

## 三、代码结构

```
backend/app/models/
├── __init__.py     # 统一导入所有模型（Alembic 依赖这个）
├── base.py         # Base + BaseModel（id, created_at, updated_at）
├── user.py         # 用户表 + 用户角色关联表
├── role.py         # 角色表
├── permission.py   # 权限表 + 角色权限关联表
├── product.py      # 商品表、商品分类表、评价表
├── order.py        # 订单表、订单明细表
├── service_ticket.py # 售后工单表、工单明细表
├── logistics.py    # 物流信息表
├── invoice.py      # 发票表
```

每张表关键字段：

| 文件 | 表 | 关键列（除 id/时间戳） |
|------|-----|----------------------|
| `user.py` | `users` | username, email, hashed_password, phone, is_active |
| | `user_roles` | user_id(FK), role_id(FK) |
| `role.py` | `roles` | name, description |
| `permission.py` | `permissions` | name, resource, action |
| | `role_permissions` | role_id(FK), permission_id(FK) |
| `product.py` | `categories` | name, slug, parent_id(自引用FK) |
| | `products` | name, sku, price, stock, category_id(FK) |
| | `reviews` | rating(1-5), content, user_id(FK), product_id(FK) |
| `order.py` | `orders` | order_no, total_amount, status(枚举), user_id(FK) |
| | `order_items` | quantity, unit_price, order_id(FK), product_id(FK) |
| `service_ticket.py` | `service_tickets` | ticket_no, type(枚举), status(枚举), user_id(FK), order_id(FK), assigned_to(FK→users) |
| | `ticket_items` | action, content, ticket_id(FK), operator_id(FK) |
| `logistics.py` | `logistics_records` | tracking_no, carrier, status(枚举), order_id(FK) |
| `invoice.py` | `invoices` | invoice_no, type(枚举), amount, status(枚举), order_id(FK), user_id(FK) |

---

## 四、代码逐段讲解

以 `order.py` 为例展示完整模式：

```python
class Order(BaseModel):
    __tablename__ = "orders"                    # ① 数据库表名

    # ② 业务字段
    order_no: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False          # 最多 99999999.99
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )

    # ③ 外键
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),  # 用户删了订单也删
        nullable=False,
    )

    # ④ 关系（仅 ORM 层，不存数据库）
    user: Mapped["User"] = relationship(
        "User", back_populates="orders"
    )
    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem", back_populates="order", lazy="selectin"
    )
    logistics: Mapped[list["LogisticsRecord"]] = relationship(
        "LogisticsRecord", back_populates="order", lazy="selectin"
    )
```

① `__tablename__` = 数据库里的表名  
② 业务字段直接用 `Mapped[str/int/Decimal]` 声明类型  
③ 外键列必须加 `ForeignKey("表名.列名")`，注意是数据库列名不是 Python 类名  
④ `relationship` 只在 Python 层面有效，数据库里不存在对应列

---

## 五、知识点总结

### 必须掌握

- [ ] `Mapped` + `mapped_column` = 列定义
- [ ] `BaseModel` 提取公共字段（id, created_at, updated_at）
- [ ] UUID 主键 vs 自增整数的取舍
- [ ] `ForeignKey` + `relationship` = 外键 + 关联关系
- [ ] N+1 问题：`lazy="select"` 的陷阱 → 用 `lazy="selectin"`

### 面试可能问

**Q1**：ORM 和原生 SQL 各有什么优缺点？

**A**：ORM 优点是类型安全、IDE 补全、不用拼接 SQL 字符串、防 SQL 注入。缺点是复杂查询性能不可控（可能生成低效 SQL），需要学习 ORM 的查询语法。本项目查用户关联用 ORM（`user.orders`），统计报表用原生 SQL（`SELECT COUNT(*)...`），混合使用。

**Q2**：`ForeignKey` 和 `relationship` 的区别？

**A**：`ForeignKey` 是数据库层面的约束（数据库里真的有这个外键），`relationship` 是 Python ORM 层面的快捷访问（数据库里不存这个字段）。`ForeignKey` 保证数据完整性（用户不存在就不能创建订单），`relationship` 让你写 `order.user` 拿到 User 对象。

**Q3**：为什么用 `server_default=func.gen_random_uuid()` 而不是 Python 的 `uuid.uuid4()`？

**A**：`server_default` 让数据库生成 UUID（PostgreSQL 原生函数 `gen_random_uuid()`），好处是批量插入时不用Python生成再传回去，性能更好，且保证不同服务实例生成的 UUID 不会冲突。Python 端生成 (`default=uuid.uuid4`) 每次插入前要额外跑 Python 代码。

### 生产环境改进点

1. **索引**：在查询频繁的列上建索引（已在 DATABASE.md 设计），但代码里没体现
2. **`lazy="raise"`**：生产环境推荐改用 `raise`，强制开发者显式指定加载策略，避免 N+1
3. **软删除**：`is_deleted` 字段代替真删除，方便数据恢复和审计

---

## 六、学习自检与问答实录

### 问题 1：ORM 有什么用？

**学生答**：（参考开头对比表格）

**核心理解**：ORM 让你用 Python 对象操作数据库，不用手写 SQL 字符串。

### 问题 2：19 张表之间的关系

请回答这张 ER 关系图的连线：

```
users ──1:N── orders ──1:N── order_items ──N:1── products
  │                        │
  │                        └──1:1── logistics_records
  │
  ├──1:N── service_tickets ──1:N── ticket_items
  ├──1:N── invoices
  ├──1:N── reviews
  └──N:M── roles ──N:M── permissions
```

理解每一条线的含义即可，不需要背字段名。

### 问题 3：`ForeignKey` 和 `relationship` 各干什么？`back_populates` 怎么理解？

**学生答**：不知道，感觉很复杂。

**解答**（用场景理解）：

数据库里有两张表，orders 的 `user_id` 列存了 users 的 id。

**`ForeignKey("users.id")`** = 数据库警察 + 路标：
- 数据库层面：插入 orders 时，如果 `user_id` 在 users 表里不存在，拒绝插入
- SQLAlchemy 层面：告诉 ORM"用 `user_id` 这一列去关联 users 表"

**`relationship("User")`** = Python 快捷方式：
- 当你写 `order.user` 时，SQLAlchemy 自动执行 `SELECT * FROM users WHERE id = order.user_id`
- 这个属性只在 Python 里存在，数据库里没有对应列

| | 谁做的事 | 在哪生效 |
|---|---|---|
| `ForeignKey` | 数据库 | 数据完整性 + 告诉 ORM 关联列 |
| `relationship` | SQLAlchemy ORM | Python 代码中自动查关联数据 |

**`back_populates`** = 双向确认：

```python
# Order 里：我这边的 user 属性 → 对应 User 那边的 orders 属性
user = relationship("User", back_populates="orders")

# User 里：我这边的 orders 属性 → 对应 Order 那边的 user 属性
orders = relationship("Order", back_populates="user")
```

两边说的一致（`"orders"` ↔ `"user"`），关系成立。如果只写单向，比如 Order 有 `relationship` 但 User 没有，那么 `order.user` 能用但 `user.orders` 会报错。