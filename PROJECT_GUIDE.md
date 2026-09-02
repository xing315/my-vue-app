# 智能投研网站：2026-08-08 项目容量与线上状态快照

> 统计时间：2026-08-08；工作区：`/Users/zhx/Documents/my-vue-app`；Supabase 项目：`ohnnjrbutzbkmjcdbpxt`。
>
> 本文中的本地容量来自 `du`，云端数据库容量来自 Supabase SQL Editor 的只读查询。容量会随着每日行情、日志、构建产物和数据库记录持续变化。
>
> 本文保留当日容量和线上状态用于历史对照。当前页面功能、架构、接口和维护方式请以 [README](README.md)、[页面与功能手册](docs/PAGES_AND_FEATURES.md)、[系统架构](docs/ARCHITECTURE.md)、[数据与接口](docs/DATA_AND_APIS.md) 和 [运行维护手册](docs/OPERATIONS.md) 为准。

## 1. 当前规模总览

| 项目 | 当前数量或容量 | 说明 |
| --- | ---: | --- |
| 本地项目总占用 | **699 MB** | 包含依赖、Python 虚拟环境、行情数据、Git 和构建产物 |
| Supabase 数据库 | **24 MB** | 整个 Postgres 数据库当前实际大小 |
| Supabase `public` 表 | **12 MB** | 业务表、索引等关系对象合计 |
| 本地业务 HTTP 接口 | **6 个** | 当前源码含健康检查、看板、回测、选股、详情和新闻 |
| Supabase Edge Functions | **3 个** | 云端 HTTP 接口 |
| 主要 HTTP 接口合计 | **9 个** | 6个FastAPI入口和3个Edge Functions |
| 数据库 RPC 函数 | **7 个** | 配额、会员订单和更新时间等数据库函数 |
| 仓库当前声明的业务表 | **21 张** | 2026-08-22源码统计；历史线上状态仍见下文 |
| 线上实际 `public` 表 | **16 张** | 不包括 `auth`、`storage` 等 Supabase 系统表 |
| 本地历史行情文件 | **5,204 个** | 每只股票一个 Parquet 文件 |

## 2. 本地存储占用

主要目录如下。子目录会被父目录包含，不应把所有行再次直接相加。

| 路径 | 大小 | 内容 |
| --- | ---: | --- |
| 项目整体 | **699 MB** | 当前工作区总占用 |
| `quant-service/` | **608 MB** | Python 服务、虚拟环境和量化数据 |
| `quant-service/.venv/` | **342 MB** | Python 第三方依赖，可删除后按需重建 |
| `quant-service/data/` | **265 MB** | 真正需要长期保留的量化数据 |
| `quant-service/data/raw/` | **239 MB** | 5,204 只股票的 Parquet 历史行情及原始快照 |
| `quant-service/data/quant.duckdb` | **21 MB** | 本地分析数据库 |
| `quant-service/data/latest-dashboard.json` | **5.2 MB** | 网站当前使用的盘后完整快照 |
| `node_modules/` | **79 MB** | Node 依赖，可通过 `npm install` 重建 |
| `.git/` | **4.5 MB** | Git 历史与元数据 |
| `dist/` | **3.5 MB** | Vue 生产构建产物，可重新构建 |
| `supabase/` | **684 KB** | 数据库迁移和 Edge Functions 源码 |
| `src/` | **304 KB** | Vue 前端源码 |

### 哪些可以安全重建

- `node_modules/`：删除后运行 `npm install`。
- `quant-service/.venv/`：删除后再次运行量化命令会按 `requirements.txt` 重建。
- `dist/`：删除后运行 `npm run build`。
- Python 缓存、测试缓存：不属于业务数据，可以清理。

不要随意删除 `quant-service/data/raw/`、`quant.duckdb`、`.env` 或 Supabase 数据。`raw/history` 是增量行情的基础，删除后会触发全量重拉。

## 3. 云端存储现状

Supabase 当前查询结果：

- 数据库总大小：**24 MB**。
- `public` 表及索引：**12 MB**。
- 最大表 `quant_latest_scores`：约 **11 MB**，是主要业务占用。
- `app_telemetry_events`：约 **208 KB**。
- `private_library_documents`：约 **192 KB**。
- 其他当前表大多为 16–72 KB。

数据库大小与 Supabase 磁盘大小不是同一个概念。磁盘还包括 WAL 和系统文件；Supabase 控制台的数据库容量指标通常每日更新。需要复查时，在 SQL Editor 执行：

```sql
select pg_size_pretty(pg_database_size(current_database())) as database_size;

select
  relname as table_name,
  pg_size_pretty(pg_total_relation_size(relid)) as total_size
from pg_catalog.pg_statio_user_tables
order by pg_total_relation_size(relid) desc;
```

Storage 中声明了公开只读桶 `quant-stock-charts`，用于保存 gzip 图表分片。数据库 24 MB **不包含** Storage 对象体积。对象容量应在 Supabase Dashboard → Storage 或项目用量页面单独查看。

