# my-vue-app 阿里云 ECS 部署与上线手册

> 适用项目：当前仓库 `my-vue-app`  
> 推荐系统：Alibaba Cloud Linux 3 或 Ubuntu 22.04/24.04 LTS（本文命令按 Ubuntu 编写）  
> 推荐架构：Nginx 托管 Vue 静态文件，并反向代理 `/api/quant/` 到本机 FastAPI 8000 端口；Supabase 继续作为云数据库、认证和 Edge Functions 平台。

## 1. 先理解本项目上线后由哪些部分组成

当前项目不只是一个 Vue 静态网站，完整功能由以下部分共同提供：

| 部分 | 当前项目位置 | 生产环境运行位置 | 作用 |
| --- | --- | --- | --- |
| Vue 3 + Vite 前端 | `src/` | ECS 的 Nginx | 页面、登录、量化看板等 |
| FastAPI 量化 API | `quant-service/app/` | ECS 的 systemd 服务 | `/api/quant/*` 接口 |
| 量化数据 | `quant-service/data/` | ECS 数据盘/系统盘 | Parquet、DuckDB、快照、日志 |
| Supabase | 云端项目 | Supabase | 用户认证、业务表、Edge Functions |
| 盘后同步任务 | `quant-service/run_pipeline.sh` | ECS 的 systemd timer | 每个交易日盘后获取数据、评分并发布 |
| DeepSeek 密钥 | Supabase Secret | Supabase Edge Function | 服务端调用 AI，绝不能写入前端 |

推荐请求链路：

```text
浏览器
  ├── https://example.com/              -> Nginx -> dist/ 静态文件
  ├── https://example.com/api/quant/... -> Nginx -> 127.0.0.1:8000
  └── Supabase Auth/DB/Edge Functions   -> Supabase 云端
```

不要把 8000 端口直接暴露到公网，也不要把 `SUPABASE_SERVICE_ROLE_KEY`、DeepSeek API Key 打进前端包。

---

## 2. 部署前需要准备

### 2.1 必备资源

- 一个已实名认证的阿里云账号。
- 一台有公网 IP 的 ECS。
- 一个域名，例如 `example.com`（也可先用公网 IP 验证）。
- 当前项目的 Git 仓库地址，或者能够通过 `scp`/`rsync` 上传项目。
- Supabase 项目的管理权限。
- DeepSeek API Key（如果需要 AI 问答）。

### 2.2 ECS 配置建议

这个项目首次下载全 A 股近 900 天数据，Python、Pandas、PyArrow、DuckDB 在生成数据时会消耗较多 CPU、内存和磁盘，不建议按普通静态网站的最低规格购买。

| 场景 | 建议配置 |
| --- | --- |
| 只部署 Vue 前端，不在 ECS 跑量化流水线 | 2 核 2 GB、40 GB ESSD |
| 完整部署，低频个人使用 | **至少 2 核 4 GB，建议 4 核 8 GB，100 GB ESSD** |
| 后续数据持续增长或多人使用 | 4 核 8 GB 以上，单独挂载数据盘并做快照 |

建议选择：

- 地域：中国内地用户优先选离主要用户较近的地域；若选中国内地地域，对外网站必须先完成 ICP 备案。
- 实例规格：通用型或计算型 x86_64。x86_64 对 Python 数据分析依赖兼容性更稳妥。
- 镜像：Ubuntu 22.04/24.04 64 位。
- 公网带宽：早期可选择按使用流量，峰值 3～5 Mbps；静态资源较多时可进一步使用 CDN。
- 登录凭证：优先使用 SSH 密钥对，不建议只使用弱密码。
- 云盘：ESSD，建议开启自动快照策略。

---

## 3. 阿里云控制台：购买并初始化 ECS

控制台菜单名称可能随版本略有变化，可直接用顶部搜索框搜索产品名称。

### 3.1 创建 ECS 实例

