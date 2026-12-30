# Phase 2-1：FastAPI 项目骨架 + 配置管理

> **教学时间**：2026-12-28  
> **对应源码**：`backend/app/main.py`、`backend/app/core/config.py`、`backend/.env`

---

## 一、功能需求分析

### 做什么？

搭建一个可运行的 Python Web 服务骨架。用户访问 `http://localhost:8000/docs` 可以看到自动生成的 API 文档。

### 为什么需要？

这是整个项目的第一行可运行代码——在此之前只有设计文档。它的目标是验证"整条链路能跑通"：

```
pip install → Python import → uvicorn 启动 → 浏览器访问 docs 页面
```

任何一个环节出问题（缺依赖、端口占用、环境变量配错），现在就能发现，而不是写到一半才发现。

### 在系统中的位置？

整个后端是分层架构：

```
HTTP 请求
  → Uvicorn（ASGI 服务器：接收 TCP 连接）
    → FastAPI（路由分发：把 URL 匹配到函数）
      → 业务逻辑层
        → ORM 数据模型层
          → PostgreSQL
```

`main.py` 是 **组装中心**，不是业务逻辑。它只做三件事：**加载配置 → 挂载模块 → 启动服务**。

---

## 二、核心技术讲解

### 2.1 FastAPI vs 其他 Python Web 框架

| 框架 | 定位 | 不用它的理由 |
|------|------|------------|
| **FastAPI** | 异步 API 框架，类型驱动 | ✅ 本项目选择 |
| Flask | 轻量 Web 框架 | 不支持原生异步，没有自动 API 文档 |
| Django | 全栈框架（ORM + 模板 + 后台） | 太重，我们只需要 API |
| Sanic | 也是异步框架 | 生态和社区不如 FastAPI |

**FastAPI 的核心卖点**：用 Python 类型提示自动做三件事：
1. **请求参数校验** — 类型不匹配自动返回 422
2. **响应数据序列化** — dict/Pydantic 对象自动转 JSON
3. **生成 API 文档** — `/docs` 页面自动生成，可在线调试

### 2.2 WSGI vs ASGI（面试重点）

```
WSGI（同步）：一个请求 → 一个线程 → 处理完 → 下一个
ASGI（异步）：一个请求 → 可以暂停去处理另一个 → 再回来继续
```

**同步模式的瓶颈**：线程在等待数据库返回结果的 100ms 里什么也做不了，只能白白占用。

**异步模式**：`await` 关键字告诉 Python："我要等数据库了，你先处理别的请求，我好了再叫我。"

本项目选择 ASGI + FastAPI 的原因：后续的 Agent 需要并发调用多个工具（查订单 + 查物流 + 查知识库），同步模式下这些调用串行执行会很慢。

### 2.3 Uvicorn 是什么？

- Uvicorn = ASGI 协议的**服务器实现**（接收 TCP 连接，解析 HTTP）
- FastAPI = ASGI 协议的**框架**（把 URL 匹配到函数，处理请求逻辑）

类比：Spring Boot（框架）和 Tomcat（服务器）。

### 2.4 Pydantic 与 pydantic-settings

**Pydantic**：把 Python 类型提示变成运行时数据校验：

```python
class CreateUserRequest(BaseModel):
    username: str    # 必须是字符串
    age: int         # 必须是整数
    email: str       # 不能缺少

# FastAPI 在调用函数前自动用这个类校验请求体
```

没有 Pydantic，每个字段的类型检查、缺失检查、格式验证都要手写几十行 if/else。

**pydantic-settings**：Pydantic 的扩展，专门用来读环境变量。核心原理：

```python
class Settings(BaseSettings):
    DB_HOST: str = "localhost"   # 默认值
    # 启动时自动读 .env 文件 → 系统环境变量 → 代码默认值
```

配置优先级（从高到低）：
1. 系统环境变量（`export DB_HOST=...`）
2. `.env` 文件
3. 代码中的默认值

### 2.5 12-Factor App 配置原则

SaaS 应用开发的 12 条最佳实践，其中第三条：**"配置与代码严格分离"**。

核心思想：同一个构建产物（代码），通过不同的环境变量注入，可以部署到开发/测试/生产环境，而不需要修改代码。

```
❌ 坏：密码写在代码里
DATABASE_URL = "postgresql://user:mypassword@localhost/db"

✅ 好：从环境变量读取
DATABASE_URL = os.getenv("DATABASE_URL")
```

