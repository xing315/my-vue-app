# 数据与接口

> 更新日期：2026-09-07。当前 FastAPI 有9个GET接口。业务表和RPC以迁移文件为准，不以文档历史统计数判断部署状态。

## FastAPI接口

开发基址为 `http://127.0.0.1:8000`，Vite把 `/api/quant/*` 代理到该服务。

| 方法 | 路径 | 主要输入 | 用途 |
| --- | --- | --- | --- |
| GET | `/health` | 无 | 服务健康检查 |
| GET | `/api/quant/dashboard` | 无 | 市场、评分、Top 30、信号和来源状态 |
| GET | `/api/quant/backtest` | 资金、天数、持股数、门槛、费用 | 无未来数据前向回测 |
| GET | `/api/quant/backtest/history` | limit | 回测运行历史 |
| GET | `/api/quant/factors/ic` | horizon | 因子IC分析 |
| GET | `/api/quant/pipeline/status` | 无 | 流水线状态 |
| GET | `/api/quant/screener` | 搜索、行业、市场、范围、排序、分页 | 全市场专业选股 |
| GET | `/api/quant/stocks/{symbol}` | 六位A股代码 | 行情、均线、财务和风险统计 |
| GET | `/api/quant/news?symbols=...` | 可选股票代码列表 | 真实财经资讯和精确股票关联 |

回测主要参数：`initial_cash`、`days`、`holdings`、`min_score`、`min_confidence`、`max_per_industry`、`commission_rate`、`stamp_tax_rate`。选股接口的范围条件以JSON传入，并限制分页大小。

## Edge Functions

| Function | 调用方 | 用途 | 关键安全边界 |
| --- | --- | --- | --- |
| `app-events` | Android/App客户端 | 批量写入埋点事件 | 服务端校验事件结构和请求 |
| `financial-news` | 资讯页 | 云端获取真实财经资讯并关联股票 | 不向浏览器暴露上游凭据 |
| `deepseek-chat` | 资讯和投研页 | 普通问答、证据约束研究简报 | 验证Session、所有者和每日配额 |

## 量化与投研表（13张）

| 表 | 内容 | 访问模型 |
| --- | --- | --- |
| `quant_market_snapshots` | 每日市场宽度、风险、模型和来源 | 公开只读，服务端写 |
| `quant_latest_scores` | 每只股票最新评分与详情 | 公开只读，服务端覆盖 |
| `quant_daily_scores` | 历史每日评分 | 登录读取，服务端写 |
| `quant_daily_recommendations` | 每日Top 30及排名变化 | 公开只读，服务端写 |
| `quant_watchlist` | 用户自选 | 本人读写 |
| `quant_holdings` | 用户持仓 | 本人读写 |
| `quant_alert_rules` | 用户预警规则 | 本人读写 |
| `quant_signal_events` | 市场和个股信号 | 登录读取，服务端写 |
| `quant_user_alerts` | 个人预警收件箱 | 本人读写 |
| `quant_saved_news` | 收藏的真实新闻 | 本人读写 |
| `quant_saved_screens` | 保存的选股策略 | 本人读写 |
| `quant_trade_journal` | 手工交易与复盘记录 | 本人读写 |
| `quant_research_notes` | 个股投资逻辑和复查计划 | 本人读写 |

## 其他业务表（8张）

| 表 | 内容 |
| --- | --- |
| `ai_daily_usage` | AI每日原子配额 |
| `blog_posts` | 博客文章 |
| `members` | 会员档案与余额 |
| `member_transactions` | 充值、消费和冲正流水 |
| `member_transaction_items` | 消费订单明细 |
| `membership_products` | 菜品、产品和售价 |
| `private_library_documents` | 私人资料结构化内容 |
| `app_telemetry_events` | App启动、页面、点击和性能事件 |

所有表结构以 `supabase/migrations` 为准。迁移文件存在不代表对应线上项目已经部署，遇到 `PGRST205` 或schema cache错误应先核对迁移状态。

