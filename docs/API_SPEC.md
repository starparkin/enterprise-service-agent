# API 接口规范

> Enterprise Service Agent — 企业智能售后运营 Agent 平台
>
> 版本：v1.0 | 协议：RESTful + SSE | 文档：FastAPI 自动生成 OpenAPI（/docs）
>
> **实现状态（2026-12-29）**：✅ 2.0 健康检查 · ✅ 2.1 认证 · ✅ 2.3 商品管理 · ✅ 2.4 订单管理 · ✅ 2.7 工单管理 · ✅ 2.8 人工审批 · ⏳ 2.5 会话 · ⏳ 2.6 Agent · ⏳ 2.9 知识库 · ⏳ 2.10 监控 · ⏳ 2.11 评估

---

## 一、通用规范

### 1.1 基础 URL

```
开发环境：http://localhost:8000/api/v1
生产环境：https://{domain}/api/v1
```

### 1.2 认证方式

```
Authorization: Bearer {JWT_TOKEN}
```

- JWT 过期时间：`access_token` 30 分钟，`refresh_token` 7 天
- 除登录、注册外，所有接口需携带 Token
- 401 时前端自动尝试刷新 Token

### 1.3 统一响应格式

#### 成功

```json
{
  "code": 0,
  "message": "success",
  "data": { ... },
  "request_id": "uuid"
}
```

#### 分页成功

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [ ... ],
    "total": 100,
    "page": 1,
    "page_size": 20
  },
  "request_id": "uuid"
}
```

#### 失败

```json
{
  "code": 40001,
  "message": "订单不存在",
  "detail": "Order with id 123 not found",
  "request_id": "uuid"
}
```

### 1.4 HTTP 状态码

| 状态码 | 含义 |
|--------|------|
| 200 | 成功 |
| 201 | 创建成功 |
| 400 | 请求参数错误 |
| 401 | 未认证 |
| 403 | 无权限 |
| 404 | 资源不存在 |
| 409 | 资源冲突（如重复操作） |
| 422 | 参数校验失败 |
| 429 | 请求限流 |
| 500 | 服务器内部错误 |

### 1.5 分页参数

```
GET /api/v1/orders?page=1&page_size=20&sort_by=created_at&sort_order=desc
```

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| page | int | 1 | 页码（从 1 开始） |
| page_size | int | 20 | 每页条数（最大 100） |
| sort_by | str | created_at | 排序字段 |
| sort_order | str | desc | asc / desc |

---

## 二、接口列表

---
### 2.0 系统健康检查 `GET /api/v1/health`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /health | 服务存活检查 | 公开 |
| GET | /health/db | 数据库连接检查 | 公开 |

#### GET /health

```json
// Response (200)
{
  "status": "healthy",
  "service": "Enterprise Service Agent",
  "version": "0.1.0",
  "debug": true
}
```

#### GET /health/db

```json
// Response — 连接成功 (200)
{
  "database": "connected",
  "result": "1"
}
```

> 失败不抛 500，返回 `"database":"disconnected"` + `"error"`，便于负载均衡器健康探测。

---

### 2.1 认证模块 `POST /api/v1/auth`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| POST | /auth/login | 用户登录 | 公开 |
| POST | /auth/register | 用户注册 | 公开 |
| POST | /auth/refresh | 刷新 Token | 公开（需 refresh_token） |
| POST | /auth/logout | 退出登录 | 已认证 |
| GET | /auth/me | 获取当前用户信息 | 已认证 |

#### POST /auth/login

```json
// Request
{
  "username": "customer01",
  "password": "password123"
}

// Response
{
  "code": 0,
  "data": {
    "access_token": "eyJ...",
    "refresh_token": "eyJ...",
    "token_type": "bearer",
    "expires_in": 1800,
    "user": {
      "id": "uuid",
      "username": "customer01",
      "role": "customer",
      "display_name": "张三"
    }
  }
}
```

---

### 2.2 用户管理 `GET/POST/PUT/DELETE /api/v1/users`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /users | 用户列表（分页） | admin |
| GET | /users/{id} | 用户详情 | admin / 本人 |
| POST | /users | 创建用户 | admin |
| PUT | /users/{id} | 更新用户 | admin / 本人 |
| DELETE | /users/{id} | 删除用户（软删除） | admin |

---

### 2.3 商品管理 `GET/POST/PUT/DELETE /api/v1/products`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /products | 商品列表（支持分类筛选） | 已认证 |
| GET | /products/{id} | 商品详情 | 已认证 |
| POST | /products | 新增商品 | admin |
| PUT | /products/{id} | 更新商品 | admin |
| DELETE | /products/{id} | 下架商品 | admin |

#### GET /products

```
查询参数：
  ?category=电子产品        # 分类筛选
  ?keyword=耳机            # 关键词搜索
  ?page=1&page_size=20    # 分页
