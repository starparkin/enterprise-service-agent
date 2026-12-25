# 数据库设计

> Enterprise Service Agent — 企业智能售后运营 Agent 平台
>
> 版本：v1.0 | 数据库：PostgreSQL 16 + pgvector

---

## 一、设计原则

1. **一套数据库**：关系数据 + 向量数据统一使用 PostgreSQL + pgvector，降低运维复杂度
2. **命名规范**：表名小写下划线（`snake_case`），主键统一 `id`，外键 `{table}_id`
3. **时间戳**：每张表包含 `created_at`、`updated_at`
4. **软删除**：关键业务表使用 `is_deleted` 标记，避免数据丢失
5. **索引策略**：外键、高频查询字段、向量字段建索引
6. **迁移管理**：Alembic 管理所有表结构变更

---

## 二、实体关系图（文字描述）

```
users ──1:N── conversations ──1:N── messages
  │
  ├──1:N── orders ──1:N── order_items ──N:1── products
  │                    │
  │                    └──1:1── logistics
  │
  ├──1:N── tickets ──1:N── ticket_records
  │              │
  │              └──1:N── refund_requests
  │                          │
  │                          └──1:1── approval_tasks
  │
  └──1:N── agent_runs ──1:N── tool_calls

knowledge_bases ──1:N── documents ──1:N── document_chunks

evaluation_cases ──1:N── evaluation_results
```

---

## 三、表结构定义

### 3.1 用户与权限

#### users — 用户表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK, DEFAULT gen_random_uuid() | 用户唯一标识 |
| username | VARCHAR(64) | UNIQUE, NOT NULL | 用户名 |
| email | VARCHAR(128) | UNIQUE | 邮箱 |
| hashed_password | VARCHAR(256) | NOT NULL | 密码哈希 |
| role | VARCHAR(32) | NOT NULL, DEFAULT 'customer' | 角色：customer / agent / approver / admin |
| display_name | VARCHAR(64) | | 显示名称 |
| phone | VARCHAR(20) | | 手机号 |
| is_active | BOOLEAN | NOT NULL, DEFAULT true | 是否启用 |
| last_login_at | TIMESTAMPTZ | | 最后登录时间 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_users_username` ON (username), `idx_users_email` ON (email), `idx_users_role` ON (role)

---

### 3.2 商品与订单

#### products — 商品表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | 商品 ID |
| sku | VARCHAR(64) | UNIQUE, NOT NULL | SKU 编码 |
| name | VARCHAR(256) | NOT NULL | 商品名称 |
| category | VARCHAR(64) | NOT NULL | 商品分类 |
| description | TEXT | | 商品描述 |
| price | DECIMAL(10,2) | NOT NULL | 单价 |
| return_policy_id | UUID | FK → return_policies.id | 关联售后政策 |
| is_active | BOOLEAN | NOT NULL, DEFAULT true | |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_products_sku` ON (sku), `idx_products_category` ON (category)

#### return_policies — 售后政策表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| name | VARCHAR(128) | NOT NULL | 政策名称 |
| category | VARCHAR(64) | NOT NULL | 适用商品类别 |
| return_window_days | INTEGER | NOT NULL | 可退货天数 |
| requires_unopened | BOOLEAN | NOT NULL, DEFAULT false | 是否需未拆封 |
| refund_type | VARCHAR(32) | NOT NULL | full / partial / exchange_only |
| conditions | TEXT | | 详细条件描述（JSON） |
| priority | INTEGER | NOT NULL, DEFAULT 0 | 优先级 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_return_policies_category` ON (category)

#### orders — 订单表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | 订单 ID |
| order_no | VARCHAR(32) | UNIQUE, NOT NULL | 订单编号（业务可见） |
| user_id | UUID | FK → users.id, NOT NULL | 客户 |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'pending' | pending / paid / shipped / delivered / cancelled / refunded |
| total_amount | DECIMAL(12,2) | NOT NULL | 订单总金额 |
| shipping_address | JSONB | | 收货地址 |
| paid_at | TIMESTAMPTZ | | 付款时间 |
| shipped_at | TIMESTAMPTZ | | 发货时间 |
| delivered_at | TIMESTAMPTZ | | 签收时间 |
| cancelled_at | TIMESTAMPTZ | | 取消时间 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_orders_order_no` ON (order_no), `idx_orders_user_id` ON (user_id), `idx_orders_status` ON (status)

