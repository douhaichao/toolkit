<div align="center">

# Toolkit · 多端内容创作工具箱

从整理素材、转写和改写，到图像视频生成与成片管理。Web 服务负责账号、权限和任务，多端按各自能力接入。

**开源代码**　·　Vue 3　·　FastAPI　·　MySQL 8　·　Node.js 24

[快速开始](#start)　｜　[功能地图](#map)　｜　[依赖](#requirements)　｜　[配置](#configuration)　｜　[启动](#run)　｜　[验收](#verify)　｜　[许可](#license)

</div>

> 分发范围包括 Web 服务端、Web 前端、Desktop 前端、共享组件及数据库初始化脚本。未附原生安装包、专用解析或解密实现、私有媒体和生产配置。通用 Skill 需要自行提供可信模板，受限说明不参与打包。详见[分发说明](docs/NOTICES.md)。

首次启动请在 toolkit-web/.private/.env 或进程环境填写 WXV_DATABASE_URL 与独立随机的 WXV_SECRET_KEY（至少 32 个字符）。首次创建管理员需要 WXV_ADMIN_PASSWORD（至少 8 个字符，推荐 20 位以上）。先完成 MySQL 初始化，再启动服务。仅使用 Node 离线检查时无需这些值。

<a id="start"></a>
## 01　五分钟离线检查

在仓库根目录使用 Node.js 24 运行以下命令。无需安装 npm 包、填写密钥或连接 MySQL。

```sh
node --version
node --disable-warning=ExperimentalWarning docs/scripts/verify.mjs
```

成功时输出检查数、SQLite 对象数和模拟请求计数。`pythonExecuted` 为 false 表示只进行了接口契约模拟和源码检查。若要核验 MySQL，另按[空库导入说明](docs/scripts/README.md)操作。

<a id="map"></a>
## 02　按工作流程找代码

| 使用场景 | 主要位置 | 能力与边界 |
|---|---|---|
| 整理素材 | `toolkit-web/app/resolve`、`app/tools/video_rewrite` | 识别支持的链接、管理媒体、转写。部分解析依赖单独授权 |
| 写脚本与组织创作 | `toolkit-web/app/tools/script`、`content_workbench`、`creation` | 文案、项目与输出记录，具体入口由功能开关控制 |
| 制作视觉内容 | `toolkit-web/app/tools/ai_proxy`、`digital_human`、`editor` | 云端生成、语音和编辑任务，保留费用确认及模型限制 |
| 受限的模型分析 | `toolkit-web/app/tools/llm_gateway` | 每次校验有效会员，限定任务和资源，服务端持有平台凭据 |
| 账户与运营 | `toolkit-web/app/core`、`app/api`、`app/payment` | 认证、用量、钱包、支付与后台设置。无商户配置时不发起支付 |
| Web | `toolkit-web/web/src` | Vue 工作区与管理界面。本版本不带官网媒体、截图或平台标识 |
| 桌面 | `toolkit-desktop/src`、`src-tauri`、`sidecar`、`engagement-sidecar` | 完整工程由 Tauri 和本地服务协作。本版本只供界面源码开发 |
| 移动端 | `toolkit-app/lib`、`toolkit-miniapp` | 完整工程含 Flutter 和原生小程序。移动工程未纳入本版本 |

<a id="requirements"></a>
## 03　环境和版本

| 范围 | 需要准备 | 依据 |
|---|---|---|
| 离线验收 | Node.js 24，含 node:sqlite 和 node:util.parseEnv | `docs/scripts/verify.mjs` |
| Web 前端 | Node.js 20 或更新版本、npm。锁文件含 Vue 3.5.39、Element Plus 2.14.2、Pinia 2.3.1、Vite 5.4.21 | `toolkit-web/web/package-lock.json` |
| API | 建议 Python 3.11，FastAPI ≥0.115、Uvicorn ≥0.30、pydantic-settings ≥2.4、SQLModel ≥0.0.22、PyMySQL ≥1.1 | `toolkit-web/requirements.txt`，多数为下限，未锁定完整 Python 依赖树 |
| 数据 | MySQL 8.0，utf8mb4。可选 Redis，会话客户端 redis ≥5 | `toolkit-web/app/core/db.py`、`session_store.py` |
| 媒体能力 | 本地 FFmpeg、ffprobe，转写另需 faster-whisper 和模型缓存。采集依赖 Playwright 1.61.0 与相匹配的运行环境 | 离线检查不会启动这些程序 |
| Desktop 前端 | 开发依赖 nopt 和 abbrev 要求 Node.js ^22.22.2 或 ^24.15.0 或 >=26.0.0。两端打包和离线自检实测 24.21.0，其余版本未实测 | toolkit-desktop/package-lock.json |
| 完整 Desktop | Tauri 2、Rust ≥1.77、对应系统 WebView 和构建工具。两套 Python 服务的依赖分别安装，Flask ≥3，互动服务固定 Playwright 1.62.0 | 完整工作区的 `src-tauri/Cargo.toml` 和两套 `requirements.txt` |
| 完整移动工程 | Flutter 与 Dart ≥3.6.0 且 <4.0.0，或微信开发者工具及项目声明基础库 3.5.5 | 完整工程的 `pubspec.yaml`、`project.config.json` |

<a id="configuration"></a>
## 04　把私有配置留在服务端

从根目录执行一次。已有文件时不要覆盖。将 `.private` 目录权限限制给服务运行账户，禁止放入静态目录、前端环境文件、镜像层和压缩包。

```sh
node -e "const f=require('node:fs');f.mkdirSync('toolkit-web/.private',{recursive:true,mode:448});f.copyFileSync('toolkit-web/.env.example','toolkit-web/.private/.env.dev',f.constants.COPYFILE_EXCL)"
```

在 Windows 上另检查 NTFS 权限继承。用本地编辑器填写私有副本，不要把凭据放进终端参数或粘贴到工单。默认开发配置关闭收费和后台任务开关。

| 需要程度 | 变量 | 从哪里取得和如何填写 | 缺项影响 |
|---|---|---|---|
| 必填 | `WXV_DATABASE_URL` | 为独立空库创建专用账号，按 `mysql+pymysql:// 加上用户名、冒号、编码后口令、@、主机和端口，再接 /库名?charset=utf8mb4` 填写 | API 启动失败 |
| 必填 | `WXV_SECRET_KEY` | 使用密码管理器生成至少 32 位随机字符串，同一环境保持稳定 | 无法启动。直接更换会影响旧密文 |
| 首次必填 | `WXV_ADMIN_PASSWORD` | 由初始管理员生成独立强口令，至少 8 位，建议 20 位以上 | 无法创建初始管理员，已建账号不会据此重设密码 |
| 条件 | `WXV_BUILTIN_DASHSCOPE_KEY`、`WXV_BUILTIN_DEEPSEEK_KEY` | 分别在对应供应商控制台创建受限凭据，仅填写密钥本身 | 对应平台模型不可用，客户端自带凭据须用户主动选择 |
| 条件 | `WXV_HUPIJIAO_APPID`、`WXV_HUPIJIAO_SECRET`、`WXV_SITE_DOMAIN` | 商户后台同一个应用的标识与密钥，回调使用自有 HTTPS 域名 | 无密钥不允许支付回调通过 |
| 条件 | 对象存储、百炼、微信登录和支付 | 依服务分别获取，不复用测试与生产密钥 | 相应服务受限，见[字段索引](docs/CONFIGURATION.md) |
| 可选 | `WXV_REDIS_URL`、`WXV_CORS_ORIGINS`、`WXV_PRIMARY_INSTANCE` | 会话连接、浏览器允许来源和主实例开关 | 缺省值以代码为准，离线示例关闭主实例 |

**加载次序**　进程中的 `WXV_ENV` 选择配置，默认 dev。普通字段依次取进程环境、`.private/.env.dev` 或 `.private/.env.prod`、`.private/.env`、代码默认。工作目录中的旧同名文件不再存储秘密。修改后重启服务。

**安全开关**　注册、主实例、平台代理、本地转写、百炼视频、语音合成和视频增强均默认关闭。启用条件及设置表例外见[配置索引](docs/CONFIGURATION.md)。隐私和服务条款页面均为未生效模板。安装包、宣传视频、截图、品牌图标、官方预设媒体和自动安装包不随源码提供，相关入口已收起或停用。

**后台覆盖**　通过 `settings_store` 读取时，非空且锁定的环境配置优先，其次为非空数据库设置，再取环境配置。`WXV_ENV_PINNED_KEYS` 填小写字段名并以英文逗号分隔，例如 `builtin_dashscope_key,hupijiao_secret`。空字符串不会锁定字段。已有密文无法解密时拒绝使用，先核实原加密密钥。后台改动后注意各实例缓存。直接访问 `settings` 的字段不经过后台设置表。

<a id="run"></a>
## 05　启动顺序

1. 先完成离线检查。再准备一个全新的 MySQL 8.0 空库，依次导入 `docs/scripts/01-mysql.sql` 和 `docs/scripts/01b-public.sql`。SQLite 文件属于另一套本地服务。
2. 配置开发副本。核对数据库身份和路径，首次启动会自动建表、写入初始化内容及管理员数据，不能指向现有业务库。
3. 在可安装依赖的开发环境中运行以下命令。安装步骤需要本地缓存或受信任的包源。以下以 Windows PowerShell 为例。

```powershell
Set-Location toolkit-web
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:WXV_ENV = 'dev'
.\.venv\Scripts\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

4. 在另一个位于根目录的终端启动 Web。开发端口为 5173，API 默认指向本机 8000。

```sh
npm --prefix toolkit-web/web ci --ignore-scripts
npm --prefix toolkit-web/web run dev
```

5. API 已启动后可只检查健康状态码。该请求不会执行模型或支付任务。

```sh
node -e "fetch('http://127.0.0.1:8000/health').then(r=>{console.log(r.status);process.exitCode=r.ok?0:1})"
```

完整源码的桌面前端在 `toolkit-desktop`，在工作副本先运行 `npm --prefix toolkit-desktop ci --ignore-scripts`。切换至对应目录后的本地开发命令为 `npm run dev:web`，默认端口 1420。本版本只支持静态打包验证，不含 Tauri 安装包、采集服务、系统凭据和交付脚本。完整 Flutter 工程在 `toolkit-app` 中运行 `flutter pub get` 后使用 `flutter run`。小程序使用开发者工具导入 `toolkit-miniapp` 并配置自己的应用标识、合法域名和后端。上述完整端启动需要单独授权的工程及工具链。

<a id="verify"></a>
## 06　如何验收

| 验收范围 | 根目录命令 | 结果含义 |
|---|---|---|
| 无外部服务 | `node --disable-warning=ExperimentalWarning docs/scripts/verify.mjs` | 配置清单、Node 模拟接口、前端凭据分支和内存 SQLite |
| Web 打包 | `npm --prefix toolkit-web/web run build` | 先准备锁文件匹配的依赖，输出 dist。本版本省略官网静态媒体和多语言落地页后处理 |
| 桌面界面打包 | `npm --prefix toolkit-desktop run build` | 需要对应 npm 依赖。本版本只打包界面，不启动原生宿主 |
| 数据库 | [脚本顺序与核对项](docs/scripts/README.md) | 分别核对对象、列、索引和白名单记录 |

提供商开通、计费、回调、真机、端到端 UI 和 Python 服务运行需另行验收。不要使用有真实费用的操作做冒烟测试。

<a id="license"></a>
## 07　许可和贡献

Copyright (c) 2026 douhaichao。Toolkit 已授权业务代码采用 [MIT 许可证](LICENSE)。保留第三方原声明，特别是 Phosphor core 图标的 MIT 条款。参阅[第三方说明](docs/NOTICES.md)。隐私和服务条款为未生效的部署模板，需由运营方补全。

## 源码复核

请在独立副本中运行快速开始的 Node.js 检查。公开文件仅包含示例环境和经过筛选的初始化 SQL。下载包、第三方素材和有效服务协议由部署方另行核验。数据库脚本的实测范围、未映射表和初始化次序见[结构核对说明](docs/scripts/README.md)。
