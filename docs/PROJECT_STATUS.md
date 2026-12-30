# 项目开发进度

> Enterprise Service Agent — 企业智能售后运营 Agent 平台
>
> 最后更新：2026-12-30

---

## 一、当前阶段

**第八阶段：前端管理系统 ✅ 核心管理后台已交付（2026-12-30，8/11）→ 下一阶段：第九阶段「Agent 监控与评估」**

- 后端第一～七阶段的功能代码、迁移、测试已落地（第七阶段基线提交 `4042884`）；第八阶段新增 `frontend/`，并补齐联调时发现的后端知识库解析/检索问题（见 §三 3.8）。
- 第八阶段已完成 8.1～8.4、8.6～8.9：初始化、登录与路由守卫、管理后台布局、真实数据总览与 ECharts、订单、工单、退款审批、知识库管理与检索。
- **8.5 智能客服、8.10 Agent 执行记录**目前是明确标注「待接入」的能力说明页，不伪造对话或运行记录；**8.11 评估中心**无后端接口，未创建假页面。这三项待第九阶段/后续补齐后端路由后接入，约束见 §八。

---

## 二、整体进度概览

| 阶段 | 名称 | 状态 | 完成度 |
|------|------|------|--------|
| 一 | 需求分析与架构设计 | ✅ 已完成 | 100% |
| 二 | 后端基础工程 | ✅ 已完成 | 100% |
| 三 | 电商业务系统 | ✅ 已完成 | 100%（8/8） |
| 四 | Agent 基础开发 | ✅ 已完成 | 100%（8/8） |
| 五 | RAG 知识库 | ✅ 已完成 | 100%（11/11；5.11 前端并入 8.8 交付） |
| 六 | LangGraph 工作流 | ✅ 已完成 | 100%（12/12） |
| 七 | 人工审批与业务闭环 | ✅ 已完成（后端，遗留 3 项见 §八） | 10/10 |
| 八 | 前端管理系统 | ✅ 核心管理后台可交付（3 项待后端接入） | 8/11 |
| 九 | Agent 监控与评估 | ⏳ 未开始 ← 下一阶段 | 0% |
| 十 | 项目部署与简历包装 | ⏳ 未开始 | 0% |

---

## 三、各阶段详细进度

### 3.1 第一阶段：需求分析与架构设计 ✅

交付物：`PROJECT_MASTER.md`、`ARCHITECTURE.md`、`DATABASE.md`、`API_SPEC.md`、`DEVELOPMENT_PLAN.md`、`PROJECT_STATUS.md`。
2026-12-24 用户确认设计方案后进入第二阶段。

### 3.2 第二阶段：后端基础工程 ✅（8/8）

| 序号 | 任务 | 产物 |
|------|------|------|
| 2.1~2.3 | venv / FastAPI 骨架 / 配置管理（pydantic-settings） | `app/main.py`、`app/core/config.py`、`requirements.txt`、`.env.example` |
| 2.4 | 数据库连接（SQLAlchemy async） | `app/core/database.py`、`docker-compose.yml` |
| 2.5 | ORM 模型（19 张表） | `app/models/*.py` |
| 2.6 | Alembic 迁移 | `alembic/`，初始迁移 `3407685d1ea9` |
| 2.7~2.8 | 结构化日志（structlog）+ 统一异常处理 | `app/core/logging.py`、`exceptions.py`、`exception_handlers.py` |
| 2.9 | JWT 认证（注册/登录/刷新/个人信息） | `app/core/security.py`、`app/api/auth.py`、`app/api/deps.py` |
| 2.10 | Pytest 基础测试 | `tests/test_main.py`(8)、`test_database.py`(4)、`test_models.py`(49)、`test_migrations.py`(4)、`test_exceptions.py`(8)、`test_auth.py`(14)、`test_e2e_smoke.py`(4) |

### 3.3 第三阶段：电商业务系统 ✅（8/8）