```

---

### 2.4 订单管理 `GET /api/v1/orders`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /orders | 订单列表 | customer（本人）/ agent / admin |
| GET | /orders/{id} | 订单详情（含商品明细） | customer（本人）/ agent / admin |
| GET | /orders/{id}/logistics | 订单物流信息 | customer（本人）/ agent / admin |

```
查询参数：
  ?status=delivered       # 状态筛选
  ?user_id=uuid          # 按用户筛选（agent/admin）
  ?start_date=2026-01-01 # 日期范围
  ?end_date=2026-12-31
```

#### GET /orders/{id}

```json
// Response
{
  "code": 0,
  "data": {
    "id": "uuid",
    "order_no": "20260001",
    "status": "delivered",
    "total_amount": 299.00,
    "user": { "id": "uuid", "username": "customer01", "display_name": "张三" },
    "items": [
      {
        "product": { "id": "uuid", "sku": "SKU-001", "name": "无线耳机", "category": "电子产品", "price": 299.00 },
        "quantity": 1,
        "unit_price": 299.00
      }
    ],
    "logistics": {
      "tracking_no": "SF1234567890",
      "carrier": "顺丰速运",
      "status": "delivered",
      "shipped_at": "2026-01-10T10:00:00Z",
      "delivered_at": "2026-01-12T15:30:00Z"
    },
    "paid_at": "2026-01-08T09:00:00Z",
    "delivered_at": "2026-01-12T15:30:00Z",
    "created_at": "2026-01-08T08:30:00Z"
  }
}
```

---

### 2.5 会话管理 `GET/POST/DELETE /api/v1/conversations`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /conversations | 会话列表 | 已认证（本人） |
| POST | /conversations | 创建新会话 | 已认证 |
| GET | /conversations/{id} | 会话详情（含消息列表） | 已认证（本人） |
| DELETE | /conversations/{id} | 删除会话 | 已认证（本人） |
| GET | /conversations/{id}/messages | 消息列表 | 已认证（本人） |

#### POST /conversations

```json
// Request
{
  "title": "售后咨询"
}

// Response
{
  "code": 0,
  "data": {
    "id": "uuid",
    "title": "售后咨询",
    "status": "active",
    "created_at": "2026-01-15T10:00:00Z"
  }
}
```

---

### 2.6 Agent 对话 `POST /api/v1/agent`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| POST | /agent/chat | 发送消息（SSE 流式响应） | 已认证 |

#### POST /agent/chat（SSE 流式）

```json
// Request
{
  "conversation_id": "uuid",
  "message": "我的订单 20260001 中的耳机可以退款吗？"
}

// SSE Event Stream
event: thinking
data: {"content": "正在分析用户意图..."}

event: tool_call
data: {"tool": "get_order_info", "params": {"order_no": "20260001"}, "status": "running"}

event: tool_result
data: {"tool": "get_order_info", "result": {...}, "status": "success"}

event: message
data: {"content": "您的订单 ", "chunk": true}

event: message
data: {"content": "20260001 中的无线耳机已于 1月12日签收。根据售后政策..."}

event: approval_required
data: {"ticket_id": "uuid", "type": "refund", "reason": "退款金额 299.00 元需人工审批"}

