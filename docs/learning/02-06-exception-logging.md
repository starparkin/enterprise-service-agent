# Phase 2-6：统一异常处理与日志

> **教学时间**：2026-12-28  
> **对应源码**：`backend/app/core/exceptions.py`、`exception_handlers.py`、`logging.py`

---

## 一、功能需求分析

### 做什么？

定义一套标准：业务异常统一用 `AppException`（带错误码），FastAPI 自动捕获所有异常转成标准 JSON，日志用 `structlog`（方便以后接入 ELK/Grafana）。

### 为什么需要？

没有统一异常时，不同接口返回格式乱七八糟：有的返 `{"error": "..."}`，有的抛 `HTTPException`，有的 500 时 FastAPI 默认返回 HTML 页面。前端没法写一套解析逻辑。

有了统一异常：所有接口返回 `{"code": 20000, "message": "...", "data": ...}`，前端只需写一套代码。

---

## 二、核心技术讲解

### 2.1 `AppException` 家族

```python
class AppException(Exception):
    def __init__(self, code, message, status_code=400):
        self.code = code
        self.message = message
        self.status_code = status_code

# 7 种子异常，只改三个参数
class NotFoundException(AppException):
    def __init__(self, resource, resource_id):
        super().__init__(code=404, message=f"{resource}(id={resource_id})不存在", status_code=404)

class UnauthorizedException(AppException):
    def __init__(self, message="未登录"):
        super().__init__(code=401, message=message, status_code=401)
```

| 异常类 | HTTP 状态码 | 业务码 | 场景 |
|--------|-----------|--------|------|
| `BadRequestException` | 400 | 400 | 请求参数不合法 |
| `UnauthorizedException` | 401 | 401 | 没登录 |
| `ForbiddenException` | 403 | 403 | 没权限 |
| `NotFoundException` | 404 | 404 | 资源不存在 |
| `ConflictException` | 409 | 409 | 数据冲突（用户名已注册） |
| `TooManyRequestsException` | 429 | 429 | 请求太频繁 |
| `InternalServerException` | 500 | 500 | 服务器内部错误 |

### 2.2 exception_handlers：拦截 + 兜底

```python
app.add_exception_handler(AppException, handle_app_exception)
app.add_exception_handler(HTTPException, handle_http_exception)
app.add_exception_handler(Exception, handle_unexpected_exception)  # 👈 兜底
```

**最后一个 `Exception`（大写的 E）是兜底 handler**。类比：渔网——前面几个网眼捞具体品种（金枪鱼=AppException，鲑鱼=HTTPException），最后一张网眼极细的网捞所有"我也不知道是什么的鱼"（数据库崩了、内存溢出……）。没有这张兜底网，未知错误会以 FastAPI 默认 HTML 页面形式返回，前端直接报错。

### 2.3 structlog：结构化日志

传统日志 vs 结构化日志：

```
# 传统日志（纯文本）
print(f"[ERROR] 用户 123 登录失败 IP=192.168.1.1")
→ 想查"过去一周所有 IP=192.168.1.1 的登录失败"？只能用 grep 配合正则，麻烦且容易漏

# structlog（JSON 行）
logger.info("login_failed", user_id=123, ip="192.168.1.1")
→ {"event": "login_failed", "user_id": 123, "ip": "192.168.1.1", "level": "info"}
→ 接入 ELK 后直接搜字段：event=login_failed AND ip=192.168.1.1
```

本质区别：**纯文本需要人来理解，结构化日志机器可以直接按字段查询**——就像 Excel 表格（每列有标题）和一段散文的区别。

---

## 三、代码结构

```
backend/app/core/
├── exceptions.py            # 异常类定义
├── exception_handlers.py    # FastAPI 拦截器注册
└── logging.py               # structlog 配置 + 请求日志中间件
```

---

## 四、代码逐段讲解

### exceptions.py

```python
class AppException(Exception):
    def __init__(self, code: int, message: str, status_code: int = 400):
        self.code = code          # 业务错误码（如 1001）
        self.message = message    # 人类可读描述
        self.status_code = status_code  # HTTP 状态码
```

7 种子异常全部继承它，区别在于传不同的 `code`、`message`、`status_code`。

### exception_handlers.py

```python
async def handle_app_exception(request: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message, "data": None},
    )
```

无论哪个子异常（NotFoundException、ConflictException...），都转成同一个 JSON 格式。

### logging.py

```python
@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    logger.info("request", method=request.method, path=request.url.path,
                status_code=response.status_code, duration_ms=round(duration*1000, 2))
    return response
```

每个请求进来到出去，自动记录：方法、路径、状态码、耗时。

---

## 五、知识点总结

### 必须掌握
- [ ] `AppException` 统一业务异常（code + message + status_code）
- [ ] `exception_handlers.py` 拦截所有异常，返回统一 JSON
- [ ] 最后一个 `Exception` handler 是兜底网，防止未知错误返回 HTML
- [ ] `structlog` 结构化日志 = 给每行日志打字段标签，方便机器查询

### 面试可能问

**Q**：统一异常处理的好处是什么？

**A**：前后端约定一致的响应格式，前端只需写一套解析逻辑。API 从"有的返回 error 有的抛 HTML 页面"变成完全可预期。

---

## 六、学习自检与问答实录

### 问题 1：为什么注册了具体的异常 handler 还不够，还要注册 `Exception`（大 E）？

**学生答**：不知道。

**解答**：类比渔网——前面几个网眼捞特定品种（AppException、HTTPException），最后一张网眼极细的网捞所有未预期的鱼（数据库崩了、内存溢出）。没有这张兜底网，未知错误会以 FastAPI 默认 HTML 页面形式返回，前端收到 HTML 而不是 JSON 直接报错。

### 问题 2：structlog 输出的 JSON 和普通 print() 输出的纯文本有什么本质区别？

**学生答**：不知道。

**解答**：纯文本需要人来理解——"用户 123 登录失败 IP=192.168.1.1"这句话的含义只有人读了才知道。JSON 结构化日志机器可以直接按字段查询（`event=login_failed AND ip=192.168.1.1`）——就像 Excel 表格（每列有标题）和一段散文的区别。以后接入 ELK/Grafana，直接搜字段，不用写正则。