| 序号 | 任务 | 产物 |
|------|------|------|
| 3.1 | 商品管理 CRUD（含售后政策） | `app/api/products.py`、`app/services/product.py`、`app/schemas/product.py` |
| 3.2 | 订单管理 CRUD | `app/api/orders.py`、`app/services/order.py`、`app/schemas/order.py` |
| 3.3 | 工单管理 CRUD | `app/api/tickets.py`、`app/services/ticket.py`、`app/schemas/ticket.py` |
| 3.4 | 退款申请 | `POST /api/v1/tickets/{ticket_id}/refund` |
| 3.5 | 审批流程 | 初版 `PATCH /api/v1/approvals/{id}/review`（Phase 7 扩展，见 3.7） |
| 3.6 | 权限验证 | `app/api/deps.py` — `get_current_user` 等 |
| 3.7 | 业务逻辑测试 | `tests/test_products.py`(6)、`test_orders.py`(12)、`test_tickets.py`(15) |
| 3.8 | 阶段文档与验收 | 学习文档 docs/learning/03~05、本文件更新 |

**已实现端点（main.py 实际挂载）**

| 模块 | 前缀 | 端点 | 权限 |
|------|------|------|------|
| 认证 | `/api/v1/auth` | `POST /register`、`POST /login`、`POST /refresh`、`GET /me` | 注册/登录开放，其余已认证 |
| 商品 | `/api/v1/products` | `GET ""`（分页+筛选+搜索）、`GET /{id}`、`POST ""`、`PUT /{id}`、`DELETE /{id}`（软删除） | 读：已认证；写：admin |
| 售后政策 | `/api/v1/return-policies` | `GET ""`、`GET /{id}`、`POST ""`、`PUT /{id}`、`DELETE /{id}` | 读：已认证；写：admin |
| 订单 | `/api/v1/orders` | `POST ""`、`GET ""`（customer 自见 / admin 全量）、`GET /{id}`、`PATCH /{id}/cancel`、`PATCH /{id}/status` | 已认证；状态更新仅 admin |
| 工单 | `/api/v1/tickets` | `POST ""`、`GET ""`、`GET /{id}`、`PATCH /{id}/status`、`POST /{id}/refund` | 已认证；状态流转 agent/admin |
| 健康检查 | `/api/v1/health`、`/api/v1/health/db` | `GET` | 开放 |

**数据模型（Phase 3 相关）**

| 表 | 关键字段 | 关联 |
|----|----------|------|
| `products` | sku, name, category, price, stock | `return_policies.category` |
| `return_policies` | name, category, return_window_days, refund_type, priority | — |
| `orders` | order_no, user_id, status, total_amount | → users, → order_items |
| `order_items` | order_id, product_id, quantity, unit_price, subtotal | → orders, → products |
| `tickets` | ticket_no, user_id, order_id, type, status, assigned_to | → users |
| `ticket_records` | ticket_id, operator_id, action, content | → tickets |
| `refund_requests` | ticket_id, amount, reason, status, idempotency_key(UNIQUE) | → tickets |
| `approval_tasks` | refund_request_id, approver_id(可空), status, comment, expires_at | → refund_requests, → users |

### 3.4 第四阶段：Agent 基础开发 ✅（8/8）

| 序号 | 任务 | 实现 | 状态 |
|------|------|------|------|
| 4.1 | LLM 接入 | `app/agents/llm.py`：AsyncOpenAI，OpenAI 兼容协议；.env 的 `DEEPSEEK_BASE_URL` 指向 DashScope 兼容模式、`DEEPSEEK_MODEL=qwen-plus`；含重试与可重试异常判断 | ✅ |
| 4.2 | Function Calling | `app/agents/tools.py`：`ToolRegistry`、`ToolResult`、`@registry.tool` 装饰器、`get_openai_schemas()`、`execute()` | ✅ |
| 4.3 | 10 个业务工具 | `app/agents/tool_funcs.py`：get_order_info / get_order_list / get_product_info / get_logistics_info / search_after_sales_policy / check_refund_eligibility / create_after_sales_ticket / submit_refund_request / get_ticket_status / get_refund_status | ✅ |
| 4.4~4.5 | 意图识别 / 参数提取 | `app/agents/nodes.py`（intent_recognition / param_extraction 节点） | ✅ |
| 4.6 | 多轮对话 | `app/agents/conversation.py`（会话历史） | ✅ |
| 4.7 | 工具调用循环 | `app/agents/agent.py` `run_agent()`（最多 5 轮） | ✅ |
| 4.8 | Agent 基础测试 | `tests/test_agents_llm.py`(6)、`test_agents_tools.py`(19)、`test_agents_tool_funcs.py`(15) | ✅ |

