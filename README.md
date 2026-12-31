# Enterprise Service Agent

> 企业智能售后运营 Agent 平台 —— 把订单、工单、退款审批、知识库与 AI 客服放进同一个工作台。

**Enterprise Service Agent** 是一个面向电商售后场景的全栈项目：后端基于 FastAPI，使用工具调用、RAG 混合检索和 LangGraph 工作流处理售后问题；前端提供 Vue 3 管理后台，让客服、审批人和管理员能够查看真实业务数据并完成人工处理。

> **当前进度：第 8 阶段管理后台已交付（8.1～8.10，10/11）。**  
> 8.11 评估中心因缺少后端接口未实现，第 9、10 阶段尚未开始。完整状态、已知问题和后续计划见 [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)。

---

## 目录

- [功能概览](#功能概览)
- [系统架构](#系统架构)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
- [管理后台页面](#管理后台页面)
- [项目结构](#项目结构)
- [测试与验证](#测试与验证)
- [已知边界](#已知边界)
- [项目文档](#项目文档)

---

## 功能概览

### 业务后端

- **电商售后业务**：商品、售后政策、订单、工单、退款申请与人工审批。
- **Agent 工具调用**：`run_agent()` 根据用户问题自动调用订单、商品、物流、售后政策、退款资格、工单和退款进度等工具；工具执行会继承当前用户身份并校验数据归属。
- **RAG 知识库**：支持 PDF、DOCX、TXT、Markdown 文档上传与解析，使用 pgvector 语义检索、jieba + BM25 关键词检索、Rerank 重排，并在回答中返回引用来源。
- **LangGraph 工作流**：基于状态图编排售后流程，支持 `interrupt / resume` 与 PostgreSQL checkpoint 持久化。
- **人工审批闭环**：退款等关键操作进入人工审批；支持批准/驳回、状态联动、退款幂等键，以及审批任务过期机制。
- **Agent 执行监控**：记录执行状态、工具调用、轨迹、Token 用量与耗时；提供列表、详情、轨迹和统计接口。
- **认证与权限**：JWT 登录与刷新，RBAC 区分 `customer`、`agent`、`approver`、`admin` 四类角色。

### 管理后台

- 登录与会话管理，401 自动刷新 Token 并重试，按角色控制路由和操作入口。
- 运营总览：真实订单、工单、待审批退款、知识库数据聚合，ECharts 图表展示。
- 订单、工单、退款审批和知识库的真实数据管理。
- 智能客服：真实会话、事件级 SSE 回复、工具步骤、Markdown 安全渲染与本次运行详情。
- Agent 执行记录：运行筛选、轨迹抽屉、Token 统计与成本说明。

---

## 系统架构

```mermaid
flowchart TB
    UI["Vue 3 管理后台"] -->|HTTP / SSE| API["FastAPI · JWT + RBAC"]
    API --> AGENT["Agent 工具循环 run_agent"]
    API --> SVC["业务服务层"]
    API --> WF["LangGraph 工作流"]
    AGENT --> TOOLS["业务工具"]
    TOOLS --> SVC
    AGENT --> RAG["RAG 混合检索"]
    SVC --> DB[("PostgreSQL 16 + pgvector")]
    RAG --> DB
    AGENT --> LLM["OpenAI 兼容 LLM"]
    RAG --> LLM
    WF --> DB
```

系统采用模块化单体结构，前端与后端分离开发；开发环境由 Vite 将 `/api` 请求代理到 FastAPI。`docker-compose.yml` 当前提供 PostgreSQL 16（含 pgvector）与 Redis 7；**Redis 已列入 Compose，但当前业务代码尚未使用**。

---

## 技术栈

| 层次 | 技术 |
|---|---|
| 后端框架 | Python 3.11+、FastAPI、Uvicorn、Pydantic v2 |
| 数据库 | PostgreSQL 16、pgvector、SQLAlchemy 2.0 async、asyncpg、Alembic |
| 认证 | PyJWT、passlib[bcrypt]、RBAC |
| Agent | OpenAI 兼容 SDK、Function Calling、多轮工具循环、LangGraph 1.x |
| RAG | sentence-transformers、BAAI/bge-small-zh-v1.5、BAAI/bge-reranker-base、jieba、BM25 |
| 文档解析 | PyMuPDF、python-docx |
| 前端 | Vue 3、Vite 8、Element Plus、Pinia、Vue Router、ECharts、Axios |
| 基础设施 | Docker Compose |

> 前端要求 **Node.js >= 20.19**（Vite 8 的引擎要求）。Windows PowerShell 如果拦截 `npm.ps1`，请改用 `npm.cmd`。

---

## 快速开始

### 1. 环境准备

- Python 3.11+
- Node.js 20.19+ 与 npm
- Docker Desktop 或其他可用的 Docker + Docker Compose
- 一个 OpenAI 兼容的大模型 API Key（用于智能客服、Agent 工具调用与 RAG 生成）

首次安装依赖需要网络；Embedding / Rerank 模型在首次使用时可能下载到本机缓存。仅查看管理后台、订单、工单、审批等页面不需要调用模型。

### 2. 获取代码并启动基础服务

```powershell
git clone https://github.com/starparkin/enterprise-service-agent.git
cd enterprise-service-agent
docker compose up -d postgres redis
```

### 3. 启动后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env
# 编辑 .env：至少确认数据库配置、JWT_SECRET_KEY 和 DEEPSEEK_API_KEY

alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/v1/health>
- `.env.example` 的数据库默认值与 `docker-compose.yml` 对齐：数据库 `enterprise_service_agent`，用户 `postgres`。生产环境务必更换 `JWT_SECRET_KEY`。
- `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL` 指向实际使用的 OpenAI 兼容服务；本项目联调环境使用 DashScope 的 `qwen-plus`。
- `.env` 包含密钥，已被 `.gitignore` 忽略，不要提交到仓库。
- 新数据库默认没有业务数据，需要通过接口创建或自行导入测试数据。

如果 PowerShell 不允许执行激活脚本，可以不激活虚拟环境，直接使用 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` 和 `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`。

### 4. 创建本地管理员账号

公开注册接口只能创建 `customer`；管理后台需要 `admin`、`agent` 或 `approver` 角色。下面是**本地开发用**的 PowerShell 脚本，请在 `backend` 目录执行，并把 `PASSWORD` 改为自己的强密码：

```powershell
@'
import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.user import User

USERNAME = "local_admin"
PASSWORD = "ChangeMe_Str0ng!"

async def main():
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == USERNAME))).scalar_one_or_none()
        if user is None:
            user = User(username=USERNAME, display_name="Local Admin", role="admin")
            db.add(user)
        user.hashed_password = hash_password(PASSWORD)
        user.role = "admin"
        user.is_active = True
        await db.commit()
        print(f"Admin ready: {USERNAME}")

asyncio.run(main())
'@ | .\.venv\Scripts\python.exe -
```

### 5. 启动前端

打开另一个终端：

```powershell
cd frontend
npm install
npm run dev
```

打开 <http://127.0.0.1:5173>，使用刚才创建的管理员账号登录。前端默认请求 `/api/v1`，由 Vite 代理到 `http://127.0.0.1:8000`；如需修改，将 `frontend/.env.example` 复制为 `frontend/.env.local` 后调整。

生产构建与本地预览：

```powershell
npm run build
npm run preview
```

预览地址为 <http://127.0.0.1:4173>。

---

## 管理后台页面

| 路由 | 页面 | 能力 |
|---|---|---|
| `/login` | 登录 | 账号密码登录、会话恢复、本地退出 |
| `/dashboard` | 运营总览 | 订单/工单/退款/知识库真实聚合数据、ECharts 图表、最近工单 |
| `/orders` | 订单管理 | 分页、状态筛选、详情、支付；管理员可发货 |
| `/tickets` | 工单中心 | 状态/类型筛选、详情时间线、按角色处理工单 |
| `/approvals` | 退款审批 | 审批列表与筛选、批准/驳回（仅 `admin` / `approver`） |
| `/knowledge` | 知识库 | 知识库与文档管理、上传解析状态轮询、语义检索测试 |
| `/assistant` | 智能客服 | 会话列表、新建/删除、事件级 SSE 对话、工具步骤、运行详情链接 |
| `/agent-runs` | Agent 执行记录 | 运行列表、筛选、轨迹详情、Token/成本说明（仅 `admin` / `agent`） |

管理后台仅 `admin`、`agent`、`approver` 可进入；`customer` 以及越权路由会显示 403。

---

## 项目结构

```text
enterprise-service-agent/
├── backend/
│   ├── app/
│   │   ├── api/           # 认证、商品、订单、工单、退款、审批、知识库、会话、Agent、监控
│   │   ├── agents/        # run_agent 工具循环与工具函数
│   │   ├── workflows/     # LangGraph 工作流
│   │   ├── rag/           # 文档解析、分块、向量化、混合检索与 Rerank
│   │   ├── services/      # 业务服务
│   │   ├── repositories/  # 数据访问
│   │   ├── models/        # SQLAlchemy ORM
│   │   ├── schemas/       # Pydantic 模型
│   │   └── core/          # 配置、数据库、安全、异常、日志
│   ├── alembic/           # 数据库迁移
│   ├── tests/             # 后端 pytest 测试
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/           # 接口封装与 SSE 读取
│   │   ├── views/         # 登录、总览、订单、工单、审批、知识库、客服、监控
│   │   ├── components/    # 公共组件
│   │   ├── composables/   # 组合式逻辑
│   │   ├── layouts/       # 管理后台布局
│   │   ├── router/        # 路由与角色守卫
│   │   ├── stores/        # Pinia 状态
│   │   └── utils/         # 格式化、会话、Markdown 等工具
│   ├── README.md
│   └── package.json
├── docs/                  # 设计、架构、数据库、接口、计划、进度与学习文档
├── docker-compose.yml     # PostgreSQL + Redis
└── README.md
```

---

## 测试与验证

以下为 [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) 记录的 2026-12-30 验证结果：

- **后端自动化测试**：合计 **215 passed**，覆盖认证、商品、订单、工单、退款、审批、RAG、工作流、Agent 工具函数与接口。
- **前端构建**：`npm run build` 成功（Vite 8.4.6，2291 modules）；存在部分 chunk 超过 900 kB 的体积提示，不影响功能。
- **浏览器端到端**：使用真实 Microsoft Edge 无头浏览器验证登录、RBAC、列表筛选、订单支付、工单流转、退款审批、知识库全流程共 35 项；智能客服与 Agent 监控的 SSE / 权限专项联调通过。
- 测试依赖 PostgreSQL；需要真实 LLM / 网络的脚本（如 `tests/manual_test_llm.py`、`tests/manual_test_agent.py`）不在自动化 pytest 范围内。临时 E2E 脚本与测试数据不纳入仓库。

接口与响应以 [docs/API_SPEC.md](docs/API_SPEC.md) 和实际路由为准。

---

## 已知边界

这是一个**做到第八阶段可演示范围**的项目，不是完整生产系统。目前主要边界包括：

- **评估中心（8.11）未实现**：后端尚无 `/api/v1/evaluation` 接口，也没有评估数据集与报告页面；前端不展示模拟结果。
- **部署与简历包装（第 9、10 阶段）未开始**：Compose 目前只编排 PostgreSQL、Redis，不包含前后端生产容器、Nginx 或 CI/CD。
- **智能客服使用基础 `run_agent()`**：`POST /api/v1/agent/chat` 不是 LangGraph `run_workflow()` 的 HTTP 入口；审批接口不会自动触发工作流 Resume。
- **事件级 SSE，不是逐 token 输出**：`message` 事件一次返回完整回复；历史会话重新打开时只展示已持久化内容，本次运行的步骤和详情链接仅在实时发送时保留。
- **监控成本未估算**：尚未配置模型单价，接口返回 `pricing_configured=false`，页面不把 `total_cost_usd=0` 解读为免费或真实费用。
- **知识库后端鉴权缺失**：RAG 管理接口目前未挂登录/角色校验，前端路由守卫不能替代后端权限控制，公网部署前必须补齐。
- **业务接口字段不完整**：退款审批列表不返回金额、原因和关联订单信息；订单没有物流轨迹接口；审批通过后的退款为模拟执行，不产生真实资金流水。
- **已知技术遗留**：审批 `resume_workflow()` 需手动调用；`RefundRequest.executed_at` 未落库；退款通过后订单状态未更新。详见项目进度文档中的风险表。

---

## 项目文档

| 文档 | 内容 |
|---|---|
| [docs/PROJECT_MASTER.md](docs/PROJECT_MASTER.md) | 项目需求、定位、功能模块与验收标准 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 系统分层架构、技术选型与数据流 |
| [docs/DATABASE.md](docs/DATABASE.md) | 数据库表、索引与关系设计 |
| [docs/API_SPEC.md](docs/API_SPEC.md) | 接口规范、请求响应、SSE 与权限约定 |
| [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) | 分阶段开发计划与里程碑 |
| [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) | 当前进度、验证结果、已知问题与下一步 |
| [frontend/README.md](frontend/README.md) | 管理后台运行、页面与接口边界说明 |

---

<p align="center">Enterprise Service Agent · 让每一次服务都有据可循</p>