## 4. HTTP 接口清单

### 4.1 本地 FastAPI：6 个

开发环境基址：`http://127.0.0.1:8000`。Vite 会把 `/api/quant/*` 代理到该地址。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/health` | 服务健康检查 |
| GET | `/api/quant/dashboard` | 投研驾驶舱、市场快照、评分、推荐与信号 |
| GET | `/api/quant/backtest` | 可配置的无未来数据前向回测；短样本不年化 |
| GET | `/api/quant/screener` | 多条件选股、排序和分页 |
| GET | `/api/quant/stocks/{symbol}` | 个股价格、均线、财务和风险统计 |
| GET | `/api/quant/news?symbols=...` | 真实财经资讯及股票精确关联 |

### 4.2 Supabase Edge Functions：3 个

| 方法 | Function | 用途 |
| --- | --- | --- |
| POST | `app-events` | Android/客户端埋点批量写入 |
| POST | `financial-news` | 云端财经资讯获取和股票关联 |
| POST | `deepseek-chat` | 普通知识问答和有证据约束的 AI 研究简报 |

### 4.3 数据库自动接口

Supabase 会为暴露的 `public` 表提供 REST Data API，并为允许调用的数据库函数提供 RPC。它们受表权限和 RLS 控制，不应与上面的9个主要HTTP入口简单相加。

仓库目前包含 7 个数据库函数：

- `consume_ai_daily_quota`
- `create_member`
- `apply_member_transaction`
- `reverse_member_transaction`
- `ensure_default_membership_products`
- `apply_member_order`
- `set_quant_saved_screen_updated_at`

## 5. 数据库表清单

### 5.1 量化与投研：13 张

| 表 | 作用 | 访问模型 |
| --- | --- | --- |
| `quant_market_snapshots` | 每日市场宽度、风险、模型版本和数据源 | 公开只读，服务端写入 |
| `quant_latest_scores` | 每只股票最新评分和详情 | 公开只读，服务端覆盖发布 |
| `quant_daily_recommendations` | 每日 Top 30 与排名变化 | 公开只读，服务端写入 |
| `quant_daily_scores` | 历史每日评分 | 登录用户读取，服务端写入 |
| `quant_watchlist` | 用户云端自选股 | 用户只能管理自己的记录 |
| `quant_holdings` | 用户云端持仓 | 用户只能管理自己的记录 |
| `quant_alert_rules` | 用户预警规则 | 用户只能管理自己的记录 |
| `quant_signal_events` | 盘后评分、均线、Top 30 等信号 | 登录用户读取，服务端写入 |
| `quant_user_alerts` | 用户预警收件箱和已读状态 | 用户只能管理自己的记录 |
| `quant_saved_news` | 用户收藏的真实新闻 | 用户只能管理自己的记录 |
| `quant_saved_screens` | 专业筛选器保存方案 | 用户只能管理自己的记录 |
| `quant_trade_journal` | 手工交易、理由和复盘记录 | 用户只能管理自己的记录 |
| `quant_research_notes` | 个股逻辑、反证和复查计划 | 用户只能管理自己的记录 |

### 5.2 AI、博客、会员、资料与遥测：8 张

| 表 | 作用 |
| --- | --- |
| `ai_daily_usage` | AI 每日配额计数 |
| `blog_posts` | 博客文章 |
| `members` | 会员账户 |
| `member_transactions` | 会员交易主记录 |
| `member_transaction_items` | 会员交易明细 |
| `membership_products` | 会员产品配置 |
| `private_library_documents` | 私人资料库文档及结构化内容 |
| `app_telemetry_events` | Android/客户端埋点事件 |

### 5.3 当前线上与迁移文件的差异

在2026-08-08快照时，仓库迁移声明 **18 张**业务表，线上只读查询发现 `public` 下共有 **16 张**表。当前仓库已增加到21张，以下差异仅保留为当日部署记录：

- 尚未在线上出现：`quant_watchlist`、`quant_holdings`、`quant_daily_scores`。
- 线上额外存在旧表：`transactions`，它不在当前迁移文件中。

因此页面若访问自选、持仓或历史评分，仍可能得到 `PGRST205 / schema cache` 错误。应在 Supabase SQL Editor 单独执行 `supabase/migrations/202608020001_quant_research.sql`，确认成功后再刷新页面。不要把全部迁移一次性粘贴重复执行，否则已有 policy 可能导致整批事务回滚。

## 6. 第一次使用

### 6.1 环境要求

- Node.js：`^20.19.0` 或 `>=22.12.0`。
- Python：当前本机使用 Python 3.9 虚拟环境。
- Supabase 项目已经创建并配置前端 publishable key。
- DeepSeek 功能需要云端 secret，不能写入前端源码或提交到 Git。

### 6.2 安装与启动

```sh
cd /Users/zhx/Documents/my-vue-app
npm install
npm run dev
```

`npm run dev` 会同时启动：

- Vue/Vite 网站，通常为 `http://127.0.0.1:5173`；
- FastAPI 量化服务：`http://127.0.0.1:8000`。