### 3.5 第五阶段：RAG 知识库 ✅（后端 10/11）

| 序号 | 任务 | 状态 | 说明 |
|------|------|------|------|
| 5.1 | 文档上传接口 | ✅ | PDF / DOCX / TXT / MD |
| 5.2 | 文档解析 | ✅ | PyMuPDF、python-docx（`app/rag/parser.py`） |
| 5.3 | 文本清洗 | ✅ | `app/rag/parser.py` / `splitter.py` |
| 5.4 | 文档分块 | ✅ | 滑动窗口 chunk_size / overlap（`app/rag/splitter.py`） |
| 5.5 | Embedding | ✅ | `app/rag/embedding.py`，BAAI/bge-small-zh-v1.5，512 维 |
| 5.6 | pgvector 向量存储 | ✅ | 迁移 `5a1b2c3d4e5f_enable_pgvector.py` |
| 5.7 | 向量检索 | ✅ | `app/rag/retrieval.py` `search_chunks()` |
| 5.8 | 混合检索 | ✅ | `app/rag/hybrid.py`：jieba+BM25 关键词检索 + 向量检索；`refresh_bm25_index()` 自动刷新 |
| 5.9 | Rerank | ✅ | `app/rag/hybrid.py` `_rerank()`，BAAI/bge-reranker-base |
| 5.10 | 来源引用 | ✅ | `format_citation()`；工作流 `knowledge_sources` 接入 Agent |
| 5.11 | 知识库管理前端雏形 | ✅ | 已并入第八阶段 8.8 交付：`frontend/src/views/KnowledgeView.vue` |

**已实现端点：`/api/v1/knowledge-bases`**（`app/api/rag.py`）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `""` | 创建知识库 |
| GET | `""` | 知识库列表 |
| GET | `/{kb_id}` | 知识库详情 |
| DELETE | `/{kb_id}` | 删除知识库 |
| POST | `/{kb_id}/documents` | 上传文档 |
| GET | `/{kb_id}/documents` | 文档列表 |
| GET | `/{kb_id}/documents/{doc_id}` | 文档详情 |
| DELETE | `/{kb_id}/documents/{doc_id}` | 删除文档 |
| GET | `/{kb_id}/search` | 检索测试 |

模块：`app/api/rag.py`、`app/rag/{parser,splitter,embedding,retrieval,hybrid,doc_service,kb_service}.py`、`app/models/knowledge.py`、`app/schemas/rag.py`；测试 `tests/test_rag.py`(13)。

### 3.6 第六阶段：LangGraph 工作流 ✅（12/12）

| 序号 | 任务 | 实现 |
|------|------|------|
| 6.1 | State 定义 | `app/agents/state.py` `AgentState` |
| 6.2 | 14 个节点 | `app/agents/nodes.py`：user_input / intent_recognition / param_extraction / param_check / tool_selection / tool_execution / knowledge_retrieval / biz_rule_check / solution_gen / approval_check / human_approval / biz_exec / result_feedback / error_handler |
| 6.3 | 条件边 & 路由 | `app/agents/routing.py`：`route_after_param_check`、`route_after_tool_execution`、`route_after_approval_check` |
| 6.4 | 工具调用循环 | tool_execution → tool_selection 条件回边 |
| 6.5 | Checkpoint 持久化 | `AsyncPostgresSaver`（workflow 内懒加载） |
| 6.6 | Thread ID 管理 | `thread_id = conversation_id`，`config={"configurable": {"thread_id": ...}}` |
| 6.7 | Interrupt | `human_approval_node` 调 `interrupt(approval_payload)` |
| 6.8 | Resume | `workflow.resume_workflow(thread_id, approval_decision, approval_reason)`，`Command(resume={...})` |
| 6.9~6.11 | 次数限制 / 超时 / 重试 | `max_turns`、节点异常处理、LLM `_call_with_retry` |
| 6.12 | 工作流测试 | `tests/test_workflow.py`（状态/路由/节点单测） |

