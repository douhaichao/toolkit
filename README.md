<div align="center">

# Toolkit · 内容创作工具箱

**把素材、脚本与创作记录放进同一件作品。**

Vue 3 · FastAPI · MySQL 8 · Node.js 24

[快速开始](#start)　·　[第一次使用](#first)　·　[功能地图](#map)　·　[服务配置](#configuration)　·　[构建与验收](#verify)　·　[排错](#faq)　·　[许可](#license)

</div>

从一条创作目标出发，为它命名、保存修改，再用同一账号找回。这个本地流程只用 Web 和 MySQL，无需模型、存储或支付凭据。想先看代码能否通过基础检查，只需 Node.js。

| 现在能做什么 | 还需要准备什么 |
| --- | --- |
| **离线检查**　核对配置、接口契约、数据库脚本和桌面端密钥边界 | 只需 Node.js 24。接口使用模拟请求，SQLite 实际在内存中运行 |
| **本地试用**　管理员登录、普通账号注册与登录、作品创建和编辑 | 先初始化空库和服务端。注册与 Web 作品入口默认关闭，下文分别开启 |
| **按需接入**　模型分析、媒体处理、存储和支付 | 自备授权、运行环境及服务端参数。平台代理、本地转写、百炼视频、语音合成、视频增强和主实例任务默认关闭 |
| **桌面界面**　开发服务、静态构建 | 仅含前端。无 Tauri 宿主、采集服务、原生安装包或移动端工程 |

> [!IMPORTANT]
> 首次启动会写入数据库。仅使用新建的隔离空库，先核对实例和账号。即使只在本机运行，也请把私有配置留在服务端。

<a id="start"></a>

## 快速开始

以下命令以 Windows PowerShell 为例。每个新终端都从仓库根目录开始。使用干净的终端，先确认没有继承其他环境的 `WXV_*` 配置，并为本机开发留出 8000、5173 端口。

### 1　先做一次离线检查

```powershell
node --version
node --disable-warning=ExperimentalWarning docs/scripts/verify.mjs
```

成功时可看到 `checks`、`sqlite`、`mockProviderCalls` 和 `pythonExecuted: false`。本次通过 341 项，SQLite 有 15 张表、16 个显式索引、6 个触发器和 10 条迁移记录。只看源码可以停在这里。

<a id="requirements"></a>

### 2　准备本地环境

> [!TIP]
> **Windows 安装路径**　先选简短、可写且未占用的新路径。目录过深时，安装 `alibabacloud-darabonba-number` 可能报 `WinError 206`。遇错请在新的短路径下按第 5 步重建虚拟环境并安装依赖，勿移动旧环境或覆盖已有目录。必要时仅在当前 PowerShell 进程内将 `TMP` 和 `TEMP` 指向新建的可写短目录，无需修改全局设置。

| 组件 | 实测版本 | 用途 |
| --- | --- | --- |
| Node.js / npm | 24.21.0 / 11.19.0 | 离线脚本和两端构建。建议统一使用 Node.js 24.15 以上的 24.x |
| Python | CPython 3.13.15，含 venv 和 pip | [API 依赖](toolkit-web/requirements.txt) 本次解析为 FastAPI 0.170.9、Uvicorn 0.58.0、SQLModel 0.0.44、SQLAlchemy 2.0.59、PyMySQL 1.2.4 |
| MySQL 服务端和客户端 | 8.0.46，utf8mb4 | Web 业务数据和默认会话。Redis 可选 |
| Vue / Vite | 3.5.39 / 5.4.21 | npm 按 [Web 锁文件](toolkit-web/web/package-lock.json) 与 [桌面锁文件](toolkit-desktop/package-lock.json) 安装，无需全局安装 Vite |

Python 依赖没有全量锁定。首次安装需要访问可信软件源，包含媒体处理 SDK。本地作品流程不需要安装浏览器、下载模型或启动第三方服务。

### 3　只在空库导入两份 SQL

请数据库管理员新建本机专用的 utf8mb4 空库和独立账号。把权限限制在该库内，本次使用了 `SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES`。从仓库根目录启动 MySQL 命令行客户端，以该账号选中目标库，使用 utf8mb4 连接。口令通过客户端提示输入。

```sql
SELECT DATABASE(), CURRENT_USER(), @@port, @@datadir, @@foreign_key_checks;
SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE();
```

确认库名非空，账号、端口与数据目录都属于新实例，外键检查为 1，表数为 0。任一项不符就停止。保持同一连接，按顺序逐行执行，出错即停。

```sql
SOURCE docs/scripts/01-mysql.sql
SOURCE docs/scripts/01b-public.sql
SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE();
SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE();
SELECT COUNT(*) FROM information_schema.table_constraints WHERE table_schema = DATABASE() AND constraint_type = 'FOREIGN KEY';
SELECT COUNT(*) FROM setting WHERE is_secret = 0 AND `key` = 'wb_default_chat_model';
```

[第一份脚本](docs/scripts/01-mysql.sql) 建表后全表为空。[第二份脚本](docs/scripts/01b-public.sql) 只写入一行非密的默认模型名。上面四个查询应依次返回 **116、1334、10、1**。不要重复导入。独立的 [SQLite 脚本](docs/scripts/02-engagement.sql) 已由离线检查执行，不要导入 MySQL。更多核对项见[数据库说明](docs/scripts/README.md)。

### 4　填写三个服务端参数

从根目录创建 [空值模板](toolkit-web/.env.example) 的私有副本。已有文件会报 `EEXIST`，请直接编辑已有副本。

```powershell
node -e "const f=require('node:fs');f.mkdirSync('toolkit-web/.private',{recursive:true,mode:448});f.copyFileSync('toolkit-web/.env.example','toolkit-web/.private/.env.dev',f.constants.COPYFILE_EXCL)"
```

限制 `toolkit-web/.private` 的访问权限，Windows 上检查 NTFS 权限继承。用本地编辑器打开 `toolkit-web/.private/.env.dev`，保留每行的变量名和等号，只在等号右侧填值。

| 变量 | 何时需要 | 如何填写 |
| --- | --- | --- |
| `WXV_DATABASE_URL` | 每次启动 | 使用上一步的专用账号。按顺序拼接 `mysql+pymysql://`、用户名、`:`、经 URL 百分号编码的口令、`@127.0.0.1:`、端口、`/`、库名和 `?charset=utf8mb4`。例如口令中的 `@` 编为 `%40` |
| `WXV_SECRET_KEY` | 每次启动 | 用密码管理器生成独立随机值，至少 32 个字符，建议 64 位随机十六进制。妥善备份，同一环境重启时保持不变 |
| `WXV_ADMIN_PASSWORD` | 创建初始管理员时 | 单独生成强口令，至少 8 个字符，建议 20 位以上。默认账号名取自 `WXV_ADMIN_USERNAME=admin` |

无需改动其他项。不要将凭据写在命令参数、前端环境、静态目录、镜像层或提交中。

<a id="run"></a>

### 5　启动 API 和 Web

**终端 A · API**　首次创建虚拟环境并安装依赖。以后启动时只需进入 `toolkit-web` 并执行最后两行。

```powershell
Set-Location toolkit-web
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
$env:WXV_ENV = 'dev'
.\.venv\Scripts\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

等到 Uvicorn 完成启动。服务会补齐必要结构、创建初始内容和管理员。看到非主实例跳过调度的提示属正常现象。

**终端 B · Web**　为本次试用显式显示“我的作品”。省略第二行可保留默认隐藏状态。此变量只控制前端入口，不改变 API 权限。

```powershell
npm.cmd --prefix toolkit-web/web ci --ignore-scripts --registry=https://registry.npmjs.org/ --replace-registry-host=always
$env:VITE_CREATION_PROJECTS = '1'
npm.cmd --prefix toolkit-web/web run dev -- --host 127.0.0.1 --strictPort
```

**终端 C · 连通性**　分别检查 API 和经 Vite 代理的公开配置，只输出状态码。两个请求都应返回 200。

```powershell
node -e "fetch('http://127.0.0.1:8000/health').then(async r=>{console.log(r.status);if(!r.ok||!(await r.json()).ok)process.exitCode=1})"
node -e "fetch('http://127.0.0.1:5173/api/config').then(async r=>{console.log(r.status);if(!r.ok||(await r.json()).payment_enabled!==false)process.exitCode=1})"
```

<a id="first"></a>

## 第一次使用

1. **确认管理员。** 在 `http://127.0.0.1:5173/login` 用初始化账号和口令登录。管理员可进入 `/admin`。确认后将私有文件中的 `WXV_ADMIN_PASSWORD` 值清空，保留原管理员名和主密钥。重启不会用这个字段重置已有账号的口令。
2. **按需开放本机注册。** 注册默认关闭。将私有文件中的 `WXV_ALLOW_REGISTER` 改为 `true` 并重启 API。退出管理员账号，在登录页选“注册”。阅读《用户协议》和《隐私政策》，自行决定是否勾选同意。未勾选时网页不会提交。两页均为未生效模板，正式部署前需由运营方补全并审核。新账号默认无管理员或会员权限。注册后将开关改回 `false` 并重启 API，已有账号仍可登录。
3. **保存第一件作品。** 用普通账号访问 `/console/projects`，选择“新建作品”，输入作品名称和创作目标，点击“创建作品”。编辑目标后点“保存作品信息”。无需选择模型或提交生成任务。
4. **确认持久化。** 重启 API，用同一账号重新打开作品，名称和修改后的目标应保留。停止开发服务时在各自终端按 Ctrl+C。

| 经 Web 代理验证的行为 | 预期结果 |
| --- | --- |
| 未登录读取 `GET /api/me` 或作品列表 | 401 |
| 注册关闭时请求 `POST /api/register`，或普通账号读取 `GET /api/admin/users` | 403 |
| 登录后通过 `/api/v1/creation/projects` 创建、更新和读回自己的作品 | 200，其他账号按 ID 读取返回 404 |
| 已登录请求旧的 `GET /api/client-keys` | 410，不下发平台密钥 |
| 未配置支付、扫码登录或模型凭据 | 支付和扫码入口可返回 501，未验签的支付回调返回 `fail`，需要平台模型的请求可返回 503 |

<a id="map"></a>

## 功能地图

| 工作流程 | 从这里读代码 | 使用边界 |
| --- | --- | --- |
| 整理素材、转写 | [链接解析](toolkit-web/app/resolve) · [视频二创](toolkit-web/app/tools/video_rewrite) | 解析能力取决于授权。媒体处理可能需要 FFmpeg、ffprobe、本地模型和缓存 |
| 组织创作 | [作品](toolkit-web/app/tools/creation) · [脚本](toolkit-web/app/tools/script) · [内容工作台](toolkit-web/app/tools/content_workbench) | 作品按账号隔离。编辑记录与调用生成服务分开 |
| 制作视频和图像 | [AI 代理](toolkit-web/app/tools/ai_proxy) · [数字人](toolkit-web/app/tools/digital_human) · [剪辑](toolkit-web/app/tools/editor) | 按功能检查开关、授权、费用与素材。启用云服务可能产生费用 |
| 模型分析 | [受限网关](toolkit-web/app/tools/llm_gateway) | 校验会员与任务类型。简单口播可走本地规则，复杂分析仍需服务端凭据 |
| 账号和运营 | [核心服务](toolkit-web/app/core) · [API](toolkit-web/app/api) · [支付](toolkit-web/app/payment) | 认证、用量、钱包和管理员设置。商户收款与回调需单独配置 |
| 界面和契约 | [Web](toolkit-web/web/src) · [桌面](toolkit-desktop/src) · [共享 UI](shared/ui) · [契约](contracts) | 不含专用解析与解密实现、官网媒体和官方预设素材。通用 Skill 模板需自行提供 |

<a id="configuration"></a>

## 服务配置

环境选择由进程变量 `WXV_ENV` 控制，默认 `dev`。启动时依次取进程环境、`.private/.env.dev` 或对应环境文件、`.private/.env`、代码默认值。路径相对于 `toolkit-web`。修改后重启 API。所有字段、单位和获取方式见 [配置索引](docs/CONFIGURATION.md)。

| 按需开启 | 参数与来源 |
| --- | --- |
| 会话与跨域 | `WXV_REDIS_URL` 留空时会话存 MySQL。填写后需保证 Redis 可达。`WXV_CORS_ORIGINS` 只填允许的 Web 来源 |
| 模型代理 | `WXV_PROXY_ENABLED` 控制平台代理。在百炼或 DeepSeek 控制台创建受限密钥，分别填 `WXV_BUILTIN_DASHSCOPE_KEY`、`WXV_BUILTIN_DEEPSEEK_KEY`。语音合成还需 `WXV_SYNTH_ENABLED` |
| 媒体和任务 | `WXV_ASR_ENABLED` 控制本地转写。`WXV_BAILIAN_VIDEO_ENABLED` 和 `WXV_VIDEO_UPSCALE_ENABLED` 另需对应 SDK、授权与资源。仅在需要调度和队列的主实例开启 `WXV_PRIMARY_INSTANCE` |
| 存储与微信 | 从 OSS 控制台为专用身份取得 `WXV_OSS_ACCESS_KEY_ID`、`WXV_OSS_ACCESS_KEY_SECRET`，填写桶和端点。微信登录需自有小程序的 `WXV_WXMP_APPID` 与 `WXV_WXMP_SECRET` |
| 虎皮椒 | 从同一商户应用取得 `WXV_HUPIJIAO_APPID` 和 `WXV_HUPIJIAO_SECRET`，另配可接收回调的自有 HTTPS 站点 `WXV_SITE_DOMAIN`。本机试用保持商户项为空 |

**后台设置的优先级**　通过 [settings_store](toolkit-web/app/core/settings_store.py) 读取的字段，非空且锁定的启动值优先，其次是非空数据库值，再取启动值。`WXV_ENV_PINNED_KEYS` 使用逗号分隔的小写字段名，如 `builtin_dashscope_key,hupijiao_secret`。直接读取 `settings` 的字段不查设置表。

注册、平台代理和视频增强必须先在启动配置中允许。未锁定时，数据库仍可否决它们。敏感设置的非空库值若非有效密文，读取会拒绝该值。先核对原主密钥和密文，勿指望换一把新密钥恢复旧配置。

<a id="verify"></a>

## 构建与验收

先按上文准备 Web 依赖。在新的根目录终端执行，默认构建不会继承终端 B 的作品入口开关。

```powershell
npm.cmd --prefix toolkit-web/web run build
npm.cmd --prefix toolkit-desktop ci --ignore-scripts --registry=https://registry.npmjs.org/ --replace-registry-host=always
npm.cmd --prefix toolkit-desktop run build
npm.cmd --prefix toolkit-desktop run dev:web -- --host 127.0.0.1 --strictPort
```

两端各自输出 `dist`。最后一行在 1420 端口启动桌面界面的 Vite 服务，保留该终端，在另一终端执行以下检查。

```powershell
node -e "fetch('http://127.0.0.1:1420/src/main.js').then(r=>{console.log(r.status);if(!r.ok)process.exitCode=1})"
```

**验证范围**　已在 Windows 上用 Node.js 经 HTTP 验证 FastAPI、MySQL、Web 代理、账号权限、作品写入及数据库与 API 重启后的读回。两端均完成构建，桌面端检查了入口和组件响应。没有运行浏览器交互、原生桌面宿主、Redis、媒体任务或真实第三方调用。离线脚本中的模拟请求不覆盖这些环节。

<a id="faq"></a>

## 常见问题

| 现象 | 排查方法 |
| --- | --- |
| 启动报 `Datetime values must have timezone information` | SQLModel 0.0.45 起默认要求带时区，现有 MySQL 模型使用无时区 UTC。用当前 requirements 在新虚拟环境安装，核对 SQLModel 为 0.0.44，再启动 |
| 报 `WXV_DATABASE_URL`、`WXV_SECRET_KEY` 或 `WXV_ADMIN_PASSWORD` | 检查私有文件是否误存成 .txt、环境选择和进程同名变量。确认连接使用 PyMySQL，主密钥与首次口令满足长度要求 |
| 后台显示“已配置”，密钥却不可用 | “已配置”只表示有值。若服务端脱敏告警提示“解密失败”，从安全备份恢复写入时的 `WXV_SECRET_KEY` 并重启 API。若原值丢失，固定新主密钥并重启，再通过受保护的后台逐项重填并保存。库内明文和无效密文均被拒用，不回退到环境值 |
| MySQL 拒绝连接、建表失败或出现重复键 | 先核实目标实例、授权、口令编码和脚本顺序。保留现有数据，改用另一空库从头验证，不要覆盖导入 |
| 页面能打开，API 不通 | 先检查 8000 端口的 API，再检查 5173 端口的 Vite 代理。若报 `ECONNREFUSED ::1:8000`，用 `node -e "require('node:dns').lookup('localhost',console.log)"` 核对 `localhost` 是否优先解析为 IPv6。上文的 API 只监听 `127.0.0.1`。端口冲突时先确认占用者 |
| 注册返回 403，或作品页跳回工作台 | 注册检查 API 的启动开关及后台设置。作品入口检查启动 Web 的同一终端是否设置 `VITE_CREATION_PROJECTS`，修改后重启相应服务 |
| npm 安装失败 | 核对 Node 版本和锁文件，确认可通过 HTTPS 访问 npm 官方仓库。上面的安装命令仅为本次安装替换镜像主机，不需要修改全局设置 |

<a id="license"></a>

## 许可与分发

Copyright (c) 2026 douhaichao。获授权的 Toolkit 业务代码采用 [MIT 许可证](LICENSE)。第三方作品保留各自条款，分发时请随附 [Phosphor 图标许可](shared/ui/LICENSE.phosphor)，并核对[第三方声明及分发范围](docs/NOTICES.md)。隐私和服务条款页面仅为未生效模板，公开部署前由运营方补全并审核。
