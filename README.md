# Zhang Space

Zhang Space 是一个基于 Vue 3 的个人数字空间，集合个人博客、真实财经资讯、A股量化投研、会员管理、家庭记账、Android App 数据观测、效率工具和私人资料库。

项目中的量化功能只用于研究和决策辅助，不连接券商、不自动交易，也不构成投资建议。

## 技术栈

- 前端：Vue 3、Vue Router、Vite、Supabase JavaScript SDK
- 本地量化服务：FastAPI、Pandas、DuckDB、Parquet
- 云端服务：Supabase Auth、Postgres、RLS、Storage、Edge Functions
- 外部能力：财经数据源、DeepSeek API

## 功能概览

- 个人首页、博客和下载入口
- 实时财经资讯、股票精确关联、新闻收藏和AI问答
- A股投研驾驶舱、Top 30、专业选股、个股分析和持仓管理
- 组合风险、按账号隔离的交易复盘与持仓缓存、研究笔记、预警中心和无未来数据回测
- 盘后流水线驱动的模型模拟账户，支持逐日补处理和断点恢复
- 烤鸭店会员档案、充值消费、订单和菜品管理
- Android App 埋点、性能与事件观测
- 家庭记账、效率工具和所有者私人资料库

完整页面说明见 [页面与功能手册](docs/PAGES_AND_FEATURES.md)。

## 快速启动

环境要求：Node.js `^20.19.0` 或 `>=22.12.0`，以及 Python 3.11 或以上版本（加入 PATH）。Windows 和 macOS 使用相同命令，无需安装 sh、Bash 或手动激活 Python 环境。首次安装：

```sh
npm install
npm run dev
```

`npm run dev` 会同时启动网站（通常为 `http://127.0.0.1:5173`）和量化 API（`http://127.0.0.1:8000`）。只调试前端可使用 `npm run dev:web`，但量化详情、选股、回测等功能需要自行启动 `npm run quant:server`。

启动命令自动识别系统：Windows 使用 `quant-service/.venv/Scripts/python.exe`，macOS 使用 `quant-service/.venv/bin/python`。虚拟环境不存在时自动创建并安装 `requirements.txt`（需要联网）；已有环境直接复用。不要在两种系统之间复制 `.venv` 或 `node_modules`，应在各自电脑上安装。如果已有环境缺少依赖，使用该系统虚拟环境中的 Python 执行 `-m pip install -r quant-service/requirements.txt`。

`npm run dev` 自动复用健康的量化 API；8000 端口被其他服务占用时自动选择空闲端口并配置前端代理。退出时关闭本次启动的服务。可通过环境变量 `QUANT_API_PORT` 指定首选端口。量化命令会读取 `quant-service/.env`，已有系统环境变量优先。

首次生成真实量化快照：

```sh
npm run quant:sync
```

后端或正式快照不可用时，量化页会明确显示演示模式；演示数据不可用于投资决策。

## 常用命令

| 命令 | 用途 |
| --- | --- |
| `npm run dev` | 同时启动网站和量化API |
| `npm run dev:web` | 只启动Vite前端 |
| `npm run quant:server` | 只启动FastAPI量化服务 |
| `npm run quant:sync` | 增量同步行情、评分、生成信号并发布Supabase |
| `npm run quant:db:init` | 初始化或检查本地DuckDB |
| `npm run quant:deepseek:configure` | 配置DeepSeek服务端密钥 |
| `npm run build` | 生成前端生产构建 |
| `npm run test` | 运行前端单元测试 |
| `npm run test:python` | 从仓库根目录运行量化服务测试 |
| `npm run test:all` | 依次运行前端测试、Python测试和生产构建 |
| `npm run format:check` | 检查本轮维护模块的统一代码格式 |
| `npm run format` | 格式化本轮维护模块 |
| `npm run preview` | 本地预览生产构建 |

## 文档导航

- [页面与功能手册](docs/PAGES_AND_FEATURES.md)：每个页面有什么功能、谁能访问、数据从哪里来
- [系统架构](docs/ARCHITECTURE.md)：前后端、Supabase和量化流水线如何协作
- [数据与接口](docs/DATA_AND_APIS.md)：接口、数据表、RPC和存储边界
- [运行维护](docs/OPERATIONS.md)：安装、启动、同步、部署和故障排查
- [后续路线图](docs/ROADMAP.md)：值得继续发展的功能与实施顺序
- [项目结构审计与质量优化说明](docs/PROJECT_AUDIT_AND_OPTIMIZATION.md)：本轮问题、修改、部署和验收记录
- [项目历史快照](PROJECT_GUIDE.md)：2026-08-08容量和线上状态记录
- [Android埋点说明](docs/APP_TELEMETRY.md)
- [阿里云部署说明](docs/ALIYUN_DEPLOYMENT.md)
- [Supabase设置说明](SUPABASE_SETUP.md)
- [量化服务说明](quant-service/README.md)

## 数据与安全原则

- 浏览器只使用Supabase公开客户端密钥，不保存Service Role Key或第三方API密钥。
- 用户持仓、自选、交易日记、研究笔记等数据由RLS限制为本人访问。
- 历史行情和全市场分析保存在本地DuckDB/Parquet；Supabase保存网站需要的公开快照和用户状态。
- 回测只使用当日已经保存的评分，并最早在下一交易日模拟成交；短样本结果不会年化。
- 执行数据库迁移前先阅读 [运行维护](docs/OPERATIONS.md)，不要把真实密钥提交到Git。

## 2026-09-07 优化说明

首页保留直接加载，其余页面按路由懒加载。量化页的个人同步、筛选和模拟账户展示已经拆分；认证辅助函数不再依赖路由模块。

持仓和交易日记使用用户 ID 分区缓存。旧数据有明确归属时迁入对应分区，游客和归属不明的记录需在页面展开导入区域并手动选择。同步失败会保留待同步记录，支持重试；原始旧缓存不删除。

模型模拟账户由盘后流水线生成，打开网页不会触发交易。旧浏览器模拟记录只作为历史查看。发布使用现有快照 JSON 字段，无需新增云端表；首次运行和数据缺口处理见 [运行维护](docs/OPERATIONS.md)。本轮未部署线上服务。