入口：`app/agents/workflow.py` `run_workflow()` / `resume_workflow()` / `get_workflow_state()`；目前**没有 HTTP 路由暴露**（见 §八 阶段八前置缺口）。

### 3.7 第七阶段：人工审批与业务闭环 ✅（后端）

| 序号 | 任务 | 状态 | 实现说明 |
|------|------|------|----------|
| 7.1 | 审批任务创建 | ✅ | `services/ticket.py create_refund_request()` 创建 `RefundRequest` + `ApprovalTask`，`expires_at = now(UTC) + 72h`，`approver_id` 可空（待指派） |
| 7.2 | 审批接口 | ✅ | `GET /api/v1/approvals`（分页 page/page_size、状态筛选 status）；`PATCH /api/v1/approvals/{approval_id}/review`（body: action=approved/rejected + comment） |
| 7.3 | 审批权限 | ✅ | 列表：admin/approver 看全量；customer 只能看到本人工单相关的审批。审批操作仅 admin/approver；非 pending 再审 → 400 |
| 7.4 | 审批结果处理 | ✅（部分） | 批准 → RefundRequest.status=approved、reviewed_by/reviewed_at；拒绝 → rejected；工单 → completed / rejected 并写 resolved_at。⚠ 不自动调用 Agent Resume |
| 7.5 | Agent Resume | ⚠️ | `resume_workflow()` + `human_approval_node`（interrupt）已实现可用；但 `review_approval()` 未读取审批记录去自动 resume（需调用方用 thread_id 手动触发） |
| 7.6 | 模拟退款执行 | ✅（模拟） | 审批通过即视为退款执行：退款申请置 approved、工单置 completed。⚠ 不修改 `orders.status`、无独立退款流水；`executed_at` 未持久化（见 §八） |
| 7.7 | 幂等控制 | ✅ | `refund_requests.idempotency_key` UNIQUE；请求体可选 `idempotency_key`（不传自动生成 `IDMP-` 前缀）；同 key 命中直接返回已有记录（全局唯一，跨工单同 key 也命中） |
| 7.8 | 审批超时处理 | ✅ | 默认 72h；`list_approvals()` 查询时把 pending 且已过期的任务自动标记 expired（惰性过期，无后台定时任务）；过期任务再审 → 400 |
| 7.9 | 工单状态流转 | ✅ | `PATCH /tickets/{id}/status`（agent/admin）+ 审批联动 completed/rejected |
| 7.10 | 业务闭环测试 | ✅（自动化口径见下） | `tests/test_phase7_approval.py` 10 例：审批列表/分页/筛选/RBAC/幂等去重/自动生成 key/72h 过期/惰性过期。10 个真实业务场景的端到端脚本（需真实 LLM）未纳入自动化 |

**本轮新增/修改文件**

| 文件 | 变更 |
|------|------|
| `app/services/ticket.py` | 新增 `list_approvals()`；`create_refund_request()` 增幂等去重与 expires_at；`review_approval()` 兼容过期与可空 approver |
| `app/schemas/ticket.py` | `RefundRequestCreate.idempotency_key`；`ApprovalTaskListResponse`；`ApprovalTaskResponse.approver_id` 改可空、增 `expires_at` |
| `app/api/tickets.py` | 新增 `GET /api/v1/approvals` |
| `alembic/versions/20251229_add_idempotency_key.py` | `refund_requests.idempotency_key` 列 + 唯一约束（存量回填） |
| `alembic/versions/20251229b_nullable_approver_id.py` | `approval_tasks.approver_id` 改可空 |
| `alembic/versions/20251230_add_expires_at_to_approval_tasks.py` | `approval_tasks.expires_at` 列（rev `20251230a`） |
| `alembic/versions/6ed8d6b720a4_merge_20251230a_and_5a1b2c3d4e5f.py` | 合并 `20251230a` 与 `5a1b2c3d4e5f` 两条 head |
| `tests/test_phase7_approval.py` | 新增 10 个自动化测试 |

### 3.8 第八阶段：前端管理系统 ✅（核心管理后台可交付，8/11）

**代码位置**：`frontend/`。保持既定技术栈：Vue 3 + Vite + Element Plus + Pinia + Vue Router + ECharts + Axios。开发/预览由 Vite 将 `/api` 代理到 `http://127.0.0.1:8000`；运行说明见 `frontend/README.md`。

