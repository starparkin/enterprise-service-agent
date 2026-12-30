# Phase 2-2：数据库连接

> **教学时间**：2026-12-28  
> **对应源码**：`backend/app/core/database.py`、`backend/docker-compose.yml`

---

## 一、功能需求分析

### 做什么？

让 Python 代码能连上 PostgreSQL 数据库，并支持异步操作。

具体来说：
- 启动一个 PostgreSQL 容器（Docker Compose）
- 创建异步数据库引擎
- 提供 `get_db()` 依赖注入函数，给每个请求一个独立的数据库 Session

### 为什么需要？

没有数据库连接，Phase 2-4 的 ORM 模型、Phase 2-5 的数据库迁移都跑不了。它是整个后端的数据地基。

### 为什么用 Docker Compose 而不是直接装 PostgreSQL？

1. **环境一致性** — 团队每个人用同一版本 PostgreSQL 16，不会"我机器上有你机器上没有"
2. **一键销毁** — 测试数据脏了，`docker compose down -v` 从头来
3. **隔离** — PostgreSQL 数据库和 Python 代码跑在不同容器，生产环境部署方式一样

---

## 二、核心技术讲解

### 2.1 异步数据库：asyncpg

```python
# 传统同步（psycopg2）
result = conn.execute("SELECT * FROM users")  # 堵在这，等结果
process(result)  # 然后处理

# 异步（asyncpg）
result = await conn.execute("SELECT * FROM users")  # 交还控制权
process(result)
```

asyncpg 是 Python 最快的 PostgreSQL 驱动。它不是"往同步驱动外包层 async"，而是从头用纯 async/await 写的，底层走 PostgreSQL 二进制协议。

### 2.2 SQLAlchemy：ORM vs Core

SQLAlchemy 有两层：

| 层 | 作用 | 在本项目中的用途 |
|----|------|-----------------|
| **Core** | 连接池、SQL 表达式、引擎 | `database.py` — 管理引擎和 Session |
| **ORM** | Python 类映射数据库表、关系 | `models/` — 定义表结构 |

`database.py` 用的是 SQLAlchemy Core。它不关心每张表长什么样，只负责"创建连接池、创建 Session、关闭连接池"。

### 2.3 连接池（Connection Pool）

```python
engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=20,          # 最多 20 个持久连接
    max_overflow=10,       # 高峰期临时再加 10 个
    pool_pre_ping=True,    # 每次取连接前先 ping，确认连接还活着
    echo=settings.DEBUG,
)
```

| 参数 | 含义 |
|------|------|
| `pool_size=20` | 平时保持 20 个到数据库的持久连接 |
| `max_overflow=10` | 高峰期临时再加 10 个（最多 30 并发） |
| `pool_pre_ping=True` | 防止用过期的连接（数据库重新后，旧连接无效） |
| `echo=settings.DEBUG` | 开发环境打印 SQL 到控制台 |

**为什么需要连接池？** 创建数据库连接耗时几十毫秒（TCP 握手 + 认证），如果每个请求都创建新连接，响应时间会很慢。连接池预先建好 20 个连接，请求来了直接取，用完还回去。

### 2.4 Session 工厂

```python
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
```

- `async_sessionmaker` — 造 Session 的工厂函数
- `expire_on_commit=False` — 提交后不使对象过期。设为 False 才能在 Redis/缓存场景下继续访问提交后的对象

### 2.5 依赖注入 `get_db()`

```python
async def get_db():
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()
```

FastAPI 的依赖注入：每个请求进入时，FastAPI 自动调用 `get_db()` 创建一个新 Session，请求结束时自动关闭。

```python
@router.get("/users")
async def get_users(db: AsyncSession = Depends(get_db)):
    # FastAPI 自动：
    # 1. 调用 get_db() 拿到 session
    # 2. 传进 db 参数
    # 3. 请求结束后自动 close
    result = await db.execute(select(User))
    return result.scalars().all()
```

### 2.6 Docker Compose

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: ${DB_USER}      # 从 .env 读取
      POSTGRES_PASSWORD: ${DB_PASSWORD}
      POSTGRES_DB: ${DB_NAME}
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data  # 数据持久化

volumes:
  postgres_data:   # Docker 管理的匿名卷，docker compose down 不会删
```

关键设计：
- `postgres:16-alpine` — Alpine 版本更小（~70MB），下载快
- `${DB_USER}` — 不硬编码，引用 `.env` 里的值
- `volumes` — 数据存在 Docker 卷里，容器删了数据还在

---

## 三、代码逐段讲解

### 3.1 引擎创建

```python
engine = create_async_engine(
    settings.DATABASE_URL,  # ← ⑥ 把 .env 里的分散字段拼成 URL
    pool_size=20,
    max_overflow=10,
    pool_timeout=30,        # 连接池满了最多等 30 秒
    pool_recycle=3600,      # 每个连接 1 小时后回收
    pool_pre_ping=True,     # 取连接前 ping 一下
    echo=settings.DEBUG,    # DEBUG=True 时打印 SQL
)
```

### 3.2 Session 工厂

```python
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,        # 异步 Session 类
    expire_on_commit=False,     # commit 后不过期
)
```

### 3.3 访问 Session

```python
from app.core.database import async_session_factory

# 手动创建 Session（用于脚本、测试等非 HTTP 场景）
async_session = async_session_factory()
async with async_session as session:
    result = await session.execute(select(User))
