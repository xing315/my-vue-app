# 数据与接口

> 统计日期：2026-08-22。当前源码包含6个FastAPI GET接口、3个Edge Functions、21张迁移声明业务表、7个数据库函数。

## FastAPI接口

开发基址为 `http://127.0.0.1:8000`，Vite把 `/api/quant/*` 代理到该服务。

| 方法 | 路径 | 主要输入 | 用途 |
| --- | --- | --- | --- |
| GET | `/health` | 无 | 服务健康检查 |
| GET | `/api/quant/dashboard` | 无 | 市场、评分、Top 30、信号和来源状态 |
| GET | `/api/quant/backtest` | 资金、天数、持股数、门槛、费用 | 无未来数据前向回测 |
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