| 序号 | 任务 | 状态 | 交付内容 |
|------|------|------|----------|
| 8.1 | 项目初始化 | ✅ | 独立前端工程、依赖与锁文件、Vite 配置、统一样式与公共组件 |
| 8.2 | 登录页 | ✅ | 登录表单、错误反馈、会话恢复、401 单次静默刷新、登出；Token 与用户存浏览器 `localStorage`（后端无 `/auth/logout`，本地登出不能撤销已签发 JWT） |
| 8.3 | 布局框架 | ✅ | 深色侧栏、顶栏、面包屑、用户菜单、响应式布局；仅已登录的 admin/agent/approver 可进后台，越权访问显示 403 |
| 8.4 | 运营总览 | ✅ | 由订单、工单、退款审批/知识库真实列表数据聚合；订单状态环形图、工单状态柱状图、最近工单 |
| 8.5 | 智能客服 | ⏳ | `AssistantView.vue` 仅作待接入说明；无 Agent 对话 SSE 和会话接口 |
| 8.6 | 工单管理 | ✅ | 真实分页/状态与类型筛选、详情时间线、状态流转；按角色隐藏无权操作 |
| 8.7 | 人工审批 | ✅ | 审批任务真实分页/状态筛选、审批意见提交、批准/驳回、状态联动；仅 admin/approver 可访问。列表接口不返回金额/原因，页面明确提示先核对关联退款申请 ID |
| 8.8 | 知识库管理 | ✅ | 新建/删除知识库、文档上传/列表/删除、解析状态轮询、语义检索测试与来源展示 |
| 8.9 | 订单管理 | ✅ | 真实订单分页、状态筛选、详情抽屉、支付与管理员发货；物流接口不存在，页面未虚构物流轨迹 |
| 8.10 | Agent 监控 | ⏳ | `AgentRunsView.vue` 为待接入说明；监控接口未实现 |
| 8.11 | 评估中心 | ⏳ | 评估接口未实现，本阶段不提供假数据页面 |

**联调中补齐的后端问题（不改变接口契约）**

- `backend/app/rag/hybrid.py`：日志改为 `%d` 占位格式化，避免标准 logger 收到意外的 `total_chunks` 关键字参数。
- `backend/app/rag/retrieval.py`：对 pgvector `<=>` 距离表达式做 `cast(..., Float)`，只取检索所需标量列再组装 `RetrievalResult`；修复知识库搜索的 500/向量类型反序列化问题。
- `backend/requirements.txt`：补齐混合检索实际已依赖但漏声明的 `jieba`、`rank-bm25`。
- 已实现接口仍按 `API_SPEC.md` 实际路由适配：登录成功包裹 `{code:20000,data}`、无 `expires_in`，刷新只返回新 access token；订单发货由管理员执行，知识库后端仍缺登录校验（本阶段未改其权限语义，前端路由已守卫）。上述差异继续作为已知边界保留。

**本轮验证（2026-12-30）**

- 前端：`npm.cmd run build` 成功（Vite 8.4.6，2289 modules；仅有部分 chunk 超过 900 kB 的构建提示）。
- 真实浏览器端到端：Microsoft Edge 无头模式 35 项检查通过，覆盖四角色登录、路由守卫/403、真实列表与筛选、订单支付、工单处理/驳回与时间线、审批通过/驳回与联动、知识库创建→上传→解析→检索→删除；测试创建的数据及上传文件已清理。临时脚本不入库。
- 后端主回归：159 passed, 12 deselected；其中 `tests/test_rag.py` 13 passed。

---

## 四、已产出文档清单

| 文件 | 路径 | 说明 |
|------|------|------|
| 项目总提示词 | `docs/PROJECT_MASTER.md` | 需求、技术栈、模块、阶段、验收标准 |
| 系统架构设计 | `docs/ARCHITECTURE.md` | 五层架构、技术选型、部署与安全设计 |
| 数据库设计 | `docs/DATABASE.md` | 20 张表定义、索引、ER 关系、迁移策略 |
| API 接口规范 | `docs/API_SPEC.md` | RESTful + SSE 设计、统一响应、11 模块接口（设计基线；已实现部分以本文件 §3 为准） |
| 项目开发进度 | `docs/PROJECT_STATUS.md` | 本文档 |
| 开发计划 | `docs/DEVELOPMENT_PLAN.md` | 十阶段计划、时间预估、里程碑、风险 |
| 学习文档 | `docs/learning/*.md` | 02-01～02-07、03～05（FastAPI/数据库/ORM/迁移/异常/JWT/商品/订单/工单） |

