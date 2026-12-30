# API 接口规范

> Enterprise Service Agent — 企业智能售后运营 Agent 平台
>
> 版本：v1.0 | 协议：RESTful + SSE | 文档：FastAPI 自动生成 OpenAPI（/docs）
>
> **实现状态（2026-12-30 阶段八收尾更新）**：✅ 2.0 健康检查 · ✅ 2.1 认证 · ✅ 2.3 商品管理 · ✅ 2.4 订单管理 · ✅ 2.5 会话 · ✅ 2.6 Agent 对话（SSE） · ✅ 2.7 工单/退款 · ✅ 2.8 人工审批 · ✅ 2.9 知识库（RAG） · ✅ 2.10 监控 · ⏳ 2.2 用户管理 · ⏳ 2.11 评估
>
> 已实现部分的**路径 / 方法 / 字段以代码实际路由为准**（或看 `/docs` OpenAPI）；与下方设计稿不一致处已在对应小节标注「实现现状」。未标 ✅ 的模块只有设计稿，尚无后端实现。实际成功响应为业务对象本身（设计稿中的 `{code, data}` 包裹未采用，登录等既有认证接口除外），错误响应走 `app/core/exception_handlers.py` 的统一格式。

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

> **实现现状（2026-12-30）**：`backend/app/api/conversations.py` + `app/services/agent_conversation.py`。以下设计稿中的 `POST /conversations` 返回实际是直接对象（HTTP 201），不是 `{code,data}`；**无重命名/更新接口**。实际响应字段见 `backend/app/schemas/agent.py`：会话为 `id/title/status/message_count/last_message_preview/created_at/updated_at`（详情多 `messages`），消息为 `id/conversation_id/role/content/token_count/metadata/created_at`。列表实际分页，返回 `{items,total,page,page_size}`；`DELETE` 实际返回 `{"deleted": true}`；`GET /{id}/messages` 实际返回消息数组。仅会话所属用户可访问，跨用户按不存在（404）处理；`POST /conversations` 的 `title` 可省略。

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

> **实现现状（2026-12-30）**：`backend/app/api/agent.py`，实际为 `POST /api/v1/agent/chat`（SSE `text/event-stream`，非 token 级模型流式）。请求 `conversation_id` 可省略（省略自动创建标题为「新会话」的会话），`message` 1–4000 字符；对话开始前校验归属。实际事件为 `thinking` / `tool_call` / `tool_result` / `message` / `approval_required` / `error` / `done`；`message` 一次返回完整回复 `chunk:false, final:true`；`approval_required` 在退款申请工具成功时发送；`done` 含 `agent_run_id/conversation_id/ticket_id/refund_id/status`。未发送 `knowledge_source`，也未启用逐 token 分片。路由调用 `app/agents/agent.py` 的工具循环 `run_agent()`，**不等于** LangGraph `run_workflow()` 的 HTTP 暴露；后者仍未挂路由（见 `PROJECT_STATUS.md §八`）。客户端断开会将运行记录标为 `interrupted`。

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

### 2.7 工单 / 退款 `/api/v1/tickets` ✅

> 实现现状：`backend/app/api/tickets.py` + `app/services/ticket.py`。与下方设计稿的差异：不存在 `PUT /tickets/{id}/status`、`POST /tickets/{id}/assign`、`GET /tickets/{id}/records` 路由；退款为 `POST /tickets/{id}/refund`。

| 方法 | 实际路径 | 说明 | 权限 |
|------|----------|------|------|
| GET | /tickets | 工单列表（分页 + status/type 筛选） | 已认证：customer 仅本人；agent/admin 全量 |
| GET | /tickets/{id} | 工单详情 | 有权限的用户（跨用户隔离） |
| POST | /tickets | 创建工单 | 已认证 |
| PATCH | /tickets/{id}/status | 工单状态流转 | agent / admin |
| POST | /tickets/{id}/refund | 发起退款申请（自动创建审批任务） | 工单所属客户 |

#### GET /tickets

```
查询参数：
  ?page=1&page_size=20     # 分页（page_size ≤ 100）
  ?status=refund           # 状态筛选
  ?type=refund             # 类型筛选（refund / complaint / ...）
```

响应（TicketListResponse）：`{ "items": [TicketResponse...], "total": n, "page": 1, "page_size": 20 }`

