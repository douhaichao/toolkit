// 官网各页共用的内容数据（原首页 Landing.vue 内的常量，拆页后按页面取用，文案未改）。
import {
  UserSound, Mic, Film, Wand2, Sparkles, ScanLine, Link2, Clapperboard,
  Image as ImageIcon, Music2, ShieldCheck, Wallet, MonitorSmartphone, Plug,
  FileText, Maximize2, Lightbulb, KeyRound, Clock,
  Megaphone, GraduationCap, ShoppingBag, Languages, BadgeCheck, Send, MessageSquare,
} from '../icons/index.js'
const douyinLogo = ''
const xhsLogo = ''
const bilibiliLogo = ''
const kuaishouLogo = ''
export {
  DESK_SHOTS, PROMO_VIDEO, PROMO_POSTER, PROMO_CAPTIONS_ZH, PROMO_CAPTIONS_EN,
  PROMO_DESCRIPTION, PROMO_ARIA_LABEL,
} from './currentMedia.mjs'

export const BRAND = 'Toolkit · 内容创作与多平台互动工具'
export const ALIYUN_REGISTER_URL = 'https://www.aliyun.com/'
export const CONTACT_EMAIL = ''
export const WECHAT_ID = ''

const palette = ['blue', 'green', 'purple', 'amber', 'rose', 'indigo']
export const color = (i) => palette[i % palette.length]

// 平台身份用真实平台 Logo（见 assets/platform-logos/README.md）；没有 Logo 的工具才退回 Phosphor 图标
export const PLATFORM_LOGO = { douyin: douyinLogo, xhs: xhsLogo, bilibili: bilibiliLogo, kuaishou: kuaishouLogo }

// —— 数字人样片：保留可播放的创作结果示例 ——
// 固定直链、不带版本号：素材传到 OSS 对应路径即自动生效，页面不用改代码。
// 全部是本平台真实合成的成片，出镜形象由 AI 生成或由 AI 图动画化，不涉及真人肖像。展示顺序 = 数组顺序。
// 以下两条按要求不在样片墙展示（文件都还在 OSS 上，想恢复把对应项加回来即可）：
export const SHOWCASE = []

export const WORKFLOW = [
  { icon: ScanLine, title: '素材采集与视频理解', desc: '集中整理平台素材，提取对白、生成提示词和镜头参考。', hint: '从素材与参考开始', color: 'blue', path: '/product/collect' },
  { icon: UserSound, title: 'AI / 数字人口播创作', desc: '把文案、形象与音色变成口播成片，也可生成视频、配图与产品图。', hint: '保留你的创作选择', color: 'purple', path: '/product/digital-human' },
  { icon: Send, title: '多平台发布', desc: '在桌面客户端管理发布账号，组织内容并查看发布任务。', hint: '桌面客户端执行', color: 'amber', path: '/product/publish' },
  { icon: MessageSquare, title: '多平台评论', desc: '逐账号准备、编辑 AI 评论，一次提交即可执行并查看结果。', hint: 'Windows 桌面 · VIP 功能', color: 'indigo', path: '/product/publish' },
]

// —— 数字人三步 ——
export const DH_STEPS = [
  { icon: UserSound, title: '给一个出镜形象',
    desc: '上传一段自己正对镜头的视频，或者直接让 AI 生成一个人物形象——不想露脸也能做。',
    hint: '真人素材：宽高各 640–2048 像素、正脸固定机位、30 秒左右即可' },
  { icon: FileText, title: '给一段文案',
    desc: '粘贴各平台分享链接自动提取口播、上传视频转文字，或者让 AI 直接写一版口播稿。',
    hint: '文案可随时编辑，改一句就能重新出一条片' },
  { icon: Mic, title: '选音色，合成成片',
    desc: '从音色库挑一个，或复刻你自己的声音；系统配音后对口型，直接产出成片。',
    hint: '合成前明示金额，合成失败自动全额退回' },
]

// —— 为什么效果好（都是产品里真实存在的能力）——
export const DH_WHY = [
  { icon: Sparkles, title: '不想露脸也能做',
    desc: '内置知性女主播、专业男讲解、活力博主、3D 虚拟形象四种预设，形象由 AI 生成，不涉及任何真人肖像授权。' },
  { icon: Mic, title: '音色可复刻',
    desc: '音色库既有现成音色，也支持复刻你自己的声音；同一个形象可以换不同音色，口播风格自己定。' },
  { icon: Link2, title: '文案不用自己憋',
    desc: '粘贴小红书 / 抖音 / B站 / 快手链接直接提取口播，或上传视频转文字，还能让 AI 改写成更适合口播的版本。' },
  { icon: Wallet, title: '费用合成前就写明白',
    desc: '配音按字数、对口型按成片秒数，点「合成」之前弹窗写清「配音 ¥X + 对口型 ¥Y = 合计约 ¥Z」，没有隐藏扣费。' },
  { icon: BadgeCheck, title: '失败自动全额退回',
    desc: '合成失败不扣钱，预扣金额原路退回钱包余额，不用找客服。' },
  { icon: Clapperboard, title: '一次形象，无限条片',
    desc: '出镜素材录一次就够了。之后每条新内容只换文案，几分钟出一条，不用重新打光开机。' },
]