---

## 五、技术栈与版本

| 依赖 | 当前使用 |
|------|---------|
| Python | 3.11+（backend/.venv） |
| FastAPI | 最新稳定版，`/docs` Swagger |
| SQLAlchemy | 2.0 async + asyncpg |
| Alembic | 多分支迁移（已合并为单 head） |
| PostgreSQL | 16 + pgvector |
| Redis | 7+（docker-compose 中，当前代码未使用） |
| LangChain / LangGraph | LangGraph 1.x（`StateGraph`、`interrupt`、`Command`、`AsyncPostgresSaver`） |
| LLM | OpenAI 兼容 SDK → DashScope（qwen-plus） |
| Embedding / Rerank | BAAI/bge-small-zh-v1.5（512 维）/ BAAI/bge-reranker-base（本地 CPU） |
| 中文关键词检索 | jieba + BM25 |
| 前端（第八阶段） | Vue 3.5 + Vite 8 + Element Plus 2 + Pinia 4 + Vue Router 5 + ECharts 6 + Axios；代码位于 `frontend/` |

---

## 六、里程碑

| 里程碑 | 关联阶段 | 核心产出 | 目标日期 |
|--------|----------|----------|----------|
| M1 | 一 | 设计方案完成并确认 | ✅ 2026-12-24 |
| M2 | 二 + 三 | 后端基础 + 电商业务可运行 | ✅ 2026-12-29 |
| M3 | 四 | Agent 可完成基本工具调用 | ✅ 2026-12-30 |
| M4 | 五 + 六 | RAG + LangGraph 工作流完整 | ✅ 2026-12-30 |
| M5 | 七 | 人工审批闭环验证通过 | ✅ 2026-12-30（后端，3 项遗留待收口） |
| M6 | 八 | 核心管理后台可演示 | ✅ 2026-12-30（智能客服、Agent 记录、评估中心待后端） |
| M7 | 九 | 评估报告产出 | 待定 |
| M8 | 十 | Docker Compose 一键部署 + 简历材料 | 待定 |

---

## 七、测试现状（2026-12-30 实测）

| 范围 | 结果 |
|------|------|
| 主回归：`pytest tests/ -q -W ignore --ignore=tests/test_e2e_smoke.py --ignore=tests/test_agents_llm.py --ignore=tests/test_agents_tools.py --ignore=tests/test_agents_tool_funcs.py -k "not test_database and not test_main"` | 159 passed, 12 deselected |
| `tests/test_e2e_smoke.py tests/test_agents_tools.py tests/test_agents_tool_funcs.py` | 38 passed |
| `tests/test_agents_llm.py` | 6 passed |
| `tests/test_main.py tests/test_database.py` | 12 passed |
| **合计** | **215 passed** |

- 需真实 LLM / 网络的脚本（`tests/manual_test_llm.py`、`tests/manual_test_agent.py`）不在 pytest 自动化内，需手工执行。
- 测试依赖本地 PostgreSQL（含 pgvector）；数据库不可达相关用例会失败或跳过。
- 运行前先 `cd backend` 并用 `.venv\Scripts\pytest.exe`。
- 第八阶段收尾复跑：后端主回归 `159 passed, 12 deselected`（含 `tests/test_rag.py` 13 passed）；前端 `npm.cmd run build` 成功；真实 Edge 浏览器 35 项业务/权限/知识库流程检查通过（临时测试，不纳入 pytest 数量）。

---

## 八、已知问题与风险