#### PATCH /tickets/{id}/status

```json
// Request
{
  "action": "complete",            // assign / process / reject / complete
  "assigned_to": "uuid（可选，assign 时必填）",
  "comment": "可选备注"
}
```

状态流转：assign / process → `agent_processing`；reject → `rejected`；complete → `completed`（写 `resolved_at`）。

#### POST /tickets/{id}/refund

```json
// Request
{
  "amount": 299.00,
  "reason": "商品质量问题",
  "idempotency_key": "可选，≤64 字符"
}
```

- 相同 `idempotency_key` 再次提交（即使换工单）直接返回已有退款申请，不重复创建。
- 不传 `idempotency_key` 时服务端自动生成（`IDMP-` 前缀）。
- 只有工单所属客户、且工单 `type=refund` 时可申请；同一工单已有 `pending` 退款时再申请 → 400。
- 响应：`RefundRequestResponse`（id / ticket_id / amount / reason / status / idempotency_key / reviewed_by / reviewer_name / reviewed_at / executed_at / created_at / updated_at）。其中 `executed_at` 当前恒为 null（见 `PROJECT_STATUS.md §八`）。

#### GET /tickets/{id}

```json
// Response（TicketResponse，直接返回对象，无 code/data 包裹）
{
  "id": "uuid",
  "ticket_no": "TK-20260001",
  "type": "refund",
  "status": "pending_approval",
  "priority": "normal",
  "reason": "商品质量问题，符合售后政策 7 天无理由退货",
  "description": "订单 20260001 中的耳机无法正常使用，申请退款",
  "order_id": "uuid",
  "assigned_to": null,
  "assignee_name": null,
  "username": "张三",
  "resolved_at": null,
  "records": [],
  "created_at": "2026-01-15T10:05:00Z",
  "updated_at": "2026-01-15T10:05:00Z"
}
```

---

### 2.8 人工审批 `/api/v1/approvals` ✅

> 实现现状：`backend/app/api/tickets.py` + `app/services/ticket.py`。与设计稿的差异：只有「列表」和 `PATCH /{id}/review` 两个端点，不存在 `GET /approvals/{id}`、`POST /approvals/{id}/approve`、`POST /approvals/{id}/reject`。

| 方法 | 实际路径 | 说明 | 权限 |
|------|----------|------|------|
| GET | /approvals | 审批任务列表（分页 + 状态筛选；查询时惰性过期） | 已认证：approver/admin 全量；customer 仅本人工单相关审批 |
| PATCH | /approvals/{id}/review | 审批（批准 / 驳回，含审批意见） | approver / admin |

#### GET /approvals

```
查询参数：
  ?page=1&page_size=20
  ?status=pending          # pending / approved / rejected / expired
```

响应（ApprovalTaskListResponse）：