如果 8000 已有服务则直接复用。只启动前端可使用 `npm run dev:web`；只启动后端可使用 `npm run quant:server`。

## 7. 每日盘后使用流程

交易日收盘且数据源完成更新后执行：

```sh
cd /Users/zhx/Documents/my-vue-app
npm run quant:sync
```

该命令执行完整流水线：

1. 新浪获取当天全市场行情快照；新浪失败时才尝试东方财富和 BaoStock。
2. 检查每只股票本地 Parquet 的最后交易日。
3. 只补最后日期之后的缺失行情；已有日期不会重新下载。
4. 盘后快照已经包含当天 OHLC 时，直接追加当天记录。
5. 同一财报周期直接复用本地财务缓存，不重复拉取全市场财务指标。
6. 更新 DuckDB、评分、Top 30、信号和 JSON 快照。
7. 自动发布到 Supabase；发布失败时命令返回失败，不会伪装成功。

同步完成后再运行或保持：

```sh
npm run dev
```

## 8. 常用命令

| 命令 | 用途 |
| --- | --- |
| `npm run dev` | 同时启动网站与量化 API |
| `npm run dev:web` | 仅启动网站 |
| `npm run quant:server` | 仅启动量化 API |
| `npm run quant:sync` | 增量同步、评分、生成信号并发布 Supabase |
| `npm run quant:db:init` | 初始化或检查本地 DuckDB |
| `npm run build` | Vue 生产构建 |
| `cd quant-service && .venv/bin/python -m pytest -q` | Python 单元测试 |

## 9. Supabase 部署与维护

### 数据库迁移

CLI 正常时：

```sh
npx supabase@latest link --project-ref ohnnjrbutzbkmjcdbpxt
npx supabase@latest db push
```

如果 CLI 出现 `permission denied to alter role`，使用已登录的 Dashboard → SQL Editor，按文件顺序逐份执行尚未部署的迁移。每份执行后立即验证对应表，避免把多份 SQL 合成一个大事务。

### Edge Functions

```sh
npx supabase@latest functions deploy app-events --project-ref ohnnjrbutzbkmjcdbpxt
npx supabase@latest functions deploy financial-news --project-ref ohnnjrbutzbkmjcdbpxt
npx supabase@latest functions deploy deepseek-chat --project-ref ohnnjrbutzbkmjcdbpxt
```

DeepSeek 需要设置：

```sh
npx supabase@latest secrets set DEEPSEEK_API_KEY=你的密钥 --project-ref ohnnjrbutzbkmjcdbpxt
npx supabase@latest secrets set AI_ALLOWED_USER_ID=你的用户UUID --project-ref ohnnjrbutzbkmjcdbpxt
```

不要把 service role/secret key 写入 Vue、提交到 Git，或发送给浏览器。前端只能使用 publishable key；本地发布脚本的密钥保存在 `quant-service/.env`。

## 10. 故障排查

### `ECONNREFUSED 127.0.0.1:8000`

量化 API 没有启动。停止旧 Vite 后运行 `npm run dev`，或单独运行 `npm run quant:server`。

### `Could not find the table ... in the schema cache`

对应迁移尚未成功执行。当前重点检查 `quant_watchlist`、`quant_holdings` 和 `quant_daily_scores`。

### 东方财富反复 `ConnectionError`

东方财富 `push2` 非官方接口会主动断连。当前同步已经改为新浪优先，东方财富只做备用，不影响常规同步。

### Supabase 发布失败

检查 `quant-service/.env` 中是否配置：

- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

仅确认变量是否存在，不要在日志、截图或 Git 中输出真实值。

### 数据空间增长过快

优先检查：

1. `quant-service/data/raw/history` 是否出现重复或异常大文件；
2. `app_telemetry_events` 是否需要保留期限；
3. Storage 的 `quant-stock-charts` 是否残留旧图表分片；
4. `quant_latest_scores.detail` 是否保存了不必要的大字段；
5. Supabase Database Reports 中的数据、索引和 WAL 占用。

不要直接运行 `VACUUM FULL` 或批量删除线上数据；这类操作会锁表或造成不可恢复的数据损失，应先备份并明确清理范围。

## 11. 生产使用边界

- 只提供盘后分析，不接券商、不自动交易。
- AI 只解释服务端确认的评分、财务、行情和新闻，不修改评分，不给目标价和买卖指令。
- 新闻源失败时明确返回不可用，不生成虚构新闻。
- 回测未完成时继续显示真实验证状态，不包装成有效历史业绩。
- 本地 Parquet/DuckDB 保存重历史数据，Supabase 保存网站发布快照和个人状态，避免免费云数据库快速膨胀。

## 12. 参考

- Supabase 数据库与磁盘容量说明：<https://supabase.com/docs/guides/platform/database-size>
- 项目主说明：[`README.md`](./README.md)
- 量化服务说明：[`quant-service/README.md`](./quant-service/README.md)
- 数据库迁移：[`supabase/migrations`](./supabase/migrations)