#### order_items — 订单明细表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| order_id | UUID | FK → orders.id, NOT NULL | 所属订单 |
| product_id | UUID | FK → products.id, NOT NULL | 商品 |
| quantity | INTEGER | NOT NULL, DEFAULT 1 | 数量 |
| unit_price | DECIMAL(10,2) | NOT NULL | 下单时单价 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_order_items_order_id` ON (order_id), `idx_order_items_product_id` ON (product_id)

#### logistics — 物流表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| order_id | UUID | FK → orders.id, UNIQUE, NOT NULL | 关联订单（一对一） |
| tracking_no | VARCHAR(64) | | 物流单号 |
| carrier | VARCHAR(64) | | 承运商 |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'pending' | pending / picked_up / in_transit / out_for_delivery / delivered / failed |
| shipped_at | TIMESTAMPTZ | | 发货时间 |
| delivered_at | TIMESTAMPTZ | | 签收时间 |
| tracking_history | JSONB | | 物流轨迹 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_logistics_order_id` ON (order_id), `idx_logistics_tracking_no` ON (tracking_no)

---

### 3.3 会话与对话

#### conversations — 会话表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | 会话 ID |
| user_id | UUID | FK → users.id, NOT NULL | 所属用户 |
| title | VARCHAR(256) | | 会话标题（自动生成或用户编辑） |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'active' | active / closed |
| message_count | INTEGER | NOT NULL, DEFAULT 0 | 消息数量 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_conversations_user_id` ON (user_id), `idx_conversations_status` ON (status)

#### messages — 消息表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| conversation_id | UUID | FK → conversations.id, NOT NULL | 所属会话 |
| role | VARCHAR(16) | NOT NULL | user / assistant / system |
| content | TEXT | NOT NULL | 消息内容 |
| metadata | JSONB | | 附加信息（工具调用、知识来源等） |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_messages_conversation_id` ON (conversation_id), `idx_messages_created_at` ON (created_at)

---

### 3.4 工单与售后

#### tickets — 工单表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| ticket_no | VARCHAR(32) | UNIQUE, NOT NULL | 工单编号 |
| user_id | UUID | FK → users.id, NOT NULL | 客户 |
| conversation_id | UUID | FK → conversations.id | 关联会话 |
| order_id | UUID | FK → orders.id | 关联订单 |
| type | VARCHAR(32) | NOT NULL | refund / return / exchange / complaint / inquiry |
| priority | VARCHAR(16) | NOT NULL, DEFAULT 'normal' | low / normal / high / urgent |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'pending' | pending / agent_processing / awaiting_info / pending_approval / manual_processing / completed / rejected / failed |
| customer_issue | TEXT | NOT NULL | 客户问题描述 |
| agent_intent | VARCHAR(64) | | Agent 识别意图 |
| agent_solution | JSONB | | Agent 推荐方案 |
| resolution | TEXT | | 最终处理结果 |
| assigned_to | UUID | FK → users.id | 指派人 |
| completed_at | TIMESTAMPTZ | | 完成时间 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_tickets_ticket_no` ON (ticket_no), `idx_tickets_user_id` ON (user_id), `idx_tickets_status` ON (status), `idx_tickets_type` ON (type)

#### ticket_records — 工单处理记录表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| ticket_id | UUID | FK → tickets.id, NOT NULL | 关联工单 |
| action | VARCHAR(32) | NOT NULL | 操作类型 |
| from_status | VARCHAR(32) | | 原状态 |
| to_status | VARCHAR(32) | | 新状态 |
| operator_id | UUID | FK → users.id | 操作人 |
| comment | TEXT | | 备注 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_ticket_records_ticket_id` ON (ticket_id)

#### refund_requests — 退款申请表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| ticket_id | UUID | FK → tickets.id, NOT NULL | 关联工单 |
| order_id | UUID | FK → orders.id, NOT NULL | 关联订单 |
| amount | DECIMAL(12,2) | NOT NULL | 退款金额 |
| reason | TEXT | NOT NULL | 退款原因 |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'pending' | pending / approved / rejected / executed / failed |
| idempotency_key | VARCHAR(64) | UNIQUE, NOT NULL | 幂等键 |
| executed_at | TIMESTAMPTZ | | 执行时间 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_refund_requests_ticket_id` ON (ticket_id), `idx_refund_requests_order_id` ON (order_id), `idx_refund_requests_idempotency_key` ON (idempotency_key)

#### approval_tasks — 审批任务表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| ticket_id | UUID | FK → tickets.id, NOT NULL | 关联工单 |
| refund_request_id | UUID | FK → refund_requests.id | 关联退款申请 |
| type | VARCHAR(32) | NOT NULL | refund / order_modify / address_modify / special |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'pending' | pending / approved / rejected / expired |
| agent_recommendation | JSONB | | Agent 推荐方案 |
| approver_id | UUID | FK → users.id | 审批人 |
| comment | TEXT | | 审批意见 |
| approved_at | TIMESTAMPTZ | | 审批时间 |
| expires_at | TIMESTAMPTZ | | 过期时间 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_approval_tasks_ticket_id` ON (ticket_id), `idx_approval_tasks_status` ON (status), `idx_approval_tasks_approver_id` ON (approver_id)

---

### 3.5 知识库

