# 运行维护手册

## 首次安装

环境要求：Node.js `^20.19.0` 或 `>=22.12.0`，Python环境以及已配置的Supabase项目。

```sh
cd /Users/zhx/Documents/my-vue-app
npm install
npm run quant:db:init
npm run dev
```

首次拉取全市场数据并生成正式评分：

```sh
npm run quant:sync
```

全量初始化耗时较长，后续同步会增量补充缺失交易日。

## 启动方式

| 命令 | 网站 | 量化API | 适用场景 |
| --- | --- | --- | --- |
| `npm run dev` | 是 | 是 | 日常开发，推荐 |
| `npm run dev:web` | 是 | 否 | 只改静态前端 |
| `npm run quant:server` | 否 | 是 | 单独调试FastAPI |

`npm run dev` 会检查 `127.0.0.1:8000/health`。已有API时复用，没有时自动启动。退出Vite时会清理由脚本启动的API进程。

## 每日盘后流程

交易日收盘且上游完成更新后执行：

```sh
npm run quant:sync
```

流水线会获取行情、增量更新Parquet、计算特征和评分、写入DuckDB、生成Top 30及信号、通过安全门后发布Supabase与Storage。发布配置缺失或失败时命令以失败状态退出。

## Supabase迁移

推荐使用CLI按顺序应用迁移：

```sh
npx supabase@latest link --project-ref YOUR_PROJECT_REF
npx supabase@latest db push
```

新增的交易日记和研究笔记分别依赖：

- `202608220001_quant_trade_journal.sql`
- `202608220002_quant_research_notes.sql`
- `20260901083627_trusted_owner_and_rpc_hardening.sql`：可信 owner 角色、RPC 权限和日记幂等键

如果CLI因项目权限无法修改系统角色，改用Dashboard SQL Editor逐份执行尚未部署的迁移。每份执行后立即验证对应表，不要把所有迁移合并成一个大事务重复执行。

## Edge Functions部署

```sh
npx supabase@latest functions deploy app-events --project-ref YOUR_PROJECT_REF
npx supabase@latest functions deploy financial-news --project-ref YOUR_PROJECT_REF
npx supabase@latest functions deploy deepseek-chat --project-ref YOUR_PROJECT_REF
```

DeepSeek密钥、允许调用的所有者ID等通过Supabase Secrets配置。不要把真实值写入Markdown、Vue源码或Git提交。

## 构建与测试

```sh
npm run test:all
git diff --check
```

2026-09-01 本地基线为5项前端测试和26项Python测试。数量可能随新增测试变化，应以命令实际输出为准。

## 所有者角色

私人资料库与App观测使用 Supabase `app_metadata.role=owner`。角色只能通过Dashboard或可信服务端管理流程设置，不能写入用户可编辑的 `user_metadata`。修改角色后需要重新登录或刷新Session。

## 前端路由部署

项目使用Vue Router History模式。生产服务器必须将无法匹配的静态路径回退到`/index.html`，确保刷新`/quant/stocks/600036`等深链时仍由前端路由接管。

## 常见故障

### 点击回测没有明显变化

- 使用 `npm run dev`，不要只运行 `npm run dev:web`。
- 检查 `http://127.0.0.1:8000/health`。
- 点击后页面会滚动到参数面板下方的结果区，并在按钮附近显示运行状态。
- 评分日少于200天时显示短样本结果，不展示年化指标；少于2天时只显示数据不足。

### `ECONNREFUSED 127.0.0.1:8000`

FastAPI未运行。停止旧前端进程后执行 `npm run dev`，或另开终端执行 `npm run quant:server`。

### 页面显示 `DEMO`

本地和Supabase都没有可用正式快照。先运行 `npm run quant:sync` 并检查发布结果。演示数字不可用于投资决策。

### `Could not find the table ... in the schema cache`

对应迁移未部署或PostgREST schema cache尚未刷新。执行 `supabase db push`，确认表存在后刷新页面。

### 新闻为空

新闻上游可能暂时不可用。页面不会生成假新闻；检查本地API或 `financial-news` Edge Function日志和网络状态。

### AI问答失败

检查登录用户、所有者配置、每日配额、`DEEPSEEK_API_KEY` Secret和 `deepseek-chat`部署状态。密钥不能放在浏览器代码中。

### Supabase发布失败

检查本地发布环境是否配置Supabase URL和服务端角色密钥。不要把密钥输出到日志或提交到仓库。

## 上线前检查清单

- [ ] `npm run build`成功。
- [ ] Python测试全部通过。
- [ ] 所有迁移已按顺序部署并验证RLS。
- [ ] 三个Edge Functions已部署，Secrets已配置。
- [ ] `npm run quant:sync`成功并发布正式快照。
- [ ] 首页、登录、资讯、量化、会员和App观测主要路径可用。
- [ ] 未登录用户无法读取其他用户的持仓、日记、笔记或会员数据。
- [ ] 量化页没有在正式来源失败时隐藏 `DEMO` 标记。
- [ ] 文档和日志中没有真实密钥或敏感用户信息。

## 可安全重建与不可随意删除

可重建：`node_modules`、`dist`、Python虚拟环境和Python缓存。

不要随意删除：`quant-service/data/raw`、业务DuckDB、未备份的 `.env`、Supabase业务表和Storage对象。删除历史行情会触发耗时的全量重拉。