event: done
data: {"agent_run_id": "uuid", "ticket_id": "uuid", "status": "pending_approval"}
```

**SSE 事件类型**：

| 事件 | 说明 |
|------|------|
| thinking | Agent 思考过程 |
| tool_call | 工具调用开始 |
| tool_result | 工具调用结果 |
| message | 对话内容（chunk 为 true 时流式拼接） |
| knowledge_source | 引用的知识来源 |
| approval_required | 需要人工审批 |
| error | 执行异常 |
| done | 对话完成 |

---

### 2.7 工单管理 `GET/POST/PUT /api/v1/tickets`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /tickets | 工单列表 | agent / admin（本人创建的工单） |
| GET | /tickets/{id} | 工单详情 | 有权限的用户 |
| POST | /tickets | 创建工单（手动） | 已认证 |
| PUT | /tickets/{id}/status | 更新工单状态 | agent / admin |
| POST | /tickets/{id}/assign | 分配工单 | admin |
| GET | /tickets/{id}/records | 工单处理记录 | 有权限的用户 |

#### GET /tickets

```
查询参数：
  ?status=pending          # 状态筛选
  ?type=refund             # 类型筛选
  ?priority=high           # 优先级筛选
  ?user_id=uuid            # 客户筛选
  ?assigned_to=uuid        # 指派人筛选
```

#### GET /tickets/{id}

```json
// Response
{
  "code": 0,
  "data": {
    "id": "uuid",
    "ticket_no": "TK-20260001",
    "type": "refund",
    "priority": "normal",
    "status": "pending_approval",
    "customer_issue": "订单 20260001 中的耳机无法正常使用，申请退款",
    "agent_intent": "refund_request",
    "agent_solution": {
      "action": "refund",
      "amount": 299.00,
      "reason": "商品质量问题，符合售后政策 7 天无理由退货",
      "policy_ref": "电子产品售后政策 v2.0 第3条"
    },
    "customer": { "id": "uuid", "display_name": "张三" },
    "order": { "id": "uuid", "order_no": "20260001", "status": "delivered" },
    "created_at": "2026-01-15T10:05:00Z"
  }
}
```

---

### 2.8 人工审批 `GET/POST /api/v1/approvals`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /approvals | 审批任务列表 | approver / admin |
| GET | /approvals/{id} | 审批详情 | approver / admin |
| POST | /approvals/{id}/approve | 批准 | approver / admin |
| POST | /approvals/{id}/reject | 拒绝 | approver / admin |

#### GET /approvals

```
查询参数：
  ?status=pending          # 待审批 / 已审批
```

#### POST /approvals/{id}/approve

```json
// Request
{
  "comment": "核实无误，同意退款"
}

// Response
{
  "code": 0,
  "data": {
    "id": "uuid",
    "status": "approved",
    "approved_at": "2026-01-15T11:00:00Z"
  }
}
```

#### POST /approvals/{id}/reject

```json
// Request
{
  "comment": "超出退货期限，不予退款"
}
```

---

### 2.9 知识库管理 `GET/POST/DELETE /api/v1/knowledge`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /knowledge/bases | 知识库列表 | 已认证 |
| POST | /knowledge/bases | 创建知识库 | admin |
| GET | /knowledge/bases/{id} | 知识库详情 | 已认证 |
| DELETE | /knowledge/bases/{id} | 删除知识库 | admin |
| GET | /knowledge/bases/{id}/documents | 文档列表 | 已认证 |
| POST | /knowledge/bases/{id}/documents/upload | 上传文档 | admin |
| DELETE | /knowledge/documents/{id} | 删除文档 | admin |
| POST | /knowledge/search | 知识检索测试 | 已认证 |

#### POST /knowledge/bases/{id}/documents/upload

```
Content-Type: multipart/form-data

字段：
  file: 二进制文件（.pdf / .docx / .txt / .md）
  metadata: JSON 字符串（可选）
```

#### POST /knowledge/search

```json
// Request
{
  "knowledge_base_id": "uuid",
  "query": "电子产品拆封后还能退款吗？",
  "top_k": 5,
  "rerank": true
}

