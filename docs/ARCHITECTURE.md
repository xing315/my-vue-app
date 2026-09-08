# 系统架构

## 组件职责

| 层 | 技术 | 主要职责 |
| --- | --- | --- |
| 浏览器 | Vue 3、Vue Router、Vite | 页面、交互、本机缓存、Supabase客户端查询 |
| 本地量化API | FastAPI | 看板、选股、个股详情、新闻和回测 |
| 本地分析存储 | DuckDB、Parquet、JSON | 全市场历史行情、每日评分、回测输入和正式快照 |
| 云端业务层 | Supabase Postgres、Auth、RLS | 用户数据、公开评分、会员、博客、资料和遥测 |
| 云端函数 | Supabase Edge Functions | 新闻代理、DeepSeek调用、App埋点写入 |
| 对象存储 | Supabase Storage | gzip个股图表分片等大对象 |

## 页面请求链路

```mermaid
flowchart LR
  Browser["Vue浏览器页面"] --> LocalAPI["FastAPI 127.0.0.1:8000"]
  Browser --> Supabase["Supabase Auth/Postgres"]
  Browser --> Edge["Edge Functions"]
  LocalAPI --> DuckDB["DuckDB"]
  LocalAPI --> Parquet["Parquet历史行情"]
  LocalAPI --> Snapshot["latest-dashboard.json"]
  Browser --> Storage["Storage图表分片"]
  Edge --> External["财经源 / DeepSeek"]
  Edge --> Supabase
```

量化看板先请求本地API；本地服务不可用时读取Supabase公开快照。个股详情还可尝试Storage图表分片。所有正式来源均失败时才显示带 `DEMO` 标记的演示快照。

## 每日量化流水线

```mermaid
flowchart TD
  Sync["npm run quant:sync"] --> Quote["获取全市场盘后行情"]
  Quote --> History["增量更新每股Parquet"]
  History --> Features["计算财务、估值、趋势、风险特征"]
  Features --> Score["生成评分和排除原因"]
  Score --> Local["写入DuckDB和JSON快照"]
  Local --> Rank["生成Top 30与排名变化"]
  Rank --> Signals["生成评分/均线/风险信号"]
  Signals --> Gate["数据完整性安全门"]
  Gate --> Paper["正式评分落库后推进模拟账户"]
  Paper --> Publish["发布Supabase和Storage"]
```

同步命令要求发布成功；如果配置要求云端发布而发布失败，命令返回失败，不会只更新本地后伪装完成。

## 认证、权限和个人数据

```mermaid
flowchart LR
  User["用户登录"] --> Auth["Supabase Auth Session"]
  Auth --> Client["Vue Supabase Client"]
  Client --> RLS["Postgres RLS"]
  RLS --> Own["自选/持仓/日记/笔记/会员数据"]
  Owner["所有者账号"] --> Private["私人资料库和专属AI"]
  Service["服务端Service Role"] --> Publish["市场快照/信号发布"]
```

前端只使用公开客户端密钥。Service Role Key、DeepSeek Key等只能存在本地服务环境或Supabase Secrets。页面隐藏仅改善体验，真正的数据隔离必须由RLS和服务端身份验证完成。

## 核心功能实现原则

### 量化评分与Top 30

评分综合财务质量、成长、估值、趋势、风险和流动性。硬性风险先触发排除，再在合格股票中生成排名。页面同时展示结论和反证，避免只输出一个无法解释的数字。

### 预警

用户规则存储在 `quant_alert_rules`。盘后流水线比较前后快照生成 `quant_signal_events`，再按用户自选和持仓扇出到 `quant_user_alerts`。浏览器只管理规则和已读状态。

### 持仓与组合风险

持仓由用户手工录入，不读取券商账户。组合占比和盈亏使用最新盘后价格计算。行业集中度和盈亏贡献是确定计算；组合波动与回撤是线性压力近似，因为当前没有完整协方差数据。

### 交易日记与研究笔记

交易日记与持仓使用按用户 ID 隔离的 `localStorage` 缓存，游客单独分区。仅同步当前账号的待同步记录；游客与归属不明的旧数据经页面选择后导入。账号切换会重建页面并使旧同步请求失效。研究笔记按用户和股票唯一保存到 `quant_research_notes`，记录逻辑、反证、买卖条件和复查日期。

### 回测

回测只读取历史已经落库的 `daily_scores`。T日信号最早在下一评分交易日开盘成交，并计入佣金和印花税。评分日不足200天时只展示短样本结果且不年化；这避免用今天的财务数据倒推过去。

### 数据降级

| 场景 | 行为 |
| --- | --- |
| 本地API可用 | 使用本地正式快照和详情 |
| 本地API不可用、Supabase已发布 | 使用云端公开快照/筛选 |
| 个股详情API不可用 | 尝试Storage分片或当日快照字段 |
| 个人表未部署 | 明确提示，并在支持的功能中使用本机保存 |
| 所有正式量化来源失败 | 显示醒目的演示模式 |
| 新闻源失败 | 显示不可用，不生成假新闻 |

## 主要设计取舍

- 已使用 Vue Router History 模式，首页直接加载，其余路由动态导入。量化子模块仍通过页内标签切换，股票详情支持独立 URL。
- 全市场历史数据留在本地，减少Supabase容量和查询压力；云端只发布网页需要的快照。
- 用户操作不连接券商，所有建议、模拟和日记都保持研究工具定位。

## 2026-09-07 模块边界

- `src/auth.js`：owner 判断和站内 redirect 校验，不引用页面或路由。
- `src/services/personalCache.js`：分区缓存、旧数据归属迁移、显式导入和请求作用域。
- `src/services/tradeJournal.js` 与 `src/research.js`：交易日记／持仓的云端同步；待同步删除以本机标记保留到云端确认。
- `src/services/quantPersonal.js`：量化页面个人状态协调；`quantScreen.js` 与 `screener.js`：筛选交互与请求降级。沿用 Options API，不增加状态框架。
- `src/components/PaperPortfolio.vue`：只读正式模拟账户及旧版本机历史；样式从量化主组件提取至 `src/assets/quant.css`，保持 scoped 行为。

## 模型模拟账户

`quant-service/app/paper_portfolio.py` 在正式评分入库后运行。它读取 live 历史评分、同版本正式排名和 Parquet 行情，按市场行情中的交易日推进，不以浏览器访问或下一次评分日期跳过中间交易日。缺失中间评分、排名或需要交易的行情时暂停，保留最后成功日期。

账户写入 `paper-portfolio-v2.json`：独占文件锁防止并发运行，逐日原子替换文件保存检查点。已处理日期不会重做，下一日使用检查点保存的上一日信号。首次运行从已有正式历史起点开始重放，属于历史模拟，不等于当时已实际运行。

初始资金10万元、最多五只。保留前20与风险/评分退出规则；新仓统一以开盘账户资产的20%为预算，包含费用后按100股取整。已有仓位不每日再平衡。佣金、印花税、滑点和可交易报价过滤沿用回测助手；成交日开盘前只能引用此前已知的成交额。停牌或缺必要价格时整日暂停，当前版本不模拟复杂公司行动。

看板返回顶层 `paperPortfolio`。云端复用 `quant_market_snapshots.validation` JSON 的 `paperPortfolio` 子字段，前端读取后提升到顶层，避免要求现有部署新增列。没有该字段的旧快照显示待生成。
