# Enterprise Service Agent · 管理后台

第 8 阶段前端，使用 Vue 3 + Vite + Element Plus + Pinia + Vue Router + ECharts + Axios。

## 启动

先在 `backend/` 启动 FastAPI（默认 `http://127.0.0.1:8000`），再启动前端：

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

打开 <http://127.0.0.1:5173>。默认 `/api` 请求由 Vite 代理到 `http://127.0.0.1:8000`；如需调整，复制 `.env.example` 为 `.env.local` 并修改 `VITE_API_PROXY_TARGET` / `VITE_API_BASE_URL`。

> 本机验证环境为 Node v26.15.1、npm 11.21.3；Node 18 不满足 Vite 8 的引擎要求。Windows PowerShell 若拦截 `npm.ps1`，请使用 `npm.cmd`。

## 构建与预览

```powershell
npm.cmd run build
npm.cmd run preview
```

预览地址为 <http://127.0.0.1:4173>，同样带 `/api` 代理。生产静态部署需要将 SPA 未命中路径回退到 `index.html`，并把 `/api` 转发至后端。

## 已接入的页面

- `/login`：账号密码登录；仅 `admin` / `agent` / `approver` 可进入后台，`customer` 登录后显示 403。
- `/dashboard`：运营总览，由真实列表数据聚合统计，ECharts 展示订单/工单状态分布。
- `/orders`：订单筛选、分页、详情、支付、管理员发货。
- `/tickets`：工单筛选、分页、详情时间线、处理/完成/驳回等按角色允许的状态操作。
- `/approvals`：审批任务列表、筛选、详情与批准/驳回（仅 admin/approver）。
- `/knowledge`：知识库新建/删除、文档上传/删除、解析轮询与语义检索。
- `/assistant`：真实会话列表、事件级 SSE 对话、工具调用步骤、安全 Markdown 渲染；仅本人会话可见，实时回复可跳转本次运行详情，刷新历史只显示已持久化内容。
- `/agent-runs`：真实运行记录、筛选、详情抽屉、工具调用与轨迹、Token 统计和成本说明；仅 `admin` / `agent` 可访问，成本仅 `admin`。

未实现评估中心（8.11）：后端暂无评估接口，不提供模拟数据页面。Agent 对话当前使用基础 `run_agent()` 工具循环，不是 LangGraph `run_workflow()` 的 HTTP 暴露。

## 认证与接口边界

- Axios 统一加 Bearer Token；401 时仅进行一次刷新并重试原请求，刷新失败清理会话并跳转登录。
- 会话（access token、refresh token、用户信息）保存在浏览器 `localStorage`。后端尚无 `/auth/logout`，本地退出不会撤销已签发的 JWT。
- 登录接口返回 `{code: 20000, data}`，HTTP 层已适配；刷新只返回新 access token。
- 订单物流、退款审批详情接口当前不存在；页面不展示虚构轨迹或金额，审批页提示先核对关联退款申请 ID。
- 智能客服的 SSE 为事件级流式，`message` 一次返回完整回复；未配置模型单价时监控成本显示“不估算”，不将 0 当作真实费用。
- 知识库后端路由目前未挂登录校验，前端路由守卫不能替代后端权限校验；此边界记录于 `docs/PROJECT_STATUS.md`。

## 验证

- `npm.cmd run build` 成功；Vite 会给出部分 chunk 超过 900 kB 的体积提示，不影响运行。
- 已通过真实 Edge 无头浏览器的 35 项业务/权限/知识库端到端检查，以及智能客服 SSE/Agent 监控的专项联调；本轮自建测试数据与临时脚本随后已清理，均不纳入仓库。
- 第 8 阶段完成范围与后端回归结果记录在 `docs/PROJECT_STATUS.md §三 3.8`。
