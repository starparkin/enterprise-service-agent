# Phase 2-5：Alembic 数据库迁移

> **教学时间**：2026-12-28  
> **对应源码**：`backend/alembic/`

---

## 一、功能需求分析

### 做什么？

用 Alembic 自动对比 Python 模型和数据库现状，生成建表 SQL 并执行，支持版本升级/回滚。

### 为什么需要？

| | 手动写 SQL | Alembic |
|---|---|---|
| 建 19 张表 | 写 19 条 CREATE TABLE，注意外键顺序 | 一条命令 |
| 三个月后加字段 | 手动写 ALTER TABLE，忘了哪些服务器跑过 | 自动生成迁移文件，记录版本号 |
| 回滚 | 手写 DROP COLUMN，还要记得原来的默认值 | `alembic downgrade -1` |

---

## 二、核心技术讲解

### 2.1 Alembic 怎么知道要建哪些表？

流程分三步：

```
第一步：import app.models（env.py 里这行代码）
       → Python 执行了所有模型类（User、Order、Product...）
       → Base.metadata 里自动收集了 19 张表的结构

第二步：Alembic 连上 PostgreSQL，查 information_schema
       → "现在数据库里有哪些表？"
       → 如果数据库是空的 → 返回空列表

第三步：对比
       - Base.metadata 说应该有 19 张表
       - 数据库说目前有 0 张
       → 差集 = 这 19 张表 → 自动生成 CREATE TABLE 语句
```

### 2.2 为什么用同步驱动（psycopg2）而不是异步（asyncpg）？

迁移必须按依赖顺序执行：

```
1. CREATE TABLE users     → 必须等这条完成
2. CREATE TABLE orders    → 因为 orders.user_id 引用 users.id
3. CREATE TABLE order_items → 因为引用 orders.id
```

异步的优势是"发命令同时干别的事"，但迁移场景每一步都依赖上一步，没有并发的需要。Alembic 本身也只支持同步模式，所以直接用 sync 版本的数据库 URL。

### 2.3 核心概念

| 概念 | 大白话 |
|------|--------|
| **迁移文件**（migration） | 一个 Python 文件，描述"这次要改什么" |
| **版本号**（revision） | 迁移文件的唯一 ID（如 `3407685d1ea9`） |
| **升级**（upgrade） | 执行迁移：数据库追上最新版本 |
| **降级**（downgrade） | 回滚迁移：回到之前的状态 |
| **自动生成**（autogenerate） | Alembic 对比模型和数据库，自动写迁移文件 |

---

## 三、代码结构

```
backend/alembic/
├── env.py                                  # 环境配置
├── script.py.mako                          # 迁移文件模板
└── versions/
    └── 3407685d1ea9_initial_schema.py      # 初始迁移（19 张表）
```

---

## 四、代码逐段讲解

### `env.py` 关键行

```python
# ① 【最关键】导入所有模型，让 Base.metadata 收集表结构
import app.models  # noqa: F401

# ② 告诉 Alembic 扫描哪些表的定义
target_metadata = Base.metadata

# ③ online 模式：真正连数据库执行
connectable = engine_from_config(
    section,
    prefix="sqlalchemy.",
    poolclass=pool.NullPool,  # 迁移是一次性的，不需要连接池
)
```

`pool.NullPool` = 迁移是建完表就关了，不需要维护连接池。比用连接池快。

```python
# ④ 自动检测选项
compare_type=True,           # 检测列类型变更（String(50)→String(100)）
compare_server_default=True, # 检测默认值变更
```

### 迁移文件结构

```python
def upgrade() -> None:
    # 建 19 张表，按依赖顺序
    op.create_table('roles', ...)        # 无外键的先建
    op.create_table('users', ...)
    op.create_table('products', ...)
    op.create_table('orders', ...)       # 有外键的后建
    op.create_table('order_items', ...)

def downgrade() -> None:
    # 反向顺序删除
    op.drop_table('order_items')
    op.drop_table('orders')
```

---

## 五、知识点总结

### 必须掌握
- [ ] Alembic 通过 `Base.metadata` 获取所有表结构
- [ ] `import app.models` 是让 metadata 有数据的关键
- [ ] 迁移用同步驱动（psycopg2），不需要异步
- [ ] 常用命令：`upgrade head`、`downgrade -1`、`history`、`current`

### 面试可能问

**Q**：Alembic 的 autogenerate 是怎么实现的？

**A**：Alembic 读取 `Base.metadata`（所有 ORM 模型的表结构定义），连上数据库查询 `information_schema`，对比差异生成 `op.create_table()` 等操作。`compare_type=True` 还能检测列类型变更（比如 `String(50)` 改为 `String(100)`），生成 `op.alter_column()`。

---

## 六、学习自检与问答实录

### 问题 1：Alembic 是怎么知道要建哪些表的？

**学生答**：不知道。

**解答**：`import app.models` 这行代码执行时，所有模型类被注册到 `Base.metadata` 里，Alembic 读取 metadata 和数据库对比得出差异。

### 问题 2：为什么迁移用 psycopg2（同步）而不是 asyncpg（异步）？

**学生答**：不知道（以为和数据传输错误有关）。

**解答**：与数据传输无关。迁移的每一步都依赖上一步（users → orders → order_items），没有并发需求，异步的优势用不上。Alembic 本身也只支持同步模式。

---（理解确认：✅ 清楚）