```json
{
  "items": [
    {
      "id": "uuid",
      "refund_request_id": "uuid",
      "approver_id": null,
      "approver_name": null,
      "status": "pending",
      "comment": null,
      "decided_at": null,
      "expires_at": "2027-01-02T12:00:00Z",
      "created_at": "2026-12-30T12:00:00Z",
      "updated_at": "2026-12-30T12:00:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

- `expires_at` 默认 = 创建时间 + 72h；`approver_id` 在待指派时为 null。
- 查询列表时，把 `status=pending` 且 `expires_at` 已过期的任务自动置为 `expired`（惰性过期，无后台定时任务）。

#### PATCH /approvals/{id}/review

```json
// Request
{
  "action": "approved",           // approved / rejected（其他值 → 422）
  "comment": "核实无误，同意退款"   // 可选，≤500 字符
}
```

响应：`ApprovalTaskResponse`（字段同列表 item；审批后 `status` 为 approved/rejected、`approver_id`/`approver_name`/`decided_at` 已填）。

副作用：

- `approved`：`refund_requests.status=approved`，`tickets.status=completed`（写 `resolved_at`）。
- `rejected`：`refund_requests.status=rejected`，`tickets.status=rejected`（写 `resolved_at`）。
- 任务状态不是 `pending`（已审批或已过期）→ 400。过期任务需先经一次列表查询被标记为 `expired`。
- ⚠️ 审批通过后**不会**自动调用 LangGraph `resume_workflow()`，见 `PROJECT_STATUS.md §八`。

---

### 2.9 知识库管理 `/api/v1/knowledge-bases` ✅

> 实现现状：`backend/app/api/rag.py`。与设计稿的差异：实际前缀为 `/api/v1/knowledge-bases`（不是 `/api/v1/knowledge`）；检索是 `GET /{kb_id}/search?q=...&top_k=5`。⚠️ 当前这些端点**没有挂登录/角色依赖**（仅注入 db），见 `PROJECT_STATUS.md §八`。

| 方法 | 实际路径 | 说明 |
|------|----------|------|
| GET | /knowledge-bases | 知识库列表 |
| POST | /knowledge-bases | 创建知识库 |
| GET | /knowledge-bases/{kb_id} | 知识库详情 |
| DELETE | /knowledge-bases/{kb_id} | 删除知识库 |
| POST | /knowledge-bases/{kb_id}/documents | 上传文档（multipart，字段 `file`；异步解析→分块→向量化） |
| GET | /knowledge-bases/{kb_id}/documents | 文档列表 |
| GET | /knowledge-bases/{kb_id}/documents/{doc_id} | 文档详情 |
| DELETE | /knowledge-bases/{kb_id}/documents/{doc_id} | 删除文档（连同分块） |
| GET | /knowledge-bases/{kb_id}/search | 检索测试（查询参数 `q`、`top_k`） |

#### POST /knowledge-bases

```json
// Request（KnowledgeBaseCreate）
{
  "name": "售后政策库",
  "description": "退货、退款、保修政策文档",
  "type": "policy"                    // product_manual / faq / policy / general，可选
}
```

响应（KnowledgeBaseResponse）：`id / name / description / type / document_count / created_at / updated_at`；
列表 `GET /knowledge-bases` 返回 `{ "items": [...], "total": n }`。

#### POST /knowledge-bases/{kb_id}/documents

```
Content-Type: multipart/form-data

字段：
  file: 二进制文件（.pdf / .docx / .txt / .md）
```

响应（DocumentResponse）：`id / knowledge_base_id / title / file_type / status / chunk_count / created_at / updated_at`。
文档在后台任务中异步完成 解析 → 分块 → 向量化 → 入库，`status` 由 pending 变为 completed/failed；`GET /{kb_id}/documents/{doc_id}` 可轮询查看。

#### GET /knowledge-bases/{kb_id}/search

```
查询参数：
  q      必填，查询文本
  top_k  可选，默认 5，范围 1–50
```

```json
// Response（SearchResponse）
{
  "query": "电子产品拆封后还能退款吗？",
  "results": [
    {
      "chunk_id": "uuid",
      "content": "电子产品自签收之日起 7 天内，如包装完好、配件齐全，可申请无理由退货...",
      "score": 0.92,
      "chunk_index": 5,
      "document_id": "uuid",
      "document_title": "电子产品售后政策.md",
      "knowledge_base_id": "uuid",
      "knowledge_base_name": "售后政策库"
    }
  ],
  "total": 1
}
```

> 说明：该端点直接调用 `search_chunks()`，只返回**向量相似度检索**结果（不带 rerank 开关）；混合检索 / BM25 / Rerank 在 Agent 工具层使用，不是本接口参数。

---

### 2.10 Agent 执行监控 `GET /api/v1/monitoring`

> **实现现状（2026-12-30）**：`backend/app/api/monitoring.py` + `app/services/monitoring.py`，所有接口直接返回业务对象，无 `{code,data}` 包裹。`GET /monitoring/runs` 支持 `page/page_size(≤100)/status/date_from/date_to`，返回 `{items,total,page,page_size}`；`runs/{id}` 返回运行与 `tool_calls`。`stats` 返回 `today`（含 `running_runs` 和 `avg_duration_ms`）、`token_usage`（含 `total_tokens`）、`tool_calls`（`total/top_tools`）；`trajectory` 返回 `{agent_run_id,status,steps}`，步骤字段 `index/type/title/detail/status/timestamp/duration_ms`。运行记录与轨迹仅 admin/agent 可读；`costs` 仅 admin 且返回 `pricing_configured` 与说明，未配置单价时 `total_cost_usd=0` **不代表免费**。当前无评估接口。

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