#### knowledge_bases — 知识库表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| name | VARCHAR(128) | NOT NULL | 知识库名称 |
| description | TEXT | | 描述 |
| category | VARCHAR(64) | | 分类 |
| embedding_model | VARCHAR(64) | NOT NULL | Embedding 模型名称 |
| chunk_size | INTEGER | NOT NULL, DEFAULT 500 | 分块大小 |
| chunk_overlap | INTEGER | NOT NULL, DEFAULT 50 | 分块重叠 |
| document_count | INTEGER | NOT NULL, DEFAULT 0 | 文档数量 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

#### documents — 文档表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| knowledge_base_id | UUID | FK → knowledge_bases.id, NOT NULL | 所属知识库 |
| filename | VARCHAR(256) | NOT NULL | 原始文件名 |
| file_type | VARCHAR(16) | NOT NULL | pdf / docx / txt / md |
| file_size | INTEGER | | 文件大小（字节） |
| storage_path | VARCHAR(512) | NOT NULL | 存储路径 |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'uploaded' | uploaded / parsing / chunking / embedding / completed / failed |
| chunk_count | INTEGER | NOT NULL, DEFAULT 0 | 分块数量 |
| metadata | JSONB | | 文档元数据 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_documents_knowledge_base_id` ON (knowledge_base_id), `idx_documents_status` ON (status)

#### document_chunks — 文档分块表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| document_id | UUID | FK → documents.id, NOT NULL | 所属文档 |
| chunk_index | INTEGER | NOT NULL | 分块序号 |
| content | TEXT | NOT NULL | 分块文本 |
| embedding | vector(1536) | | 向量（维度取决于 Embedding 模型） |
| metadata | JSONB | | 分块元数据（页码等） |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_document_chunks_document_id` ON (document_id)；向量索引：使用 pgvector 的 IVFFlat 或 HNSW

---

### 3.6 Agent 执行监控

#### agent_runs — Agent 执行记录表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| trace_id | VARCHAR(64) | UNIQUE, NOT NULL | 追踪 ID |
| conversation_id | UUID | FK → conversations.id | 关联会话 |
| ticket_id | UUID | FK → tickets.id | 关联工单 |
| user_id | UUID | FK → users.id, NOT NULL | 用户 |
| model | VARCHAR(64) | NOT NULL | 使用模型 |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'running' | running / completed / failed / interrupted |
| thread_id | VARCHAR(128) | | LangGraph Thread ID |
| checkpoint_ns | VARCHAR(128) | | LangGraph Checkpoint 命名空间 |
| node_executions | JSONB | | 各节点执行记录 |
| model_calls | INTEGER | NOT NULL, DEFAULT 0 | 模型调用次数 |
| input_tokens | INTEGER | NOT NULL, DEFAULT 0 | 输入 Token |
| output_tokens | INTEGER | NOT NULL, DEFAULT 0 | 输出 Token |
| total_cost | DECIMAL(10,6) | NOT NULL, DEFAULT 0 | 总成本（美元） |
| error_message | TEXT | | 异常信息 |
| started_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |
| completed_at | TIMESTAMPTZ | | |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_agent_runs_trace_id` ON (trace_id), `idx_agent_runs_conversation_id` ON (conversation_id), `idx_agent_runs_status` ON (status), `idx_agent_runs_started_at` ON (started_at)

#### tool_calls — 工具调用记录表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| agent_run_id | UUID | FK → agent_runs.id, NOT NULL | 关联执行记录 |
| tool_name | VARCHAR(64) | NOT NULL | 工具名称 |
| input_params | JSONB | NOT NULL | 输入参数 |
| output_result | JSONB | | 返回结果 |
| status | VARCHAR(32) | NOT NULL, DEFAULT 'pending' | pending / success / failed / timeout |
| duration_ms | INTEGER | | 执行耗时（毫秒） |
| error_message | TEXT | | 错误信息 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_tool_calls_agent_run_id` ON (agent_run_id), `idx_tool_calls_tool_name` ON (tool_name)

---

### 3.7 评估系统