`.env` 文件本身**不能提交到 Git**（在 `.gitignore` 里），否则密码就泄露了。

---

## 三、代码逐段讲解

### 3.1 config.py

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",        # ① 从 .env 读取
        env_file_encoding="utf-8",
        case_sensitive=True,    # ② 变量名大小写敏感
        extra="ignore",         # ③ 忽略未知环境变量
    )
```

- ① `env_file=".env"`：让 pydantic-settings 自动查找 `.env` 文件
- ② `case_sensitive=True`：`debug` 和 `DEBUG` 是两个不同的变量
- ③ `extra="ignore"`：如果有人在系统环境变量里塞了未定义的变量，不会导致应用崩溃（安全考虑）

每个字段声明：

```python
    DB_HOST: str = "localhost"   # 类型注解 → 自动类型转换
    DB_PORT: int = 5432          # .env 里的字符串 "5432" 自动变成整数
    DEBUG: bool = True           # "true" / "false" / "1" / "0" 都能识别
```

### 3.2 @property：计算属性

```python
@property
def DATABASE_URL(self) -> str:
    return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
           f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
```

`@property` 让 `settings.DATABASE_URL` 看起来像属性，但值是根据其他字段**实时计算**的。如果你的 `DB_HOST` 变了，`DATABASE_URL` 自动变，不需要手动拼接。

> **面试可能问**：为什么有两个数据库 URL（`DATABASE_URL` 和 `DATABASE_URL_SYNC`）？
>
> **答**：异步驱动（`asyncpg`）给 FastAPI 用，同步驱动（`psycopg2`）给 Alembic 数据库迁移工具用。Alembic 的迁移命令是同步执行的，不支持 asyncpg。

### 3.3 全局单例

```python
settings = Settings()  # 文件底部，全局唯一实例
```

整个项目用 `from app.core.config import settings` 导入这个单例。不会重复读 `.env`，也保证所有模块拿到的是同一份配置。

### 3.4 main.py

**Lifespan（生命周期管理）**：

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---- startup ----         # 服务启动时执行
    setup_logging()
    logger.info("app_starting", ...)
    yield                       # ← 服务运行中
    # ---- shutdown ----        # 服务关闭时执行
    await engine.dispose()      # 关闭数据库连接池
```

`yield` 之前的代码在服务启动时执行一次（初始化日志）。`yield` 之后的代码在服务关闭时执行（释放数据库连接）。

**FastAPI 实例创建**：

```python
app = FastAPI(
    title=settings.APP_NAME,
    docs_url="/docs" if settings.DEBUG else None,   # 生产环境关闭文档
    lifespan=lifespan,
)
```

`docs_url=None` 在生产环境隐藏 `/docs` 页面，防止泄露 API 信息。

**挂载路由**：

```python
from app.api.auth import router as auth_router
app.include_router(auth_router)
```

每个业务模块定义自己的 `router`，然后在 `main.py` 统一挂载。这是**关注点分离**——auth 模块不需要知道 products 模块的存在。

---

## 四、实际运行过程

以"访问健康检查接口"为例：

```
1. 浏览器 GET http://localhost:8000/api/v1/health

2. Uvicorn 收到 TCP 数据包，解析 HTTP 请求
   → Method: GET, Path: /api/v1/health

3. FastAPI 匹配路由
   → @app.get("/api/v1/health") 匹配成功
   → 调用 health_check() 函数

4. 函数返回 dict: {"status": "healthy", ...}

5. FastAPI 自动序列化 dict → JSON 字符串

6. Uvicorn 把 JSON 放入 HTTP Response → 返回浏览器
```



---

## 五、运行与测试

### 启动服务

```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

参数解释：
- `app.main:app` — 模块 `app.main` 里的 `app` 变量（FastAPI 实例）
- `--reload` — 代码改动后自动重启（仅开发环境）
- `--host 0.0.0.0` — 监听所有网络接口
- `--port 8000` — 端口号

### 验证

| URL | 预期 |
|-----|------|
| `http://localhost:8000/docs` | Swagger UI 接口文档 |
| `http://localhost:8000/api/v1/health` | `{"status": "healthy", ...}` |

### 常见错误