| 编号 | 描述 | 影响 | 状态 |
|------|------|------|------|
| 1 | RAG `<=>` 参数绑定/结果反序列化异常 | 向量检索返回空或 500 | ✅ 已修复（2026-12-30：查询只取标量列，并将 `<=>` 距离 cast 为 Float） |
| 2 | LangGraph 6.4 工具调用循环未集成 | agent.py 有独立实现，LangGraph 路由未联调 | ✅ 已修复（Phase 6 完成） |
| 3 | LangGraph 6.7/6.8 Interrupt/Resume | 审批流程无法暂停恢复 | ✅ 已修复（Phase 6 能力已实现；与审批接口的自动串联见编号 5） |
| 4 | Phase 5.8~5.11 混合检索/Rerank/引用 | 检索效果待提升 | ✅ 已完成（jieba+BM25+Rerank+引用集成；5.11 前端已随 8.8 交付） |
| 5 | 审批接口未自动触发 Agent Resume | `review_approval()` 只更新审批/退款/工单状态；`resume_workflow()` 需调用方用 thread_id 手动触发 | ⚠️ 仍待收口（当前审批不会自动恢复 Agent 工作流） |
| 6 | `RefundRequest` 模型未映射 `executed_at` | 审批通过时 `refund.executed_at = ...` 不会落库；接口响应 `executed_at` 恒为 None | ⚠️ 待收口 |
| 7 | 模拟退款未更新订单状态 | 审批通过仅置 `refund_requests.status=approved`、`tickets.status=completed`；`orders.status` 未置 `refunded`，无独立退款流水 | ⚠️ 待收口（按“模拟退款”设计，视需要补） |
| 8 | 知识库接口未挂登录/角色校验 | `app/api/rag.py` 的 `router` 只注入 `db`，未依赖 `get_current_user`；未登录即可增删知识库与文档 | ⚠️ 待收口（第八阶段未改其后端权限语义；前端路由守卫不能替代后端鉴权） |
| 9 | 智能客服、Agent 监控、评估中心缺后端接口 | 8.5、8.10 为明确待接入说明页，8.11 未实现；页面不展示模拟数据 | ⏳ 待后端能力就绪后接入 |
| 10 | 审批列表缺退款金额、原因和关联订单信息 | 审批人只能按任务字段查看并依据退款申请 ID 另行核对；不能在同一页面完成信息核对 | ⚠️ 当前后端契约限制，前端已明确提示 |
| 11 | 前端生产包部分 chunk > 900 kB | ECharts/Element Plus 等首屏与图表依赖未做细粒度拆包，构建有体积提示，不影响功能 | 🟡 后续优化 |

### 阶段八前置缺口（后端接口尚未实现）

- `POST /api/v1/agent/chat`（SSE 流式）与 `/api/v1/conversations`：仅在 `API_SPEC.md §2.6` 中设计，`app/api/` 下无对应路由（`main.py` 当前只挂载 auth / products / orders / tickets / rag）。LangGraph 工作流目前只有 Python 入口 → **8.5 智能客服仅能保留待接入说明页**。
- `/api/v1/monitoring`、`/api/v1/evaluation`：属第九阶段，尚未实现 → **8.10 Agent 执行记录仅能保留待接入说明页，8.11 评估中心未建页面**。
- 5.11 知识库管理前端雏形已并入 **8.8** 交付；知识库后端接口已就绪且检索已联调通过（见 3.5、3.8）；接口未鉴权风险仍在 §八 编号 8。

---

## 九、下一步行动

1. ✅ 第一阶段：需求分析与架构设计
2. ✅ 第二阶段：后端基础工程（8/8，92 测试）
3. ✅ 第三阶段：电商业务系统（8/8，124 测试）
4. ✅ 第四阶段：Agent 基础开发（8/8）
5. ✅ 第五阶段：RAG 知识库（11/11，5.11 归入 8.8 交付）
6. ✅ 第六阶段：LangGraph 工作流（12/12）
7. ✅ 第七阶段：人工审批与业务闭环（后端完成；遗留 3 项见 §八）
8. ✅ 第八阶段：前端管理系统（核心管理后台 8/11 可交付；智能客服、Agent 执行记录、评估中心待后端）
9. ⏳ 第九阶段：Agent 监控与评估（下一阶段）——补齐监控、评估和 Agent 对话/会话接口后，再替换 8.5、8.10 占位说明并接入 8.11
10. ⏳ 第十阶段：项目部署与简历包装