```

`async with` = 异步上下文管理器。退出时自动调用 `session.close()`。

### 3.4 docker-compose.yml

完整内容参考源码。关键命令：

| 命令 | 作用 |
|------|------|
| `docker compose up -d` | 后台启动 PostgreSQL |
| `docker compose down` | 停止并删除容器 |
| `docker compose down -v` | 停止 + 删除容器 + **删除数据卷** |
| `docker compose logs postgres` | 查看数据库日志 |

---

## 四、实际运行过程

以"FastAPI 启动 → 用户访问 `/users`"为例：

```
1. FastAPI 启动
   → lifespan startup → setup_logging()
   → 注意：此时 engine 已创建但还没有连接

2. 用户 GET /users
   → FastAPI 调用 Depends(get_db)
   → get_db() 内部调用 async_session_factory() 创建 Session
   → Session 从连接池取一个已存在的连接
   → 处理完请求
   → finally 块自动 close session（连接归还给池）

3. Ctrl+C 关闭服务
   → lifespan shutdown → await engine.dispose()
   → 关闭所有连接池连接，释放资源
```

---

## 五、知识点总结

### 必须掌握

- [ ] Docker Compose 的作用（环境一致性 + 隔离）
- [ ] 连接池是什么、为什么要用（避免每次创建新连接）
- [ ] `async_session_factory` vs `get_db()` 的区别
- [ ] `pool_pre_ping` 的作用（防过期连接）
- [ ] `expire_on_commit=False` 的含义
- [ ] FastAPI `Depends` 依赖注入的工作方式

### 面试可能问

**Q1**：连接池满了会发生什么？怎么处理？

**A**：`max_overflow` 允许临时超出 `pool_size`，最多 `pool_size + max_overflow` 个连接。如果全部用满，新请求会等待 `pool_timeout` 秒（这里设 30 秒），超时后抛出 `TimeoutError`。增大 `pool_size` 或优化查询（减少慢查询）可以解决。

**Q2**：为什么 `pool_pre_ping=True`？不设会怎样？

**A**：数据库服务重启后，旧的 TCP 连接已断开，但连接池不知道。取连接时 `pool_pre_ping` 会先发一条 `SELECT 1` 确认连接有效，失效则自动重建。不设的话，请求会报 `connection was closed` 错误。

**Q3**：`expire_on_commit=False` 到底是什么？

**A**：SQLAlchemy 默认在 `session.commit()` 后把所有对象标记为"过期"，下次访问属性会重新从数据库加载。设为 False 表示 commit 后对象还可以继续用，适合需要在缓存中保留对象的场景。

### 生产环境改进点

1. **环境变量**：生产环境密码不应该在 `.env` 里，通过 Docker secrets 或 K8s secrets 注入
2. **连接数调优**：`pool_size` 应该根据实际并发量调整，过大浪费内存
3. **数据库备份**：生产环境需要配置定时备份脚本

---

## 六、学习自检与问答实录

### 问题 1：为什么用 Docker Compose 而不是直接装 PostgreSQL？

**学生答**：可以不污染本机环境

**评价**：✅ 正确。

补充说明：Docker Compose 让 PostgreSQL 跑在隔离容器里，不像传统安装那样改注册表、加服务、开机自启。`docker compose down` 就彻底消失。额外好处：
- 团队环境一致（所有人用同一版本 PostgreSQL 16）
- 一键销毁重建（`docker compose down -v`）
- 生产环境部署方式一致

---

### 问题 2：连接池是什么？为什么要设 `pool_size=20`？

**学生答**：连接池是请求队列，设置最大连接

**纠正**：连接池不是"请求队列"，是**预建好的连接仓库**。

打个比方：

| | 你的理解（请求队列） | 实际（连接池） |
|---|---|---|
| 像什么 | 银行排队叫号 | 共享单车停靠点 |
| 谁来谁走 | 请求排着等 | 连接早就准备好了 |
| 用的时候 | 等前面的人办完 | 直接骑走一辆 |
| 用完 | 走人 | 还回车桩，下一个人骑 |

所以 `pool_size=20` 的意思是：**预先建好 20 个数据库连接放在池子里**，请求来了直接取，用完还回去。

```python
# 不用连接池：每个请求新建（慢，50ms+）
async def bad():
    conn = await asyncpg.connect(url)  # TCP 握手 + 认证
    result = await conn.fetch("SELECT ...")
    await conn.close()

# 用连接池：直接从池子里取（快，< 1ms）
async def good(session):
    result = await session.execute(text("SELECT ..."))  # 复用已有连接
```

---

### 问题 3：`get_db()` 为什么用 `try / finally`？

**学生答**：不知道

**解答**：

```python
async def get_db():
    async with async_session_factory() as session:
        try:
            yield session          # ① 把 session 交给业务代码
        finally:
            await session.close()  # ② 不管成功还是报错，都执行这行
```

两种情况：

| 场景 | `yield` 之后 | `finally` 执行？ |
|------|-------------|-----------------|
| 正常 | 业务代码执行完 | ✅ 执行，session 正常关闭 |
| 异常 | 业务代码抛异常 | ✅ **仍然执行**，session 正常关闭 |

如果去掉 `finally`：
- 正常情况照样关 ✅
- 抛异常时 → `session.close()` **不会执行** → 连接泄漏 ❌

**连接泄漏的后果**：这个连接永远不会还给连接池。一台服务器跑一天，20 个连接漏光，所有新请求全部卡死，只能重启服务。

**一句话**：`try / finally` 保证"不管代码有没有 bug，连接一定会归还"。