| 错误 | 原因 | 解决 |
|------|------|------|
| `ModuleNotFoundError: fastapi` | 没装依赖 | `pip install -r requirements.txt` |
| `Address already in use` | 8000 端口被占用 | 换端口或关掉占用进程 |
| `structlog AttributeError` | 依赖版本不兼容 | 锁定版本或用兼容 API |

---

## 六、知识点总结

### 必须掌握

- [ ] FastAPI 的三层定位（路由、校验、文档）
- [ ] ASGI vs WSGI 的区别，为什么选 ASGI
- [ ] Pydantic BaseSettings 的配置优先级
- [ ] `@property` 的作用：只读计算属性
- [ ] 全局单例 `settings = Settings()` 的目的
- [ ] `.env` 不入库（`.gitignore`）的原因

### 面试可能问

**Q1**：FastAPI 和 Flask 有什么区别？为什么选 FastAPI？

**A**：FastAPI 原生支持异步（`async/await`），自动生成 API 文档（Swagger），用 Python 类型提示做参数校验。Flask 需要插件才能实现这些功能，而且核心是同步的。本项目有 Agent 需要并发调用多个工具，异步模型更适合。

**Q2**：说说 `await` 和同步调用的区别？

**A**：同步调用 `db.query()` 会阻塞当前线程直到结果返回，期间线程不能做任何事。`await db.query()` 在等待数据库响应时把控制权交还给事件循环，让其他请求可以使用这个线程。一个线程就能处理成千上万个并发连接。

**Q3**：`extra="ignore"` 是干什么的？为什么要设置？

**A**：告诉 pydantic 忽略 `.env` 或系统环境变量中未在 `Settings` 类里定义的字段。如果没有这个设置，有人往系统环境变量里塞了多余的变量，应用启动时会直接报错崩溃。这是防御性编程。

### 生产环境改进点

1. **依赖锁定**：`requirements.txt` 应该改成 `requirements.lock`（`pip freeze`），避免 CI/CD 环境装到不兼容的新版
2. **Docker secrets**：生产环境的密码不应该存在 `.env` 里，应该通过 Docker secrets 注入
3. **多环境配置**：开发/测试/生产三套 `.env`（如 `.env.dev` / `.env.prod`）

---

## 七、学习自检与问答实录

### 问题 1：改端口要改哪里？

**学生答**：改 config 第 39 行

**纠正**：应该改 `.env` 第 14 行，不是 `config.py` 第 39 行。

原因：

| 位置 | 内容 | 优先级 |
|------|------|--------|
| `.env` 第 14 行 | `PORT=8000` | **高** |
| `config.py` 第 39 行 | `PORT: int = 8000` | 低（仅当 `.env` 没有时才生效） |

因为 `.env` 优先级高于代码默认值：
- ✅ 改 `.env` 第 14 行 `PORT=9000` → 端口变成 9000
- ❌ 只改 `config.py` 第 39 行 → 没用，`.env` 会覆盖它

**记忆方式**：`config.py` 里的 `= 8000` 是兜底默认值，`.env` 是主角。主角有台词时兜底不发声。

---

### 问题 2：配置优先级？

**学生答**：config 优先级高

**纠正**：优先级反了。

正确顺序（从高到低）：

```
1. 系统环境变量  ← 最高（export PORT=9000 会覆盖一切）
2. .env 文件     ← 中间
3. config.py 默认值 ← 最低（仅当上面两个都不存在时才用）
```

**验证测试**：如果 `.env` 里写 `DEBUG=false`，`config.py` 里写 `DEBUG: bool = True`，启动后 `settings.DEBUG` 是什么？

**学生答**：`False`

**正确** ✅。`.env` 覆盖代码默认值。

---

### 问题 3：`docs_url` 条件表达式？

**学生答**：不知道

**解答**：

```python
docs_url = "/docs" if settings.DEBUG else None
#          ↑                  ↑                ↑
#    开发环境时            如果DEBUG=True    生产环境时
#    docs页面挂在/docs     就启用docs         docs_url=None=禁掉这个页面
```

**好处**：开发时自己看 `/docs` 调试接口，但部署到公网后（`DEBUG=False`），攻击者无法访问 `/docs` 来研究 API 结构，减少信息泄露风险。

---

### 要点总结

这三个问题的核心都指向同一个概念：**配置优先级**。`.env` 文件优先级高于代码默认值。修改运行时行为应该改 `.env`，`config.py` 里的值只作为兜底。