// Response
{
  "code": 0,
  "data": {
    "results": [
      {
        "chunk_id": "uuid",
        "document_name": "电子产品售后政策.md",
        "content": "电子产品自签收之日起 7 天内，如包装完好、配件齐全，可申请无理由退货...",
        "score": 0.92,
        "metadata": { "page": 3, "chunk_index": 5 }
      }
    ],
    "total_hits": 12
  }
}
```

---

### 2.10 Agent 执行监控 `GET /api/v1/monitoring`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /monitoring/runs | Agent 执行记录列表 | agent / admin |
| GET | /monitoring/runs/{id} | 执行详情（含工具调用） | agent / admin |
| GET | /monitoring/runs/{id}/trajectory | 工作流执行轨迹 | agent / admin |
| GET | /monitoring/stats | 聚合统计 | agent / admin |
| GET | /monitoring/costs | Token / 成本统计 | admin |

#### GET /monitoring/stats

```json
// Response
{
  "code": 0,
  "data": {
    "today": {
      "total_runs": 56,
      "successful_runs": 52,
      "failed_runs": 2,
      "interrupted_runs": 2,
      "success_rate": 92.86,
      "avg_duration_ms": 3200
    },
    "token_usage": {
      "total_input_tokens": 125000,
      "total_output_tokens": 48000,
      "total_cost_usd": 0.15
    },
    "tool_calls": {
      "total": 234,
      "top_tools": [
        { "name": "get_order_info", "count": 78 },
        { "name": "search_after_sales_policy", "count": 65 }
      ]
    }
  }
}
```

---

### 2.11 评估中心 `GET/POST /api/v1/evaluation`

| 方法 | 路径 | 说明 | 权限 |
|------|------|------|------|
| GET | /evaluation/cases | 评估案例列表 | admin |
| POST | /evaluation/cases/import | 导入案例（JSON/CSV） | admin |
| POST | /evaluation/run | 执行评估 | admin |
| GET | /evaluation/results | 评估结果列表 | admin |
| GET | /evaluation/results/{id} | 单次评估详情 | admin |
| GET | /evaluation/reports | 历史评估报告 | admin |
| GET | /evaluation/reports/{id}/export | 导出报告（JSON/CSV/MD） | admin |

#### POST /evaluation/run

```json
// Request
{
  "case_ids": ["uuid1", "uuid2"],  // 不传则全量
  "run_name": "v2.1 提示词优化测试"
}

// Response
{
  "code": 0,
  "data": {
    "run_id": "uuid",
    "total_cases": 100,
    "status": "running"
  }
}
```

---

## 三、错误码定义

| 错误码 | 说明 |
|--------|------|
| 0 | 成功 |
| 40001 | 参数缺失 |
| 40002 | 参数格式错误 |
| 40003 | 订单不存在 |
| 40004 | 商品不存在 |
| 40005 | 工单不存在 |
| 40006 | 文档不存在 |
| 40007 | 知识库不存在 |
| 40101 | 未认证 |
| 40102 | Token 过期 |
| 40103 | Token 无效 |
| 40301 | 无权访问该订单 |
| 40302 | 无权操作该工单 |
| 40303 | 无权审批 |
| 40901 | 重复提交（幂等键冲突） |
| 40902 | 工单状态不允许该操作 |
| 40903 | 订单状态不允许退款 |
| 42201 | 参数校验失败 |
| 42901 | 请求过于频繁 |
| 50001 | 数据库错误 |
| 50002 | 模型 API 调用失败 |
| 50003 | 工具执行超时 |
| 50004 | 工作流执行异常 |

---

## 四、接口设计原则

1. **资源导向**：URL 使用名词复数形式（`/orders`、`/tickets`）
2. **无状态**：除认证外不依赖服务端 Session，状态由 JWT 承载
3. **版本控制**：通过 URL 前缀 `/api/v1` 管理
4. **幂等性**：POST 创建资源、PUT 全量更新、PATCH 部分更新（按需）
5. **可观测**：每个响应携带 `request_id`，可追溯全链路日志
6. **限流**：关键接口实施 IP + 用户级别限流

---

## 五、SSE 流式响应约定

Agent 对话接口使用 SSE（Server-Sent Events）实现流式输出。

### 客户端示例

```javascript
const eventSource = new EventSource('/api/v1/agent/chat', {
  // SSE 不支持自定义 Header，改用 POST + fetch 读取 ReadableStream
});

// 推荐使用 fetch + ReadableStream
const response = await fetch('/api/v1/agent/chat', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${token}`
  },
  body: JSON.stringify({ conversation_id, message })
});

const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  // 解析 SSE 事件
  parseSSE(decoder.decode(value));
}
```

### 连接管理

- 客户端断开连接时，服务端检测并中断 Agent 执行
- 每次连接超时 120 秒，超时前发送 `event: heartbeat`
- 异常时发送 `event: error` 并关闭连接