## 数据库函数（7个）

- `consume_ai_daily_quota`：按北京时间原子消耗AI额度。
- `create_member`：创建会员。
- `apply_member_transaction`：原子应用充值或消费。
- `reverse_member_transaction`：冲正已有流水。
- `ensure_default_membership_products`：初始化默认商品。
- `apply_member_order`：应用带明细的会员订单。
- `set_quant_saved_screen_updated_at`：维护选股方案更新时间。

## 存储边界

| 位置 | 保存内容 | 是否可重建 |
| --- | --- | --- |
| `quant-service/data/raw/history/*.parquet` | 每股历史行情 | 可重新下载，但耗时且依赖上游 |
| `quant-service/data/quant.duckdb` | 日线索引、每日评分、回测输入 | 可由原始数据和流水线重建 |
| `latest-dashboard.json` | 网站完整盘后快照 | 可由流水线重建 |
| Supabase Postgres | 公开快照、用户状态、会员和业务数据 | 业务主数据，不应随意删除 |
| Supabase Storage | gzip个股图表分片 | 可由本地数据重新发布 |
| 浏览器 `localStorage` | 未登录持仓、交易日记、工具数据等 | 仅当前设备，清理浏览器会丢失 |

## 数据时效与真实性

- 盘后评分日期、财报报告期、新闻抓取时间是不同概念，页面应分别展示。
- 免费行情和资讯可能延迟、缺失或因上游接口变化中断。
- 精确投资决策前应复核交易所公告、公司财报和券商行情。
- 项目不会用演示数据、当前评分倒推历史或模糊新闻匹配冒充正式证据。

## 模拟账户快照契约（2026-09-07）

`GET /api/quant/dashboard` 增加可选字段 `paperPortfolio`，没有修改现有接口路径。浏览器只读取，不新增触发模拟交易的GET接口。

| 字段 | 含义 |
| --- | --- |
| `status` | `ready` 已处理、`paused` 缺必要数据或运行失败、`unavailable` 非正式数据 |
| `message` | 暂停／不可用原因，可空 |
| `strategyVersion` | 当前 `daily-top5-v2`，与评分模型版本分开 |
| `startedAt` / `asOfDate` | 历史模拟起点／最后成功处理日期，不是当前页面时间 |
| `initialCash` / `cash` / `value` / `totalReturn` | 初始资金、现金、盘后资产和累计收益小数；未生成的指标可缺省 |
| `positions` | code、name、shares、entryPrice、entryDate、price（最后成功日收盘价） |
| `operations` | date、signalDate、code、name、action、price、shares、fee、slippage、reason、modelVersion、strategyVersion |

本机内部 `pendingSignal` 仅用于恢复，发布时移除。Supabase 使用已有 `quant_market_snapshots.validation.paperPortfolio` JSON 子字段，前端恢复为顶层字段；历史快照缺字段时不生成前端替代数据。本次无需新云端迁移，但日记同步仍依赖既有 `client_record_id` 迁移。

## 本机个人数据契约

缓存键为 `quant-holdings-v2:user:<id>`、`quant-journal-v2:user:<id>`；游客使用 `:guest`。待上传记录带 `pending`，待删除记录同时带 `deleted`，后者不参与页面列表或统计。仅云端确认成功才清除这些状态。

日记始终保留稳定 `client_record_id`，云端按 `(user_id, client_record_id)` upsert；旧版服务器 ID 和客户端 ID 均用于读取合并匹配。持仓按 `(user_id, symbol)` upsert。所有写入明确关联捕获的用户，响应仅在请求作用域仍有效时应用。

`quant-holdings`、`quant-trade-journal-v1` 原始缓存保留；有 user_id 的记录只迁入对应账号，无法确定归属的记录通过页面选择导入并记录导入标记。旧 `quant-paper-value-v1` 只读展示，不迁入服务端账户。
