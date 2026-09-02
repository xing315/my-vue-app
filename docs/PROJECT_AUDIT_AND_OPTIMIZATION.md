# 项目结构审计与质量优化说明

> 完成日期：2026-09-01  
> 项目：Zhang Space / A 股量化投研与个人数字空间

## 1. 审计结论

项目已经形成 Vue 前端、FastAPI 量化服务、本地 DuckDB/Parquet 与 Supabase 云端业务层协作的完整系统。本轮没有继续增加大型功能，而是集中解决权限可信度、导航结构、数据降级、同步幂等、测试入口和维护文档问题。

| 等级 | 审计发现 | 处理结果 |
| --- | --- | --- |
| 高 | 所有者权限依赖前端邮箱常量 | 改为 `app_metadata.role=owner`，RLS 与路由统一校验 |
| 高 | 认证和记账页面输出用户、会话与 Token 调试信息 | 已移除敏感日志和额外用户对象缓存 |
| 高 | `SECURITY DEFINER` RPC 可能继承默认 PUBLIC 执行权限 | 新迁移显式撤销 PUBLIC/anon 并按角色重新授权 |
| 中 | 手写 History API 切页，刷新、深链和权限跳转难维护 | 已引入 Vue Router 与路由守卫 |
| 中 | 本机交易日记合并可能重复写入云端 | 新增 `client_record_id` 幂等键和唯一索引 |
| 中 | 量化接口的数据时点和错误结构不统一 | 增加统一元数据与错误契约 |
| 中 | 前端没有自动化测试 | 已引入 Vitest，覆盖权限、跳转和 API 客户端 |
| 低 | 根目录散落历史排障 SQL 和 HTML | 已归档到 `scripts/diagnostics/legacy/` |

## 2. 当前结构与数据流

- 浏览器：Vue 3、Vue Router、Supabase JavaScript SDK。
- 本地 API：FastAPI 提供看板、选股、个股详情、回测、因子和流水线状态。
- 本地分析数据：DuckDB 保存结构化评分与运行记录，Parquet 保存历史行情，JSON 保存发布快照。
- 云端业务：Supabase Auth、Postgres、RLS、Storage 与 Edge Functions。
- 降级顺序：本地正式 API → Supabase 正式快照 → 带醒目标记的演示数据。

量化模块已经接入交易复盘、研究笔记、预警中心、组合风险、回测历史和流水线状态。`Quant.vue` 继续作为共享状态容器，复杂业务视图已逐步下沉到独立组件；后续新增页面应继续拆分，避免重新膨胀。

## 3. 本轮主要修改

### 3.1 路由与身份

- 建立首页、博客、资讯、量化、会员、App 观测、工具、私人资料库、记账和认证的真实 URL。
- `/quant/stocks/:symbol` 支持直接打开股票详情，不再依赖 `sessionStorage`。
- 会员和记账要求登录；App 观测和私人资料库要求 owner 角色。
- 登录后只接受站内绝对路径作为 redirect，拒绝外部 URL 和 `//host` 形式的开放跳转。

### 3.2 Supabase 安全

- 新增迁移 `20260901083627_trusted_owner_and_rpc_hardening.sql`。
- 私人资料库和 App 遥测的读取策略使用不可由普通用户修改的 `app_metadata.role`。
- 用户持仓、日记、笔记、会员等继续依靠 `auth.uid() = user_id` 隔离。
- 服务角色 RPC 与登录用户 RPC 分别授权，避免默认 PUBLIC 权限。
- 新表在当前 Supabase Data API 规则下可能需要显式开放；部署后必须验证 grant 与 RLS 两层权限。

### 3.3 数据可靠性

- 看板响应增加 `asOfDate`、`liveQuoteTime`、`dataMode`、`modelVersion`。
- HTTP 错误同时保留 `detail` 兼容字段，并提供 `error.code/message/retryable`。
- 演示快照下禁止启动回测，避免将演示数据误认为正式研究结果。
- 盘中报价失败不再静默吞掉，页面会给出可恢复提示。
- 交易日记使用浏览器生成 UUID 作为 `client_record_id`，实现本地到云端的重复提交保护。

## 4. 部署步骤

### 4.1 前端环境

复制 `.env.example` 为 `.env` 并配置：

```text
VITE_SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
```

旧的 `VITE_SUPABASE_ANON_KEY` 暂时兼容，但新部署统一使用 publishable key 名称。

### 4.2 owner 角色

使用 Supabase Dashboard 或受控的服务端管理流程，把所有者账户的 `raw_app_meta_data` 设置为：

```json
{"role":"owner"}
```

修改后退出并重新登录或刷新 Session，使新 JWT 生效。不要把角色写入 `user_metadata`。

### 4.3 数据库

```sh
npx supabase link --project-ref YOUR_PROJECT_REF
npx supabase db push
```

部署后分别使用 anon、普通 authenticated、owner 和 service role 验证权限。当前任务没有直接修改线上数据库，因此线上验证仍属于部署步骤。

### 4.4 SPA 回退

Vue Router 使用 History 模式。Netlify、Nginx 或其他静态服务器必须把未知前端路径回退到 `/index.html`，否则直接刷新 `/quant/stocks/600036` 会返回 404。

## 5. 测试结果

2026-09-01 本地最终验收：

- `npm run test`：2 个测试文件、5 个前端测试通过。
- `npm run test:python`：26 个 Python 测试通过。
- `npm run build`：生产构建通过。
- `git diff --check`：通过。

覆盖内容包括可信 owner 角色、redirect 过滤、API 错误契约、量化响应元数据、滑点上限、信号冷却和既有评分/筛选/发布/回测逻辑。

## 6. 已知限制

- 线上 Supabase 迁移和四角色权限矩阵未在本轮直接执行，需要部署后验证。
- npm 审计报告 7 个依赖漏洞（1 low、6 high）；未直接运行可能升级主版本的自动修复命令，应单独评估依赖链后处理。
- `Quant.vue` 虽已使用多个业务子组件，仍承担较多共享状态；后续应按量化子路由继续渐进拆分。
- 组合风险目前是集中度和线性历史风险近似，不是包含相关矩阵的精确 VaR 模型。
- 浏览器冒烟测试依赖本地正式数据和可用的 Supabase 登录环境；离线环境只能验证公开页面、路由和演示降级。

## 7. 后续维护清单

- 每次数据库变更都创建新的迁移，不修改已部署迁移。
- 每次权限变更后重新获取 JWT，再测试 anon、普通用户、owner 和 service role。
- 新增量化接口时保持统一元数据和错误结构。
- 新增页面必须注册真实路由，并补刷新、深链和权限测试。
- 模型参数调整前后保存版本、参数指纹和回测对比。
- 定期执行 `npm audit`，先评估再升级，不使用未经验证的强制修复。
- 每次交付至少运行 `npm run test:all` 和 `git diff --check`。