#### evaluation_cases — 评估案例表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| case_id | VARCHAR(64) | UNIQUE, NOT NULL | 案例编号 |
| question | TEXT | NOT NULL | 用户问题 |
| conversation_history | JSONB | | 对话历史 |
| expected_intent | VARCHAR(64) | | 预期意图 |
| expected_tools | JSONB | | 预期调用的工具列表 |
| expected_result | VARCHAR(32) | | 预期结果 |
| expected_approval | BOOLEAN | | 是否需要审批 |
| expected_business_status | VARCHAR(32) | | 预期业务状态 |
| category | VARCHAR(32) | | 案例分类 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_evaluation_cases_case_id` ON (case_id), `idx_evaluation_cases_category` ON (category)

#### evaluation_results — 评估结果表

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | UUID | PK | |
| case_id | UUID | FK → evaluation_cases.id, NOT NULL | 关联案例 |
| agent_run_id | UUID | FK → agent_runs.id | 关联执行记录 |
| run_index | INTEGER | NOT NULL | 运行批次 |
| intent_correct | BOOLEAN | | 意图是否正确 |
| tools_correct | BOOLEAN | | 工具选择是否正确 |
| params_correct | BOOLEAN | | 参数是否正确 |
| task_completed | BOOLEAN | | 任务是否完成 |
| business_rules_correct | BOOLEAN | | 业务规则判断是否正确 |
| approval_correct | BOOLEAN | | 审批触发是否正确 |
| retrieval_hit | BOOLEAN | | 知识检索是否命中 |
| duration_ms | INTEGER | | 执行耗时 |
| input_tokens | INTEGER | | 输入 Token |
| output_tokens | INTEGER | | 输出 Token |
| total_cost | DECIMAL(10,6) | | 总成本 |
| notes | TEXT | | 备注 |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() | |

**索引**：`idx_evaluation_results_case_id` ON (case_id), `idx_evaluation_results_agent_run_id` ON (agent_run_id), `idx_evaluation_results_run_index` ON (run_index)

---

## 四、向量索引配置

```sql
-- pgvector 扩展
CREATE EXTENSION IF NOT EXISTS vector;

-- document_chunks 向量索引（HNSW，兼顾速度与精度）
CREATE INDEX idx_document_chunks_embedding_hnsw
  ON document_chunks
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 200);
```

---

## 五、数据库迁移策略

1. 所有 DDL 通过 **Alembic** 管理
2. 每次模型变更生成独立迁移文件
3. 迁移包含 `upgrade()` 和 `downgrade()` 双向操作
4. 生产环境迁移前先备份
5. 模拟数据通过独立脚本初始化，不混入迁移

```bash
# 生成迁移
alembic revision --autogenerate -m "description"

# 执行迁移
alembic upgrade head

# 回滚
alembic downgrade -1
```

---

## 六、SQLAlchemy 2.0 异步实现（已落地）

项目使用 SQLAlchemy 2.0 异步模式连接 PostgreSQL，核心模块位于 `backend/app/core/database.py`。

### 6.1 引擎配置

```python
from sqlalchemy.ext.asyncio import create_async_engine

engine = create_async_engine(
    url="postgresql+asyncpg://postgres:postgres@localhost:5432/enterprise_service_agent",
    echo=True,           # DEBUG 模式打印 SQL
    pool_size=10,         # 连接池常驻连接数
    max_overflow=20,      # 超出 pool_size 后最大额外连接数
    pool_pre_ping=True,   # 取连接前 SELECT 1 验证有效性
)
```

### 6.2 Session 工厂

```python
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
```

### 6.3 请求级 Session 依赖注入

```python
async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

每个 HTTP 请求通过 `Depends(get_db)` 获得独立 Session，正常结束自动提交，异常自动回滚。

### 6.4 生命周期管理

- **启动时**：FastAPI lifespan 不提前建连接，引擎懒加载
- **关闭时**：`await engine.dispose()` 释放连接池，避免 asyncpg 报错
- **测试时**：`conftest.py` 配置 `WindowsSelectorEventLoopPolicy`（Windows 兼容），共享一个 session-scoped 事件循环

### 6.5 Alembic 数据库迁移

> 使用 Alembic 管理所有 DDL 变更，保证表结构与 ORM 模型一致。

#### 目录结构

```
backend/
  alembic.ini                  # Alembic 主配置
  alembic/
    env.py                     # 迁移环境（导入 Base + models）
    script.py.mako             # 迁移脚本模板
    versions/                  # 自动生成的迁移文件
```

#### 关键配置

| 配置项 | 值 | 说明 |
|--------|-----|------|
| 迁移驱动 | `psycopg2-binary`（同步） | Alembic 用同步连接执行 DDL |
| 运行时驱动 | `asyncpg`（异步） | 应用用异步连接读写数据 |
| `script_location` | `alembic` | 迁移脚本目录 |
| `sqlalchemy.url` | `env.py` 动态注入 | 从 `settings.DATABASE_URL_SYNC` 读取 |

#### 常用命令

```powershell
# 生成初始迁移（对比 models ↔ 数据库，自动生成 CREATE TABLE）
alembic revision --autogenerate -m "init: create 19 tables"

# 执行迁移到最新版本
alembic upgrade head

# 查看当前数据库版本
alembic current

# 查看迁移历史
alembic history

# 回滚一个版本
alembic downgrade -1
```

#### 初始迁移

| 属性 | 值 |
|------|-----|
| Revision ID | `3407685d1ea9` |
| 创建时间 | 2026-12-25 |
| 创建表数 | 19 |
| 状态 | ✅ 已执行 |