// —— 用来做什么（场景）——
export const DH_SCENES = [
  { icon: Megaphone, title: '带货口播', desc: '一个商品一条讲解，同形象批量产出，上新当天就能铺满一轮。' },
  { icon: GraduationCap, title: '知识博主日更', desc: '把选题写成口播稿，数字人替你出镜，日更不再卡在「今天不想拍」。' },
  { icon: ShoppingBag, title: '企业宣传与培训', desc: '产品介绍、入职培训、内部通知，统一形象统一话术，改稿即改片。' },
  { icon: Languages, title: '多条版本试投', desc: '同一段内容换几版文案和音色，各投一轮看哪版数据好，成本只是几条合成费。' },
]

// —— 安全与合规 ——
export const SECURITY = [
  { icon: ShieldCheck, title: '只处理你自己的素材', desc: '出镜形象由你上传或 AI 生成，平台不代为采集他人肖像。' },
  { icon: Clock, title: '成片限时清理', desc: '生成产物为临时文件，约保留 24 小时，请及时下载到本地。' },
  { icon: KeyRound, title: '凭证后台维护', desc: '平台凭证在后台维护、随库持久化，不硬编码、不外泄。' },
  { icon: MonitorSmartphone, title: '两种 Key 模式', desc: '代理模式用官方 Key 开箱即用；CYOK 绑定自己的 Key，调用与费用走你的云账户。' },
]

// —— AI 创作与视频理解能力 ——
export const AI_TOOLS = [
  { icon: Clapperboard, name: '文生视频', desc: '一句描述生成竖屏短视频' },
  { icon: Film, name: '图生视频', desc: '静态图片生成动态视频' },
  { icon: ImageIcon, name: '文生图', desc: '文字描述生成配图' },
  { icon: Wand2, name: '图像编辑', desc: 'AI 修改 / 扩展画面' },
  { icon: Maximize2, name: '视频延长', desc: '把短片自然续接加长' },
  { icon: ScanLine, name: '视频理解', desc: '按需提取对白、生成提示词和镜头参考' },
  { icon: Lightbulb, name: '标题选题', desc: 'AI 生成标题与话题灵感' },
  { icon: Music2, name: '音色库', desc: '管理与复刻口播音色' },
  { icon: Sparkles, name: '视频超清', desc: '720P → 1440P AI 超分' },
  { icon: Plug, name: '开放平台 API', desc: '自助建 Key，接口调用' },
]

export const FALLBACK_TOOLS = [
  { id: 'xhs', name: '小红书文案提取' },
  { id: 'douyin', name: '抖音文案提取' },
  { id: 'bilibili', name: 'B站文案提取' },
  { id: 'kuaishou', name: '快手文案提取' },
]
export const cardName = (t) => (t.name || '').replace('下载', '文案提取')

export const COLLECT_PLATFORMS = [
  { name: '抖音', logos: ['douyin'], desc: '支持作品解析、批量处理与本地素材归档' },
  { name: '小红书', logos: ['xhs'], desc: '采集图文与视频素材，提取文案并统一管理' },
  { name: 'B站 / 快手等', logos: ['bilibili', 'kuaishou'], desc: '覆盖更多主流内容平台，一套工作台集中处理' },
]