1. 登录 [阿里云控制台](https://home.console.aliyun.com/)。
2. 搜索并进入“云服务器 ECS”。
3. 进入“实例与镜像 → 实例”，点击“创建实例”。
4. 选择付费类型：
   - 长期稳定运行可选包年包月。
   - 试运行可选按量付费，但要设置费用预警，避免忘记释放实例。
5. 选择地域和可用区。域名需要在阿里云备案时，应选择中国内地地域，并确认所购实例满足备案条件。
6. 选择前述建议规格、Ubuntu 22.04/24.04 64 位镜像和 ESSD 云盘。
7. 网络选择默认 VPC 和交换机即可；勾选分配公网 IPv4 地址。
8. 登录凭证选择“密钥对”：
   - 没有密钥对时，在 ECS 控制台创建一个。
   - 下载 `.pem` 私钥后妥善保管；阿里云通常不会再次提供私钥下载。
9. 安全组先创建下列规则，详细设置见下一节。
10. 设置实例名称，例如 `my-vue-app-prod`，确认订单并创建。
11. 在实例列表中记录：地域、实例 ID、公网 IP、私网 IP。

### 3.2 配置安全组

进入“ECS → 实例”，点击目标实例，再进入“安全组”或点击已关联安全组的“配置规则”。添加**入方向**规则：

| 用途 | 协议 | 端口 | 来源 | 说明 |
| --- | --- | --- | --- | --- |
| SSH | TCP | 22 | `你的公网IP/32` | 仅管理员 IP；不要长期开放 `0.0.0.0/0` |
| HTTP | TCP | 80 | `0.0.0.0/0` | 域名校验及 HTTP 跳转 |
| HTTPS | TCP | 443 | `0.0.0.0/0` | 正式网站入口 |

如果需要 IPv6，再为 80/443 添加 `::/0`。不要为公网添加 8000、5432、3306、6379 等规则。本项目的 FastAPI 只由 Nginx 在本机访问。

家里公网 IP 经常变化时，可以临时修改 22 端口来源，或使用阿里云 Workbench/会话管理连接实例。不要为了方便长期把 SSH 对全网开放。

### 3.3 可选：设置自动快照和费用预警

1. 在“云服务器 ECS → 存储与快照 → 快照”创建自动快照策略。
2. 建议每天保留 7 天、每周保留 4 周，再把策略关联到系统盘/数据盘。
3. 在“费用与成本”中设置余额和预算预警。

---

## 4. 域名、备案与 DNS

### 4.1 是否需要 ICP 备案

- ECS 位于中国内地：网站对外提供服务前必须完成 ICP 备案，即使使用 HTTPS 也不例外。
- ECS 位于中国香港或其他境外地域：通常无需中国内地 ICP 备案，但访问延迟、线路和当地合规要求需要自行评估。
- 已在其他服务商备案、现在迁入阿里云中国内地：通常需要办理“接入备案”。

中国内地网站的建议顺序是：购买符合条件的服务器和域名 → ICP 备案 → 解析域名 → 正式开放网站。备案审核时间以管局实际结果为准，应为上线计划预留时间。

### 4.2 阿里云控制台办理 ICP 备案

1. 确保域名已完成实名认证，域名持有人信息与备案主体符合当地管局要求。
2. 登录 [阿里云 ICP 备案系统](https://beian.aliyun.com/)。
3. 点击“开始备案”，选择网站服务。
4. 填写主体信息：个人或企业、证件、通信地址、负责人和联系方式。
5. 填写网站信息：域名、网站名称、网站内容、负责人等。
6. 选择本次购买并符合条件的 ECS 作为接入资源。
7. 按提示上传资料并完成人脸/真实性核验。
8. 等待阿里云初审；收到工信部短信后，必须在规定时间内完成短信核验。
9. 等待所在省通信管理局审核。
10. 备案成功后，把 ICP 备案号放在网站首页底部，并链接到 `https://beian.miit.gov.cn/`。
11. 网站正式开通后，按现行要求及时办理公安联网备案，并在网页底部展示公安备案信息。

网站若包含证券资讯、荐股、交易建议等内容，需另外确认其业务边界、免责声明和是否涉及许可/前置审批。当前项目的“只读研究、非投资建议、不连接券商”提示应保留，但提示本身不能替代法律合规审查。

### 4.3 添加 DNS 解析

备案完成并准备上线后：

1. 进入“云解析 DNS → 公网权威解析”。
2. 找到域名并点击“解析设置”。
3. 添加根域名 A 记录：
   - 记录类型：`A`
   - 主机记录：`@`
   - 记录值：ECS 公网 IPv4
   - TTL：默认即可
4. 添加 `www` A 记录：
   - 记录类型：`A`
   - 主机记录：`www`
   - 记录值：ECS 公网 IPv4
5. 等待解析生效，并在本地验证：

```bash
dig +short example.com
dig +short www.example.com
```

输出应包含 ECS 公网 IP。域名在其他注册商管理时，应在实际 DNS 服务商处添加记录，或把 DNS 服务器改为阿里云提供的 NS。

---

## 5. 第一次连接服务器并加固基础环境

### 5.1 从本地连接 ECS

macOS/Linux：

```bash
chmod 600 ~/Downloads/your-ecs-key.pem
ssh -i ~/Downloads/your-ecs-key.pem root@ECS_PUBLIC_IP
```

有些 Ubuntu 镜像默认用户可能是 `ubuntu`：

```bash
ssh -i ~/Downloads/your-ecs-key.pem ubuntu@ECS_PUBLIC_IP
```

也可在 ECS 实例页点击“远程连接”，使用 Workbench 登录。

### 5.2 更新系统并安装基础软件

```bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y nginx git curl ca-certificates build-essential \
  python3 python3-venv python3-pip rsync ufw
```

确认版本：

```bash
nginx -v
python3 --version
git --version
```

### 5.3 创建专用部署用户

如果当前以 root 登录：

```bash
sudo adduser deploy
sudo usermod -aG sudo deploy
sudo install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
```

把你的 SSH 公钥写入 `/home/deploy/.ssh/authorized_keys`，验证新用户能够登录后再考虑禁用 root 密码登录。不要在尚未验证新登录方式前关闭当前 SSH 会话。

### 5.4 配置服务器防火墙

阿里云安全组和服务器防火墙是两层控制，两处都需正确配置：

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
sudo ufw status verbose
```

如果 SSH 改用了自定义端口，应先放行新端口再启用 UFW，避免把自己锁在服务器外。

---

## 6. 安装 Node.js 22

项目 `package.json` 要求 Node.js `^20.19.0 || >=22.12.0`。推荐安装当前受支持的 Node.js 22 LTS，并确认小版本满足要求。

以下使用 `nvm`，以 `deploy` 用户执行：

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
source ~/.bashrc
nvm install 22
nvm alias default 22
node -v
npm -v
```

如果服务器无法访问 GitHub，可改用 NodeSource、阿里云镜像源或在本地构建后上传 `dist/`。无论使用哪种方式，都应确保 `node -v` 不低于项目要求。

---

## 7. 上传项目代码

推荐服务器目录：

```text
/opt/my-vue-app/
├── current/                    # 当前代码
├── releases/                   # 可选：历史发布版本
└── shared/                     # 可选：持久化配置和数据
```

为了让第一次部署简单可靠，本文先使用 `/opt/my-vue-app/current`。

### 7.1 方案 A：从 Git 仓库拉取（推荐）

```bash
sudo mkdir -p /opt/my-vue-app
sudo chown -R deploy:deploy /opt/my-vue-app
git clone YOUR_GIT_REPOSITORY_URL /opt/my-vue-app/current
cd /opt/my-vue-app/current
```

私有仓库建议给服务器配置只读 Deploy Key，不要把个人 Git 密码写在命令或文件里。

### 7.2 方案 B：从本机上传

在本机项目根目录执行：

```bash
rsync -avz --delete \
  --exclude '.git' \
  --exclude 'node_modules' \
  --exclude 'dist' \
  --exclude '.env' \
  --exclude 'quant-service/.env' \
  --exclude 'quant-service/.venv' \
  --exclude 'quant-service/data' \
  -e 'ssh -i ~/Downloads/your-ecs-key.pem' \
  ./ deploy@ECS_PUBLIC_IP:/opt/my-vue-app/current/
```

`--delete` 会删除服务器目标目录中本地已不存在的文件，只应对明确的代码目录使用。首次执行前可添加 `--dry-run` 查看变化。量化数据、密钥和运行时文件必须排除，否则可能误删或泄露。

---

## 8. 安装依赖并打包 Vue 前端

在服务器执行：

```bash
cd /opt/my-vue-app/current
npm ci
npm run build
ls -lah dist
```

`npm ci` 会严格按照 `package-lock.json` 安装，适合生产构建。构建成功后，Vite 输出在 `dist/`。

建议每次上线前在本机也验证：

```bash
npm ci
npm run build
```

注意：`src/supabase.js` 中的 Supabase URL 和 publishable/anon key 会进入浏览器包。这类公钥设计上允许客户端使用，但安全依赖数据库 RLS 策略；`service_role`/secret key 绝不能出现在 `src/`、`dist/` 或 Git 仓库中。

---

## 9. 部署 FastAPI 量化服务

### 9.1 创建 Python 虚拟环境并安装依赖

```bash
cd /opt/my-vue-app/current/quant-service
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

安装过程包含 Pandas、PyArrow、DuckDB、AKShare 等包，耗时和磁盘占用会明显高于普通 API。

### 9.2 创建服务端环境变量文件

复制模板并限制权限：

```bash
cd /opt/my-vue-app/current/quant-service
cp .env.example .env
chmod 600 .env
nano .env
```

内容示例：

```dotenv
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY=YOUR_SUPABASE_SERVER_SECRET_KEY
QUANT_CORS_ORIGINS=https://example.com,https://www.example.com
QUANT_DATA_ROOT=/opt/my-vue-app/current/quant-service/data
```

说明：

- `SUPABASE_SERVICE_ROLE_KEY` 只放在服务器 `.env`，不要提交 Git。
- 由于网页 API 通过同域名 Nginx 转发，正常情况下不会触发跨域；仍建议把允许域名明确列出。
- 当前 `run_server.sh` 不会自动读取 `.env`，所以下面的 systemd 单元用 `EnvironmentFile` 加载变量。

### 9.3 首次生成量化数据

先用少量数据检查环境：

```bash
cd /opt/my-vue-app/current/quant-service
./run_pipeline.sh --limit 50 --min-coverage 0.7
```

再执行正式全量同步：

```bash
cd /opt/my-vue-app/current
npm run quant:sync
```

注意：

- 首次需要下载全 A 股近 900 天日线，可能持续很久，并依赖外部行情源网络状态。
- 限量快照只能验证流程，不能代表全市场筛选结果。
- `npm run quant:sync` 要求发布到 Supabase 成功；缺少服务端密钥或发布失败时会返回失败，这是预期的安全设计。
- 生成后检查：

```bash
ls -lh /opt/my-vue-app/current/quant-service/data/latest-dashboard.json
```

### 9.4 创建 systemd 服务

```bash
sudo nano /etc/systemd/system/my-vue-quant.service
```

写入：

```ini
[Unit]
Description=my-vue-app Quant FastAPI Service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=deploy
Group=deploy
WorkingDirectory=/opt/my-vue-app/current/quant-service
EnvironmentFile=/opt/my-vue-app/current/quant-service/.env
Environment=QUANT_API_PORT=8000
ExecStart=/opt/my-vue-app/current/quant-service/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=on-failure
RestartSec=5
TimeoutStopSec=30
PrivateTmp=true
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

当前 API 会读取和更新本地数据，初期建议只启 1 个 worker，避免不必要的内存占用以及进程间状态问题。

启动并设置开机自启：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now my-vue-quant
sudo systemctl status my-vue-quant --no-pager
curl http://127.0.0.1:8000/health
```

期望健康检查返回类似：

```json
{"status":"ok","time":"..."}
```

查看日志：

```bash
sudo journalctl -u my-vue-quant -n 100 --no-pager
sudo journalctl -u my-vue-quant -f
```

---

## 10. 配置 Nginx

### 10.1 创建站点配置

```bash
sudo nano /etc/nginx/sites-available/my-vue-app
```

在申请 HTTPS 证书前，可先使用下面的 HTTP 配置。把 `example.com` 替换为真实域名：

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name example.com www.example.com;

    root /opt/my-vue-app/current/dist;
    index index.html;

    # Vite 构建产物中的带 hash 静态资源可长期缓存
    location /assets/ {
        try_files $uri =404;
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    # 量化 API 只通过本机反向代理访问
    location /api/quant/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 10s;
        proxy_read_timeout 120s;
    }

    # SPA 路由兜底。当前项目主要使用 History API 状态管理，保留此项便于未来加路由。
    location / {
        try_files $uri $uri/ /index.html;
    }

    location = /index.html {
        add_header Cache-Control "no-cache";
    }

    # 不允许下载隐藏文件和服务端环境文件
    location ~ /\. {
        deny all;
    }

    client_max_body_size 10m;
}
```

`proxy_pass http://127.0.0.1:8000;` 结尾不额外添加路径，这样 `/api/quant/dashboard` 会原样传给 FastAPI。

### 10.2 启用站点并检查

```bash
sudo ln -s /etc/nginx/sites-available/my-vue-app /etc/nginx/sites-enabled/my-vue-app
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx
sudo systemctl enable nginx
```

服务器内检查：

```bash
curl -I http://127.0.0.1/
curl http://127.0.0.1/api/quant/dashboard
```

本机浏览器检查：

```text
http://example.com/
http://example.com/api/quant/dashboard
```

如果域名尚未解析，可以先通过公网 IP 测试，但 Nginx 的 `server_name` 和 HTTPS 证书最终必须使用真实域名。

---

## 11. 配置 HTTPS

HTTPS 可选择 Let's Encrypt 自动续期，或使用阿里云数字证书管理服务。二选一即可。

### 11.1 方案 A：Let's Encrypt + Certbot（自动续期更简单）

前提：域名已解析到 ECS，安全组和 UFW 已放行 80/443，且中国内地站点已完成备案。

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d example.com -d www.example.com
```

按提示输入邮箱并选择将 HTTP 重定向到 HTTPS。完成后验证：

```bash
sudo nginx -t
sudo systemctl reload nginx
sudo certbot renew --dry-run
systemctl list-timers | grep certbot
```

浏览器访问 `https://example.com`，检查证书域名和有效期。

### 11.2 方案 B：阿里云 SSL 证书

1. 进入“数字证书管理服务（SSL 证书）”。
2. 购买/申请证书并完成域名所有权验证。
3. 证书签发后选择“Nginx”类型下载，通常包含 `.pem` 和 `.key`。
4. 把证书安全上传到服务器：

```bash
sudo mkdir -p /etc/nginx/ssl/example.com
sudo chmod 700 /etc/nginx/ssl/example.com
```

5. 将 `.pem` 和 `.key` 放入该目录，私钥建议权限 `600`。
6. 把 Nginx 配置改为：

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name example.com www.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name example.com www.example.com;

    ssl_certificate     /etc/nginx/ssl/example.com/example.com.pem;
    ssl_certificate_key /etc/nginx/ssl/example.com/example.com.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    root /opt/my-vue-app/current/dist;
    index index.html;

    location /assets/ {
        try_files $uri =404;
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    location /api/quant/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 10s;
        proxy_read_timeout 120s;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }

    location = /index.html {
        add_header Cache-Control "no-cache";
    }

    location ~ /\. {
        deny all;
    }
}
```

7. 检查并重载：

```bash
sudo nginx -t
sudo systemctl reload nginx
```

阿里云证书需要在到期前续签并替换文件；替换后执行 `nginx -t` 和 reload。可在证书控制台开启到期提醒。

---

## 12. 部署 Supabase 数据库和 Edge Functions

这部分通常在你的开发电脑执行，不需要在 ECS 保存 Supabase 管理员登录令牌。

### 12.1 安装并登录 Supabase CLI

按照 Supabase 官方 CLI 文档安装，然后在本机项目根目录执行：

```bash
supabase login
supabase link --project-ref YOUR_PROJECT_REF
```

### 12.2 推送数据库迁移

```bash
cd /path/to/my-vue-app
supabase db push
```

当前仓库的 `supabase/migrations/` 包含遥测、博客、会员、AI 配额、量化快照等表和策略。上线前确认所有迁移成功，并在 Supabase 控制台检查：

- Database → Tables：表是否存在。
- Authentication → Policies / Database → Policies：RLS 是否启用且策略正确。
- Authentication → URL Configuration：站点 URL 和允许的重定向 URL 是否包含生产域名，例如 `https://example.com`。

### 12.3 设置 Edge Function Secrets

```bash
supabase secrets set DEEPSEEK_API_KEY=YOUR_DEEPSEEK_API_KEY
supabase secrets set AI_ALLOWED_USER_ID=YOUR_SUPABASE_USER_UUID
```

`AI_ALLOWED_USER_ID` 应填写 Supabase 控制台 “Authentication → Users” 中的用户 UUID，不是邮箱。

### 12.4 部署 Edge Functions

```bash
supabase functions deploy financial-news
supabase functions deploy deepseek-chat
supabase functions deploy app-events
```

部署后在 Supabase 控制台查看 Functions 日志，并登录生产网站验证：

- 新闻获取是否正常。
- DeepSeek 问答是否只允许指定用户。
- 每日 AI 配额是否正确计数。
- 浏览器控制台是否存在 RLS、CORS 或重定向错误。

---

## 13. 配置交易日盘后自动同步

仓库里的 `install_launch_agent.sh` 是 macOS LaunchAgent，不适用于 Linux ECS。生产服务器应使用 systemd timer。

### 13.1 创建流水线 service

```bash
sudo nano /etc/systemd/system/my-vue-quant-sync.service
```

```ini
[Unit]
Description=my-vue-app Daily Quant Pipeline
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=deploy
Group=deploy
WorkingDirectory=/opt/my-vue-app/current/quant-service
EnvironmentFile=/opt/my-vue-app/current/quant-service/.env
Environment=QUANT_REQUIRE_SUPABASE_PUBLISH=1
ExecStart=/opt/my-vue-app/current/quant-service/run_pipeline.sh
Nice=10
IOSchedulingClass=best-effort
IOSchedulingPriority=6
TimeoutStartSec=infinity
```

### 13.2 创建 timer

```bash
sudo nano /etc/systemd/system/my-vue-quant-sync.timer
```

```ini
[Unit]
Description=Run my-vue-app quant pipeline at 16:45 Asia/Shanghai

[Timer]
OnCalendar=Mon..Fri *-*-* 16:45:00 Asia/Shanghai
Persistent=true
RandomizedDelaySec=120
Unit=my-vue-quant-sync.service

[Install]
WantedBy=timers.target
```

`Mon..Fri` 只能排除周末，不能识别中国法定节假日；流水线自身应能处理非交易日。`Persistent=true` 表示服务器在计划时间关机、之后开机时会补跑一次。

启用并检查：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now my-vue-quant-sync.timer
systemctl list-timers --all | grep my-vue-quant-sync
```

首次手动测试：

```bash
sudo systemctl start my-vue-quant-sync.service
sudo journalctl -u my-vue-quant-sync.service -n 200 --no-pager
```

查看当天执行结果：

```bash
systemctl status my-vue-quant-sync.service --no-pager
sudo journalctl -u my-vue-quant-sync.service --since today --no-pager
```

服务器时区建议确认，但 timer 已显式使用 `Asia/Shanghai`：

```bash
timedatectl
```

---

## 14. 正式上线前验收清单

### 14.1 服务端检查

```bash
sudo nginx -t
systemctl is-active nginx
systemctl is-active my-vue-quant
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1/api/quant/dashboard | head -c 500
ss -lntp
df -h
free -h
```

`ss -lntp` 应看到：

- Nginx 监听公网 `:80` 和 `:443`。
- Uvicorn 只监听 `127.0.0.1:8000`，不能是 `0.0.0.0:8000`。

### 14.2 外网检查

在自己的电脑执行：

```bash
curl -I http://example.com
curl -I https://example.com
curl -fsS https://example.com/api/quant/dashboard | head -c 500
```

确认：

- HTTP 自动跳转 HTTPS。
- HTTPS 证书有效且域名匹配。
- 首页、图片和 CSS/JS 正常加载。
- 刷新页面不出现 404。
- `/api/quant/dashboard` 返回真实数据或明确的 `unavailable`，而不是 Nginx 502。
- 注册、登录、退出、刷新后的会话保持正常。
- 新闻、AI 问答、会员、博客、私有库、量化筛选和回测逐项验证。
- 浏览器开发者工具 Network/Console 中没有 Mixed Content、CORS、401/403、404、500 错误。
- 手机网络也能访问，避免只验证本地 Wi-Fi。
- 页面底部已按要求展示 ICP 和公安备案信息。

### 14.3 上线当天观察

```bash
sudo journalctl -u nginx --since '1 hour ago' --no-pager
sudo journalctl -u my-vue-quant --since '1 hour ago' --no-pager
sudo tail -f /var/log/nginx/access.log /var/log/nginx/error.log
```

重点关注 5xx、API 超时、磁盘增长、内存不足和证书错误。

---

## 15. 后续每次发布的标准流程

以下假设服务器从 Git 拉取代码。先在本地完成测试并推送，再登录服务器：

```bash
ssh -i ~/Downloads/your-ecs-key.pem deploy@ECS_PUBLIC_IP
cd /opt/my-vue-app/current
git status
git fetch --prune
git pull --ff-only
npm ci
npm run build

cd quant-service
.venv/bin/pip install -r requirements.txt

sudo systemctl restart my-vue-quant
sudo nginx -t
sudo systemctl reload nginx

curl -fsS http://127.0.0.1:8000/health
curl -I https://example.com
```

如果本次包含 Supabase 迁移或函数变更，在本地同时执行：

```bash
supabase db push
supabase functions deploy financial-news
supabase functions deploy deepseek-chat
supabase functions deploy app-events
```

发布原则：

- 发布前执行 `git status`，确认服务器没有未提交的手工改动。
- `git pull --ff-only` 避免服务器上意外产生合并提交。
- 先构建成功，再重启后端。
- 数据库迁移应先评估向后兼容性；不要在没有备份时直接做不可逆删除。
- 不要每次发布删除 `quant-service/data/` 或覆盖 `.env`。

---

## 16. 更稳妥的版本化发布与回滚

直接覆盖 `current` 容易在构建期间短暂出现文件版本不一致。正式稳定运行后建议改为版本目录 + 符号链接：

```text
/opt/my-vue-app/
├── current -> /opt/my-vue-app/releases/20260811-213000
├── releases/
│   ├── 20260810-180000/
│   └── 20260811-213000/
└── shared/
    ├── quant.env
    └── quant-data/
```

每次发布流程：

1. 将新代码检出到新的时间戳目录。
2. 把 `shared/quant.env` 链接为新版本的 `quant-service/.env`。
3. 把 `shared/quant-data` 链接为新版本的 `quant-service/data`。
4. 在新目录完成 `npm ci && npm run build` 和 Python 依赖安装。
5. 先运行健康检查。
6. 原子切换 `current` 符号链接。
7. 重启 FastAPI、reload Nginx。
8. 验收成功后只保留最近 3～5 个版本。

回滚时把 `current` 指回上一个版本，再重启服务：

```bash
sudo ln -sfn /opt/my-vue-app/releases/PREVIOUS_RELEASE /opt/my-vue-app/current
sudo systemctl restart my-vue-quant
sudo nginx -t && sudo systemctl reload nginx
```

数据库迁移和数据格式变更不一定能随代码回滚，所以每次做破坏性迁移前必须先备份，并准备对应的向下迁移方案。

---

## 17. 备份策略

至少备份以下内容：

| 内容 | 建议方式 |
| --- | --- |
| Git 代码 | GitHub/GitLab/Gitee 远端仓库 |
| ECS 系统盘/数据盘 | 阿里云自动快照 |
| `quant-service/data/` | 数据盘快照；必要时同步到 OSS |
| `quant-service/.env` | 密码管理器中的加密备份，不能进入 Git |
| Supabase 数据库 | Supabase 项目备份/PITR（以所用套餐能力为准） |
| SSL 私钥 | 加密离线备份或使用可自动签发方案 |

定期做恢复演练，确认备份不仅“存在”，而且确实能够恢复。

---

## 18. 常见故障排查

### 18.1 域名无法访问

依次检查：

```bash
dig +short example.com
curl -I http://ECS_PUBLIC_IP
sudo ufw status
sudo systemctl status nginx --no-pager
sudo nginx -t
```

并确认阿里云安全组已放行 80/443、中国内地域名已备案、DNS A 记录指向当前公网 IP。

### 18.2 Nginx 返回 502 Bad Gateway

通常是 FastAPI 没启动或端口不一致：

```bash
sudo systemctl status my-vue-quant --no-pager
sudo journalctl -u my-vue-quant -n 200 --no-pager
curl http://127.0.0.1:8000/health
ss -lntp | grep 8000
```

### 18.3 首页正常，但量化页显示演示/不可用

检查快照和流水线日志：

```bash
ls -lh /opt/my-vue-app/current/quant-service/data/latest-dashboard.json
sudo journalctl -u my-vue-quant-sync.service -n 300 --no-pager
curl http://127.0.0.1:8000/api/quant/dashboard
```

如果没有快照，先运行正式的 `npm run quant:sync`。若同步失败，应保留失败状态并修复数据源或 Supabase 发布配置，不要把限量测试快照当成正式数据。

### 18.4 页面刷新后 404

确认 Nginx 的 `location /` 包含：

```nginx
try_files $uri $uri/ /index.html;
```

修改后执行：

```bash
sudo nginx -t && sudo systemctl reload nginx
```

### 18.5 Supabase 登录后跳转错误

进入 Supabase 控制台的 Authentication URL 配置，确认生产域名及 HTTPS 回调地址已加入允许列表；同时检查浏览器是否因 HTTP/HTTPS 混用阻止 Cookie 或重定向。

### 18.6 Edge Function 返回 401/403/500

检查：

- 用户是否已登录，JWT 是否有效。
- `AI_ALLOWED_USER_ID` 是否为正确 UUID。
- `DEEPSEEK_API_KEY` 是否设置并有效。
- 数据库迁移是否已执行、RLS/数据库函数是否存在。
- Supabase Functions 日志中的具体错误。

### 18.7 Python 安装失败或内存不足

```bash
free -h
df -h
dmesg -T | grep -i -E 'out of memory|killed process'
```

优先升级内存或规格。Swap 可以作为临时缓冲，但不能替代足够的物理内存；首次全量流水线尤其要观察内存、磁盘和运行时间。

### 18.8 HTTPS 证书异常

检查证书域名、有效期、Nginx 路径和 443 端口：

```bash
sudo nginx -t
sudo ss -lntp | grep 443
openssl s_client -connect example.com:443 -servername example.com </dev/null
```

阿里云证书更换后要 reload Nginx；Certbot 方案可运行 `sudo certbot renew --dry-run` 验证续期。

---

## 19. 监控和安全建议

- 阿里云云监控设置 CPU、内存、磁盘、带宽和实例不可用告警。
- 对 HTTPS、首页和 `/api/quant/dashboard` 设置可用性探测。
- 定期运行 `sudo apt update && sudo apt upgrade`，重大升级先做快照。
- 仅开放 22、80、443；22 仅允许可信 IP。
- 使用 SSH 密钥，关闭弱密码；禁止把 `.env`、私钥、service role key 上传到 Git。
- 检查 Supabase 所有公开表的 RLS。浏览器中的 publishable/anon key 不能绕过 RLS。
- Nginx 和 systemd 日志应设置轮转和磁盘告警。
- 定期检查 SSL 证书有效期、ECS 和域名续费日期。
- 若流量提升，可在 Nginx 前增加 CDN/WAF；使用中国内地 CDN 时需确认域名备案要求。
- 量化与证券内容上线前应进行适用的法律合规审查，并保留清晰的数据来源、更新时间、模型限制和非投资建议声明。

---

## 20. 只部署前端的简化方案

如果暂时不希望在 ECS 运行 Python 量化服务：

1. 仍按第 3～8 节购买 ECS、配置域名并执行 `npm run build`。
2. 只安装和配置 Nginx，不创建 `my-vue-quant.service`。
3. 删除 Nginx 中的 `/api/quant/` 反向代理配置。
4. Supabase 数据库和 Edge Functions 仍按第 12 节部署。
5. 量化页面会尝试使用 Supabase 的已发布快照；依赖本地 API 的实时新闻、个股详情或回测功能可能降级或不可用。

若要保留完整功能，仍推荐按本手册的完整方案部署 FastAPI 和盘后同步任务。

---

## 21. 一页式上线顺序

按下面顺序执行最不容易遗漏：

1. 购买 ECS、公网 IP、云盘，创建 SSH 密钥。
2. 安全组开放 80/443，22 只允许管理员 IP。
3. 中国内地服务器先完成 ICP 备案。
4. DNS 的 `@`、`www` A 记录指向 ECS 公网 IP。
5. 登录 ECS，安装 Nginx、Git、Node 22、Python 3 和 venv。
6. 上传/克隆代码，执行 `npm ci && npm run build`。
7. 创建 `quant-service/.env`，安装 Python 依赖，执行首次全量同步。
8. 创建并启动 FastAPI systemd 服务。
9. 配置 Nginx 静态站点和 `/api/quant/` 反向代理。
10. 申请并部署 HTTPS 证书，强制 HTTP 跳转 HTTPS。
11. 推送 Supabase 数据库迁移、Secrets 和 Edge Functions。
12. 配置盘后 systemd timer。
13. 完成全功能验收、备案号展示、监控、快照和告警。
14. 以后按“拉代码 → 安装依赖 → 构建 → 重启服务 → 健康检查”发布，并保留可回滚版本。

---

## 22. 相关官方资料

- [阿里云：使用安全组](https://help.aliyun.com/zh/ecs/user-guide/start-using-security-groups)
- [阿里云：个人网站备案快速入门](https://help.aliyun.com/zh/icp-filing/basic-icp-service/getting-started/quick-start-for-icp-filing-for-personal-websites)
- [阿里云：添加公网 DNS 解析记录](https://help.aliyun.com/zh/dns/pubz-add-parsing-record)
- [阿里云：在 Linux Nginx/Tengine 部署 SSL 证书](https://help.aliyun.com/en/ssl-certificate/install-ssl-certificates-on-nginx-servers-or-tengine-servers)
- [Vite：静态部署](https://vite.dev/guide/static-deploy.html)
- [Supabase CLI 文档](https://supabase.com/docs/guides/local-development/cli/getting-started)

> 阿里云控制台入口、备案规则、证书产品和云产品价格可能调整。实际操作时以控制台当前页面、备案主体所在省管局规则和阿里云最新官方文档为准。