// —— 常见问题：每条挂到最相关的页面（page），首页只放通用问题 ——
export const FAQ = [
  { page: 'home', q: 'Toolkit 能做什么？',
    a: 'Toolkit 是内容创作与多平台互动工具：素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页与桌面采用工作台、素材采集、视频理解、数字人口播、AI 创作、多平台发布、互动工作台七个统一入口；各端实际可用能力不同。' },
  { page: 'publish', q: '互动工作台支持哪些平台与动作？',
    a: 'Windows 评论版支持今日头条、小红书、抖音、快手、哔哩哔哩的评论，以及账号管理、逐账号 AI 评论候选、任务与日志。填写或编辑评论后点击一次「立即执行」即可提交，不再二次确认。点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准。请使用包含评论工作台的 Windows 版本，下载版本以发布说明为准。' },
  { page: 'publish', q: '评论需要会员吗？可以绑定几个账号？',
    a: '需要有效 VIP。每个平台默认可绑定 1 个账号；每次支付 10 元，可为每个平台各增加 1 个永久账号名额，支持叠加购买。会员到期后名额保留，续费后可继续使用。大量账号可添加客服微信进行商务沟通。' },
  { page: 'collect', q: 'Web、APP 和 Desktop 的视频理解有什么区别？',
    a: 'Web 与 APP 可按需选择原文对白、整体视频提示词和主要镜头参考，通过云端模型理解视频，不在应用服务器逐帧拆图；主要镜头参考不提供精确切镜时间。Desktop 支持本地视频处理，以及更完整的分镜、表情、动作、镜头与可编辑提示词。只运行所选功能需要的阶段，费用在开始前展示；官方模式无需自己配置 Key，也可在 Desktop 使用自带 Key 模式。' },
  { page: 'publish', q: '网页端或 Mac 可以执行互动任务吗？',
    a: '互动任务在 Windows 桌面客户端本机执行，需要登录相应平台账号。网页端提供功能说明与客户端指引，不能远程执行本地发布或互动动作；macOS 与 Android 暂不支持互动工作台。' },
  { page: 'digital-human', q: '数字人合成具体怎么做？需要准备什么？',
    a: '三样东西：一个出镜形象（上传自己正对镜头的视频，或直接让 AI 生成一个人物）、一段文案（可粘贴链接自动提取、上传视频转写，或让 AI 写）、一个音色（音色库现成音色或复刻你自己的声音）。三样齐了点合成，系统配音后对口型，直接出成片。' },
  { page: 'digital-human', q: '不想真人露脸可以吗？',
    a: '可以。出镜形象选「AI 人物」即可，内置知性女主播、专业男讲解、活力博主、3D 虚拟形象四种预设，也能自己写形象描述。形象整体由 AI 生成，不涉及真人肖像授权问题。' },
  { page: 'digital-human', q: '上传的出镜视频有什么要求？',
    a: '宽和高都必须在 640～2048 像素之间，单文件不超过 200MB。建议正对镜头、固定机位、光线均匀，录 30 秒左右就够——形象素材录一次可以反复用，之后每条新片只换文案。' },
  { page: 'digital-human', q: '合成一条数字人视频多少钱？',
    a: '按量计费，分两部分：配音按文案字数算，对口型按成片实际秒数算（成片时长≈配音时长），有最低收费。点「合成」之前会弹窗写清「配音 ¥X + 对口型 ¥Y = 合计约 ¥Z」和你的当前余额，确认后才扣；合成失败自动全额退回。' },
  { page: 'digital-human', q: '能用我自己的声音吗？',
    a: '可以。在音色库里复刻你本人的音色，之后合成时选这个音色，出来的口播听起来还是你在说话；也可以直接用现成音色。' },
  { page: 'digital-human', q: '成片能保存多久？',
    a: '生成产物为临时文件，约保留 24 小时，请及时下载保存到本地，逾期会自动清理。' },
  { page: 'digital-human', q: '数字人在网页端还是客户端？',
    a: '网页端登录后从「数字人口播」进入，代理计费；桌面客户端也使用「数字人口播」入口，并支持 CYOK（自带 Key）与批量长任务。' },
  { page: 'collect', q: '文案能从哪里来？',
    a: '三种来源：粘贴小红书 / 抖音 / B站 / 快手的分享链接自动提取口播；上传你自己的视频用大模型转写；或者直接让 AI 写一版口播稿。提取出来的文案可以随时编辑，也能让 AI 改写得更口语、更有节奏。' },
  { page: 'ai-create', q: '除了数字人还有什么？',
    a: '还有素材采集、视频理解、文生视频、图生视频、文生图、图像编辑、产品图处理、视频延长、标题选题、音色库、视频超清与开放平台 API。多平台发布在桌面客户端执行；Windows 评论工作台支持五个平台评论，点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准。' },
  { page: 'home', q: '怎么收费？会员和按量计费什么关系？',
    a: '两套独立：「全平台VIP」按月 ¥39.9 或按年 ¥399，解锁多平台文案提取不限次与桌面客户端；数字人合成 / AI 创作 / 视频超清是代理按量计费，从钱包余额实时扣，每次生成前明示金额、失败自动退回。' },
  { page: 'download', q: '桌面客户端的数字人合成需要额外账号吗？',
    a: '视频理解和 AI 创作可选择官方代理模式，无需自己填写模型 Key；Desktop 也支持 CYOK（自带 Key），使用自己的阿里云百炼账号调用，费用走你的云账户。互动评论的 AI 候选使用独立的 DeepSeek 配置，可在互动设置页查看。',
    linkText: '阿里云服务主页', linkUrl: ALIYUN_REGISTER_URL },
  { page: 'home', q: '会保存我的内容吗？会外泄吗？',
    a: '只处理你自己上传或生成的素材，平台不代为采集他人内容；转写与合成产物按 TTL 自动清理，减少数据留存。平台凭证在后台维护、不外泄。介意调用链路的话可以用 CYOK 绑定自己的模型 Key，调用直接发到你的云账户。' },
  { page: 'download', q: '支持私有化部署吗？',
    a: '不支持。产品提供网页端、桌面客户端与 Android 版，各端能力不同。如果你在意费用与调用自控，可以在桌面端用 CYOK 绑定自己的模型 Key；也可以用代理模式按量计费。' },
]
export const faqFor = (page) => FAQ.filter((item) => item.page === page)
