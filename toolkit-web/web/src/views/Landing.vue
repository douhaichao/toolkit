<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  UserSound, Mic, Film, Wand2, Sparkles, ScanLine, Link2, Clapperboard,
  Image as ImageIcon, Music2, Check, ArrowRight, ShieldCheck,
  Wallet, Crown, MonitorSmartphone, Plug,
  FileText, Maximize2, Lightbulb, KeyRound, Clock, Play,
  Megaphone, GraduationCap, ShoppingBag, Languages, BadgeCheck,
  Download, Database, Layers3, Send, MessageSquare, ListChecks,
} from '../icons/index.js'
import api from '../api'
import { useUser } from '../store'
import { DESKTOP_DOWNLOADS } from '../desktopDownloads'
import PricingPlans from '../components/PricingPlans.vue'
import BrandLogo from '../components/BrandLogo.vue'
const douyinLogo = ''
const xhsLogo = ''
const bilibiliLogo = ''
const kuaishouLogo = ''
import { locale } from '../i18n/index.js'
import {
  DESK_SHOTS, PROMO_VIDEO, PROMO_POSTER, PROMO_CAPTIONS_ZH, PROMO_CAPTIONS_EN,
  PROMO_DESCRIPTION, PROMO_ARIA_LABEL,
} from '../site/currentMedia.mjs'

const router = useRouter()
const store = useUser()
const loggedIn = ref(typeof localStorage !== 'undefined' && !!localStorage.getItem('tk'))

// —— 数字人样片：保留可播放的创作结果示例 ——
// 固定直链、不带版本号：素材传到 OSS 对应路径即自动生效，页面不用改代码。
// 视频用 preload="metadata"，文件不存在时 @error 会立刻触发 → 该格降级成「样片准备中」占位，
// 不会在页面上留一个黑框。四条都没传时整节显示占位说明。
const SHOWCASE = []
// 每格是否可播：视频 404 / 解码失败即置 false。
// 注意别退回「v-for 遍历 SHOWCASE + 逐项 v-show」的写法：SHOWCASE 是模块级常量，
// 编译器会把整段 v-for 当静态块缓存，v-show 被冻在初始值上——部分文件缺失时那几格
// 照样显示黑框（全部缺失时走 v-if 另一分支，所以这个坑很难被发现）。
// 这里改成渲染一个「已过滤的计算属性」，渲染函数就真正依赖 shcOk 了。
const shcOk = reactive(SHOWCASE.map(() => true))
const shcList = computed(() => SHOWCASE
  .map((s, i) => ({ ...s, tone: color(i) }))   // 配色跟原始下标走，过滤后不串色
  .filter((_, i) => shcOk[i]))
const shcAny = computed(() => shcList.value.length > 0)
function onShcError(key) {
  const i = SHOWCASE.findIndex((s) => s.key === key)
  if (i >= 0) shcOk[i] = false
}

// Hero 右侧的竖屏成片预览，同样是固定直链 + 失败降级
const HERO_VIDEO = ''
const HERO_POSTER = undefined
const heroOk = ref(false)

// 桌面客户端安装包：与「素材采集」引导页共用 desktopDownloads.js。
// 固定下载地址的实际版本由发布流程维护，页面不推断远端包是否已更新。

const ALIYUN_REGISTER_URL = 'https://www.aliyun.com/'



const palette = ['blue', 'green', 'purple', 'amber', 'rose', 'indigo']
const color = (i) => palette[i % palette.length]

const brand = 'Toolkit · 内容创作与多平台互动工具'

const WORKFLOW = [
  { icon: ScanLine, title: '素材采集与视频理解', desc: '集中整理平台素材，提取对白、生成提示词和镜头参考。', hint: '从素材与参考开始', color: 'blue', target: 'collect' },
  { icon: UserSound, title: 'AI / 数字人口播创作', desc: '把文案、形象与音色变成口播成片，也可生成视频、配图与产品图。', hint: '保留你的创作选择', color: 'purple', target: 'showcase' },
  { icon: Send, title: '多平台发布', desc: '在桌面客户端管理发布账号，组织内容并查看发布任务。', hint: '桌面客户端执行', color: 'amber', target: 'publish' },
  { icon: MessageSquare, title: '多平台评论', desc: '逐账号准备、编辑 AI 评论，一次提交即可执行并查看结果。', hint: 'Windows 桌面 · VIP 功能', color: 'indigo', target: 'engagement' },
]

// —— 数字人三步（首页主流程）——
const DH_STEPS = [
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
const DH_WHY = [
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
const DH_SCENES = [
  { icon: Megaphone, title: '带货口播', desc: '一个商品一条讲解，同形象批量产出，上新当天就能铺满一轮。' },
  { icon: GraduationCap, title: '知识博主日更', desc: '把选题写成口播稿，数字人替你出镜，日更不再卡在「今天不想拍」。' },
  { icon: ShoppingBag, title: '企业宣传与培训', desc: '产品介绍、入职培训、内部通知，统一形象统一话术，改稿即改片。' },
  { icon: Languages, title: '多条版本试投', desc: '同一段内容换几版文案和音色，各投一轮看哪版数据好，成本只是几条合成费。' },
]

// —— AI 创作与视频理解能力 ——
const AI_TOOLS = [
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

const FALLBACK_TOOLS = [
  { id: 'xhs', name: '小红书文案提取' },
  { id: 'douyin', name: '抖音文案提取' },
  { id: 'bilibili', name: 'B站文案提取' },
  { id: 'kuaishou', name: '快手文案提取' },
]
const tools = ref(FALLBACK_TOOLS)
// 平台身份用真实平台 Logo（见 assets/platform-logos/README.md）；没有 Logo 的工具才退回 Phosphor 图标
const PLATFORM_LOGO = { douyin: douyinLogo, xhs: xhsLogo, bilibili: bilibiliLogo, kuaishou: kuaishouLogo }
const cardName = (t) => (t.name || '').replace('下载', '文案提取')

const COLLECT_PLATFORMS = [
  { name: '抖音', logos: ['douyin'], desc: '支持作品解析、批量处理与本地素材归档' },
  { name: '小红书', logos: ['xhs'], desc: '采集图文与视频素材，提取文案并统一管理' },
  { name: 'B站 / 快手等', logos: ['bilibili', 'kuaishou'], desc: '覆盖更多主流内容平台，一套工作台集中处理' },
]

const deskActive = ref(0)

// —— 安全与合规（降级成一行说明条）——
const SECURITY = [
  { icon: ShieldCheck, title: '只处理你自己的素材', desc: '出镜形象由你上传或 AI 生成，平台不代为采集他人肖像。' },
  { icon: Clock, title: '成片限时清理', desc: '生成产物为临时文件，约保留 24 小时，请及时下载到本地。' },
  { icon: KeyRound, title: '凭证后台维护', desc: '平台凭证在后台维护、随库持久化，不硬编码、不外泄。' },
  { icon: MonitorSmartphone, title: '两种 Key 模式', desc: '代理模式用官方 Key 开箱即用；CYOK 绑定自己的 Key，调用与费用走你的云账户。' },
]

// —— FAQ：先说明完整用途与使用边界，再解释数字人细节 ——
const FAQ = [
  { q: 'Toolkit 能做什么？',
    a: 'Toolkit 是内容创作与多平台互动工具：素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。网页与桌面采用工作台、素材采集、视频理解、数字人口播、AI 创作、多平台发布、互动工作台七个统一入口；各端实际可用能力不同。' },
  { q: '互动工作台支持哪些平台与动作？',
    a: 'Windows 评论版支持今日头条、小红书、抖音、快手、哔哩哔哩的评论，以及账号管理、逐账号 AI 评论候选、任务与日志。填写或编辑评论后点击一次「立即执行」即可提交，不再二次确认。点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准。请使用包含评论工作台的 Windows 版本，下载版本以发布说明为准。' },
  { q: '评论需要会员吗？可以绑定几个账号？',
    a: '需要有效 VIP。每个平台默认可绑定 1 个账号；每次支付 10 元，可为每个平台各增加 1 个永久账号名额，支持叠加购买。会员到期后名额保留，续费后可继续使用。大量账号可添加客服微信进行商务沟通。' },
  { q: 'Web、APP 和 Desktop 的视频理解有什么区别？',
    a: 'Web 与 APP 可按需选择原文对白、整体视频提示词和主要镜头参考，通过云端模型理解视频，不在应用服务器逐帧拆图；主要镜头参考不提供精确切镜时间。Desktop 支持本地视频处理，以及更完整的分镜、表情、动作、镜头与可编辑提示词。只运行所选功能需要的阶段，费用在开始前展示；官方模式无需自己配置 Key，也可在 Desktop 使用自带 Key 模式。' },
  { q: '网页端或 Mac 可以执行互动任务吗？',
    a: '互动任务在 Windows 桌面客户端本机执行，需要登录相应平台账号。网页端提供功能说明与客户端指引，不能远程执行本地发布或互动动作；macOS 与 Android 暂不支持互动工作台。' },
  { q: '数字人合成具体怎么做？需要准备什么？',
    a: '三样东西：一个出镜形象（上传自己正对镜头的视频，或直接让 AI 生成一个人物）、一段文案（可粘贴链接自动提取、上传视频转写，或让 AI 写）、一个音色（音色库现成音色或复刻你自己的声音）。三样齐了点合成，系统配音后对口型，直接出成片。' },
  { q: '不想真人露脸可以吗？',
    a: '可以。出镜形象选「AI 人物」即可，内置知性女主播、专业男讲解、活力博主、3D 虚拟形象四种预设，也能自己写形象描述。形象整体由 AI 生成，不涉及真人肖像授权问题。' },
  { q: '上传的出镜视频有什么要求？',
    a: '宽和高都必须在 640～2048 像素之间，单文件不超过 200MB。建议正对镜头、固定机位、光线均匀，录 30 秒左右就够——形象素材录一次可以反复用，之后每条新片只换文案。' },
  { q: '合成一条数字人视频多少钱？',
    a: '按量计费，分两部分：配音按文案字数算，对口型按成片实际秒数算（成片时长≈配音时长），有最低收费。点「合成」之前会弹窗写清「配音 ¥X + 对口型 ¥Y = 合计约 ¥Z」和你的当前余额，确认后才扣；合成失败自动全额退回。' },
  { q: '能用我自己的声音吗？',
    a: '可以。在音色库里复刻你本人的音色，之后合成时选这个音色，出来的口播听起来还是你在说话；也可以直接用现成音色。' },
  { q: '成片能保存多久？',
    a: '生成产物为临时文件，约保留 24 小时，请及时下载保存到本地，逾期会自动清理。' },
  { q: '数字人在网页端还是客户端？',
    a: '网页端登录后从「数字人口播」进入，代理计费；桌面客户端也使用「数字人口播」入口，并支持 CYOK（自带 Key）与批量长任务。' },
  { q: '文案能从哪里来？',
    a: '三种来源：粘贴小红书 / 抖音 / B站 / 快手的分享链接自动提取口播；上传你自己的视频用大模型转写；或者直接让 AI 写一版口播稿。提取出来的文案可以随时编辑，也能让 AI 改写得更口语、更有节奏。' },
  { q: '除了数字人还有什么？',
    a: '还有素材采集、视频理解、文生视频、图生视频、文生图、图像编辑、产品图处理、视频延长、标题选题、音色库、视频超清与开放平台 API。多平台发布在桌面客户端执行；Windows 评论工作台支持五个平台评论，点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准。' },
  { q: '怎么收费？会员和按量计费什么关系？',
    a: '两套独立：「全平台VIP」按月 ¥39.9 或按年 ¥399，解锁多平台文案提取不限次与桌面客户端；数字人合成 / AI 创作 / 视频超清是代理按量计费，从钱包余额实时扣，每次生成前明示金额、失败自动退回。' },
  { q: '桌面客户端的数字人合成需要额外账号吗？',
    a: '视频理解和 AI 创作可选择官方代理模式，无需自己填写模型 Key；Desktop 也支持 CYOK（自带 Key），使用自己的阿里云百炼账号调用，费用走你的云账户。互动评论的 AI 候选使用独立的 DeepSeek 配置，可在互动设置页查看。',
    linkText: '阿里云服务主页', linkUrl: ALIYUN_REGISTER_URL },
  { q: '会保存我的内容吗？会外泄吗？',
    a: '只处理你自己上传或生成的素材，平台不代为采集他人内容；转写与合成产物按 TTL 自动清理，减少数据留存。平台凭证在后台维护、不外泄。介意调用链路的话可以用 CYOK 绑定自己的模型 Key，调用直接发到你的云账户。' },
  { q: '支持私有化部署吗？',
    a: '不支持。产品提供网页端、桌面客户端与 Android 版，各端能力不同。如果你在意费用与调用自控，可以在桌面端用 CYOK 绑定自己的模型 Key；也可以用代理模式按量计费。' },
]

const ctaTarget = computed(() => (loggedIn.value ? '/console' : '/login'))
function goCTA() { router.push(ctaTarget.value) }
function goVip() { router.push(loggedIn.value ? '/console/membership?buy=all' : '/login') }
function goHash(id) { const el = document.getElementById(id); if (el) el.scrollIntoView({ behavior: 'smooth' }) }

onMounted(async () => {
  try {
    const t = (await api.get('/api/tools')).data.tools
    // 官网始终是公开宣传页；SVIP 登录后返回的私有工具也不得出现在这里。
    const pub = (t || []).filter(tool => tool.id !== 'video-download')
    if (pub.length) tools.value = pub
  } catch (e) {}
  if (loggedIn.value) { try { await store.loadMe() } catch (e) {} }
})
import ContactSupport from '../components/ContactSupport.vue'
</script>

<template>
  <div class="lp">
    <!-- 顶部导航 -->
    <header class="nav">
      <div class="wrap nav-in">
        <a class="logo" @click="goHash('top')"><BrandLogo :size="26" text /></a>
        <nav class="links">
          <a @click="goHash('workflow')">{{ $t("创作流程") }}</a>
          <a @click="goHash('showcase')">{{ $t("数字人口播") }}</a>
          <a @click="goHash('engagement')">{{ $t("发布与互动") }}</a>
          <a @click="goHash('desktop')">{{ $t("软件下载") }}</a>
          <a @click="goHash('pricing')">{{ $t("价格") }}</a>
          <a :href="$localePath('/open-platform')">{{ $t("开放平台") }}</a>
          <a :href="$localePath('/help/')">{{ $t("帮助中心") }}</a>
        </nav>
        <div class="nav-cta">
          <a v-if="loggedIn" class="btn btn-ghost" @click="router.push('/console')">{{ $t("进入工作台 ") }}<ArrowRight :size="16" /></a>
          <template v-else>
            <a class="btn btn-ghost" @click="router.push('/login')">{{ $t("登录") }}</a>
            <a class="btn btn-outline" @click="router.push('/login')">{{ $t("注册账号") }}</a>
          </template>
        </div>
      </div>
    </header>

    <!-- Hero：先讲完整工作流，再用数字人成片作为结果证明 -->
    <section id="top" class="hero">
      <div class="wrap hero-in">
        <div class="hero-txt">
          <div class="eyebrow"><Layers3 :size="14" />{{ $t(" Toolkit · 内容创作与多平台互动工具") }}</div>
          <h1><span class="grad-text">{{ $t("从素材到作品") }}</span><br />{{ $t("创作、发布、互动一站完成") }}</h1>
          <p class="lead">{{ $t(" 素材采集与视频理解，AI / 数字人口播创作，多平台发布，互动工作台。 把整理素材、制作内容与发布后的账号互动放进同一套工具，按你的工作阶段继续。 ") }}</p>
          <div class="hero-btns">
            <a class="btn btn-primary btn-lg" @click="goCTA">{{ $t(loggedIn ? '进入工作台' : '开始内容创作') }} <ArrowRight :size="18" /></a>
            <a class="btn btn-ghost btn-lg" @click="goHash('desktop')"><Download :size="17" />{{ $t(" 客户端与版本说明") }}</a>
          </div>
          <ul class="hero-pts">
            <li><Check :size="15" /> <span>{{ $t("采集素材、提取对白，保留提示词与镜头参考") }}</span></li>
            <li><Check :size="15" /> <span>{{ $t("数字人配音对口型，AI 生成视频、配图与文案") }}</span></li>
            <li><Check :size="15" /> <span>{{ $t("桌面端管理发布与账号互动，任务和日志可查") }}</span></li>
          </ul>
        </div>

        <!-- 竖屏成片预览：素材未上传时降级成静态说明卡，不留黑框 -->
        <div class="hero-media">
          <div class="phone">
            <video v-if="heroOk" class="phone-video" :src="HERO_VIDEO" :poster="HERO_POSTER"
                   controls playsinline preload="metadata" @error="heroOk = false"
                   :aria-label="$t(&quot;数字人成片示例：AI 人物形象口播一段文案&quot;)">{{ $t(" 当前浏览器不支持内嵌播放，请更新浏览器后重试。 ") }}</video>
            <div v-else class="phone-ph">
              <UserSound :size="34" />
              <b>{{ $t("数字人成片预览") }}</b>
              <span>{{ $t("样片上传后自动显示") }}</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 事实条（不是营销数字，全部是产品里真实存在的机制） -->
    <div class="strip">
      <div class="wrap strip-in">
        <div><b>{{ $t("素材与理解") }}</b><span>{{ $t("采集、对白、镜头参考") }}</span></div>
        <div><b>{{ $t("AI / 数字人口播") }}</b><span>{{ $t("文案、配图、口播成片") }}</span></div>
        <div><b>{{ $t("多平台发布") }}</b><span>{{ $t("桌面客户端执行") }}</span></div>
        <div><b>{{ $t("互动工作台") }}</b><span>{{ $t("逐账号候选与任务管理") }}</span></div>
      </div>
    </div>

    <section id="workflow" class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("四步串起内容工作") }}</h2>
          <p>{{ $t("从一条素材开始，经过创作、发布，再回到账号互动。需要哪一步，就从对应入口开始。") }}</p>
        </div>
        <div class="grid grid-4">
          <a v-for="(step, i) in WORKFLOW" :key="step.title" :href="'#' + step.target"
             class="card feat workflow-card vivid-card" :class="'vc-' + color(i)">
            <div class="workflow-card-top"><span class="vtile" :class="'vt-' + step.color"><component :is="step.icon" :size="32" weight="fill" /></span><b>0{{ i + 1 }}</b></div>
            <h3>{{ $t(step.title) }}</h3><p>{{ $t(step.desc) }}</p><span class="workflow-hint">{{ $t(step.hint) }} <ArrowRight :size="14" /></span>
          </a>
        </div>
        <p class="workflow-menu">{{ $t("统一入口：工作台 · 素材采集 · 视频理解 · 数字人口播 · AI 创作 · 多平台发布 · 互动工作台") }}</p>
      </div>
    </section>

    <section id="collect" class="sec collect-sec">
      <div class="wrap">
        <div class="collect-head">
          <div>
            <span class="section-kicker"><Database :size="15" />{{ $t(" 素材采集 · 视频理解") }}</span>
            <h2>{{ $t("把素材和创作参考整理在一起") }}</h2>
            <p>{{ $t("在桌面端集中采集素材，按作者整理和批量处理；通过视频理解按需提取对白、生成提示词与镜头参考，再进入创作。") }}</p>
          </div>
        </div>
        <div class="collect-grid">
          <article v-for="p in COLLECT_PLATFORMS" :key="p.name" class="collect-card">
            <span class="platform-logos" aria-hidden="true">
              <img v-for="id in p.logos.filter(id => PLATFORM_LOGO[id])" :key="id" class="platform-logo" :src="PLATFORM_LOGO[id]" alt="" width="56" height="56" />
            </span>
            <div><h3>{{ $t(p.name) }}</h3><p>{{ $t(p.desc) }}</p></div>
          </article>
        </div>
        <p class="platform-credit">{{ $t("快手标志图片来源：快手网站（kuaishou.com）") }}</p>
        <div class="flow-line" :aria-label="$t(&quot;素材与理解能力&quot;)">
          <span>{{ $t("平台素材与本地视频") }}</span><ArrowRight :size="16" />
          <span>{{ $t("对白与内容梳理") }}</span><ArrowRight :size="16" />
          <span>{{ $t("提示词与镜头参考") }}</span><ArrowRight :size="16" />
          <span>{{ $t("进入 AI / 数字人口播创作") }}</span>
        </div>
        <div class="grid grid-3" style="margin-top: 24px">
          <article class="card feat vivid-card vc-blue"><h3>{{ $t("Web：轻量视频理解") }}</h3><p>{{ $t("按需选择原文对白、整体视频提示词、主要镜头参考。云端模型直接理解视频，无需安装本地处理工具。") }}</p></article>
          <article class="card feat vivid-card vc-green"><h3>{{ $t("APP：随时提取灵感") }}</h3><p>{{ $t("与 Web 使用相同的云端理解方式，自由选择所需结果；需要更完整的分镜与动作分析，可转到 Desktop。") }}</p></article>
          <article class="card feat vivid-card vc-purple"><h3>{{ $t("Desktop：完整分析") }}</h3><p>{{ $t("本地处理视频，提取对白、分镜、表情动作和可编辑的生成提示词。官方模式无需自带 Key，也可选择 CYOK。") }}</p></article>
        </div>
        <p class="desk-cta-hint">{{ $t("功能按需选择，只运行对应阶段；报价在开始前展示。Web / APP 的主要镜头参考不提供精确切镜时间。") }}</p>
      </div>
    </section>

    <section id="publish" class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("内容做好后，继续发布与互动") }}</h2><p>{{ $t("两个独立入口，让发布任务和账号互动各有清楚的操作位置。") }}</p></div>
        <div class="grid grid-2 delivery-grid">
          <article class="card feat vivid-card vc-amber">
            <div class="vtile vt-amber"><Send :size="32" weight="fill" /></div>
            <h3>{{ $t("多平台发布") }}</h3>
            <p>{{ $t("在桌面客户端管理发布账号，组织待发布内容并查看任务结果。具体平台与内容类型以客户端当前版本为准。") }}</p>
            <ul class="delivery-list"><li>{{ $t("账号管理与发布任务集中查看") }}</li><li>{{ $t("本机执行，需要相应平台登录状态") }}</li><li>{{ $t("网页端提供说明与客户端指引") }}</li></ul>
          </article>
          <article id="engagement" class="card feat vivid-card vc-rose">
            <div class="vtile vt-rose"><MessageSquare :size="32" weight="fill" /></div>
            <h3>{{ $t("多平台评论 ") }}<span class="release-tag">Windows · VIP</span></h3>
            <p>{{ $t("管理账号，为每个账号生成、编辑评论，点击一次「立即执行」即可提交。任务与日志显示逐账号结果。") }}</p>
            <ul class="delivery-list"><li>{{ $t("今日头条 / 小红书 / 抖音 / 快手 / 哔哩哔哩：评论已开放") }}</li><li>{{ $t("点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准") }}</li><li>{{ $t("每个平台默认 1 个账号；每 10 元为每个平台各增加 1 个永久名额，可叠加") }}</li><li>{{ $t("任务中心按新到旧显示最近 30 条，每页 10 条、最多 3 页") }}</li></ul>
          </article>
        </div>
        <div class="release-note"><ListChecks :size="18" /><p><b>{{ $t("版本与使用范围：") }}</b>{{ $t("评论需要有效 VIP 及包含评论工作台的 Windows 版本，下载版本以发布说明为准。网页端提供引导；macOS 与 Android 暂不支持评论工作台。大量账号请添加客服微信咨询。") }}<a :href="$localePath('/help/desktop.html#engagement')">{{ $t("查看评论与账号名额说明 ") }}<ArrowRight :size="14" /></a></p></div>
      </div>
    </section>

    <!-- 数字人样片：完整流程中的创作示例 -->
    <section v-if="shcList.length" id="showcase" class="sec">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("数字人口播，先看成片效果") }}</h2>
          <p>{{ $t("下面每一条都是用本平台真实合成的，出镜形象均由 AI 生成，全程没有真人拍摄。") }}</p>
        </div>

        <div v-if="shcAny" class="shc-grid">
          <figure v-for="s in shcList" :key="s.key" class="shc-item">
            <div class="shc-media">
              <video :src="s.video" :poster="s.poster" controls playsinline preload="metadata"
                     @error="onShcError(s.key)" :aria-label="$t(s.title) + ' ' + $t('数字人成片示例')"></video>
            </div>
            <figcaption>
              <span class="shc-tag" :class="'st-' + s.tone">{{ $t(s.tag) }}</span>
              <b>{{ $t(s.title) }}</b>
              <em>{{ $t(s.note) }}</em>
            </figcaption>
          </figure>
        </div>

        <!-- 四条样片都还没上传时的占位：讲清楚这里将要放什么，不显示空白 -->
        <div v-else class="shc-empty">
          <div class="shc-empty-ic"><Film :size="26" /></div>
          <b>{{ $t("样片正在制作中") }}</b>
          <p>{{ $t("这里会放真实合成的数字人成片：AI 人物出镜、同形象换文案、一张图出镜各一条。") }}</p>
          <a class="btn btn-primary" @click="goCTA">{{ $t("先自己生成一条试试 ") }}<ArrowRight :size="16" /></a>
        </div>
      </div>
    </section>

    <!-- 三步：全部针对数字人具体化 -->
    <section id="how" class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("数字人口播，三步出片") }}</h2>
          <p>{{ $t("形象、文案、音色，凑齐这三样就能合成。形象只用给一次，之后每条片只换文案。") }}</p>
        </div>
        <div class="grid grid-3 steps">
          <div v-for="(s, i) in DH_STEPS" :key="s.title" class="step">
            <div class="step-no">{{ i + 1 }}</div>
            <div class="step-ic"><component :is="s.icon" :size="20" /></div>
            <h3>{{ $t(s.title) }}</h3>
            <p>{{ $t(s.desc) }}</p>
            <div class="step-hint">{{ $t(s.hint) }}</div>
          </div>
        </div>

        <ul class="safe-row">
          <li v-for="s in SECURITY" :key="s.title" class="safe-item">
            <span class="safe-ic"><component :is="s.icon" :size="16" /></span>
            <span class="safe-txt"><b>{{ $t(s.title) }}</b><em>{{ $t(s.desc) }}</em></span>
          </li>
        </ul>
      </div>
    </section>

    <!-- 为什么效果好 -->
    <section id="why" class="sec">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("为什么用它做数字人") }}</h2>
          <p>{{ $t("不只是能对上口型——形象、声音、文案、费用这四件事都替你解决了。") }}</p>
        </div>
        <div class="grid grid-3">
          <div v-for="(f, i) in DH_WHY" :key="f.title" class="card feat vivid-card" :class="'vc-' + color(i)">
            <div class="vtile" :class="'vt-' + color(i)"><component :is="f.icon" :size="32" weight="fill" /></div>
            <h3>{{ $t(f.title) }}</h3>
            <p>{{ $t(f.desc) }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- 用来做什么 -->
    <section id="scenes" class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("大家拿它做什么") }}</h2>
          <p>{{ $t("共同点是「同一个人要反复说不同的话」——这正是数字人最省事的场景。") }}</p>
        </div>
        <div class="grid grid-4 scenes">
          <div v-for="s in DH_SCENES" :key="s.title" class="card scene">
            <div class="scene-ic"><component :is="s.icon" :size="20" /></div>
            <h3>{{ $t(s.title) }}</h3>
            <p>{{ $t(s.desc) }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- AI 创作工具与现有演示素材 -->
    <section id="more" class="sec">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("AI 创作，让内容有更多表达") }}</h2>
          <p>{{ $t("生成视频与配图、处理产品图、打磨选题与口播稿；视频理解从独立入口使用。网页端按量计费，费用在任务开始前说明。") }}</p>
        </div>
        <div class="chips">
          <div v-for="a in AI_TOOLS" :key="a.name" class="chip">
            <span class="chip-ic"><component :is="a.icon" :size="16" /></span>
            <span class="chip-txt"><b>{{ $t(a.name) }}</b><em>{{ $t(a.desc) }}</em></span>
          </div>
        </div>

        <div class="sub-head">
          <h3>{{ $t("文案提取支持的平台") }}</h3>
          <p>{{ $t("粘贴分享链接即可把视频口播提取成文字，持续扩展更多平台。") }}</p>
        </div>
        <div class="plat-row">
          <span v-for="t in tools" :key="t.id" class="plat">
            <img v-if="PLATFORM_LOGO[t.id]" class="plat-logo" :src="PLATFORM_LOGO[t.id]" alt="" width="24" height="24" />
            {{ $t(cardName(t)) }}
          </span>
        </div>


      </div>
    </section>

    <!-- 桌面客户端 -->
    <section id="desktop" class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("客户端与版本说明") }}</h2>
          <p><b>{{ $t("「全平台VIP」专享") }}</b>{{ $t("：在电脑上跑数字人合成与 AI 创作的长任务、批量任务， 并可用 CYOK 绑定你自己的模型 Key，调用与费用走你的云账户。") }}</p>
        </div>
        <div v-if="DESK_SHOTS.length" class="desk-show">
          <div class="desk-nav" role="tablist" :aria-label="$t(&quot;桌面客户端功能截图&quot;)">
            <button v-for="(s, i) in DESK_SHOTS" :key="s.key" type="button" role="tab"
                    :class="['desk-nav-item', { on: deskActive === i }]"
                    :aria-selected="deskActive === i"
                    @mouseenter="deskActive = i" @focus="deskActive = i" @click="deskActive = i">
              <b>{{ $t(s.title) }}</b>
              <span>{{ $t(s.desc) }}</span>
            </button>
          </div>
          <figure class="desk-stage">
            <div class="shot-bar" aria-hidden="true">
              <span></span><span></span><span></span>
              <div class="shot-url">{{ $t(DESK_SHOTS[deskActive].tab) }}</div>
            </div>
            <div class="desk-stage-img">
              <img v-for="(s, i) in DESK_SHOTS" :key="s.key" :src="s.img" :alt="$t(s.alt)"
                   :class="{ on: deskActive === i }" loading="lazy" />
            </div>
          </figure>
        </div>

        <div class="desk-cta">
          <div class="desk-dl-row">
            <a v-for="d in DESKTOP_DOWNLOADS" :key="d.key" :href="d.url" download
               :class="['btn', d.primary ? 'btn-primary' : 'btn-outline']">
              <component :is="d.icon" :size="16" /> {{ $t(d.label) }}
            </a>
          </div>
          <span class="desk-cta-hint"><b>{{ $t("下载版本以发布说明为准。") }}</b>{{ $t("多平台评论需要包含评论工作台的 Windows 版本及有效 VIP；点赞、收藏、关注按平台能力提供，具体支持情况以客户端为准。") }}</span>
          <span class="desk-cta-hint">{{ $t("各端功能不同：互动工作台面向 Windows，macOS 与 Android 暂不支持；Mac 安装包仅支持 Apple M 系列芯片。") }}</span>
          <span class="desk-cta-hint">{{ $t("当前桌面前端界面预览；具体功能与版本以发布说明为准。") }}</span>
          <span class="desk-cta-hint">{{ $t("下载免费，使用需开通全平台VIP（免费版不支持客户端）") }}</span>
          <span class="desk-cta-hint"><b>{{ $t("桌面端") }}</b>{{ $t("的视频理解与 AI 创作可用官方代理模式，无需自带 Key；选择 CYOK 时，调用与费用走自己的阿里云百炼账号。") }}<a class="reg-link" :href="ALIYUN_REGISTER_URL" target="_blank" rel="noopener">{{ $t("需要自带 Key？注册阿里云账号") }}</a></span>
          <span class="desk-cta-hint"><b>{{ $t("Android 版") }}</b>{{ $t("的 AI 生成全部在云端完成、按量扣平台余额，不需要自己准备任何 Key。") }}</span>
        </div>
      </div>
    </section>

    <!-- 定价 -->
    <section id="pricing" class="sec">
      <div class="wrap">
        <div class="sec-head">
          <h2>{{ $t("价格") }}</h2>
          <p>{{ $t("两套费用互相独立：会员解锁不限次的文案提取与桌面客户端；数字人合成按量计费，用多少扣多少。") }}</p>
        </div>

        <!-- 数字人计费单列说明：旧版只写「按量计费」，用户看不出贵不贵 -->
        <div class="bill-card">
          <div class="bill-head">
            <span class="bill-ic"><UserSound :size="18" /></span>
            <h3>{{ $t("数字人合成怎么算钱") }}</h3>
          </div>
          <ul class="bill-list">
            <li><Check :size="15" /> <span><b>{{ $t("配音") }}</b>{{ $t("：按文案字数计费。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("对口型") }}</b>{{ $t("：按成片实际秒数计费（成片时长 ≈ 配音时长），有最低收费。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("点合成前会弹窗") }}</b>{{ $t("写清「配音 ¥X + 对口型 ¥Y = 合计约 ¥Z」和当前余额，确认后才扣。") }}</span></li>
            <li><Check :size="15" /> <span><b>{{ $t("合成失败自动全额退回") }}</b>{{ $t("钱包余额，不用找客服。") }}</span></li>
          </ul>
          <p class="bill-note">{{ $t("具体单价以工作台价目表为准，登录后从「数字人口播」进入可查看实时报价。") }}</p>
        </div>

        <PricingPlans />
        <div class="pricing-more">
          <a class="btn btn-ghost" @click="router.push('/pricing')">{{ $t("打开独立价格页 ") }}<ArrowRight :size="16" /></a>
          <a v-if="loggedIn" class="btn btn-vip" @click="goVip"><Crown :size="16" />{{ $t(" 开通全平台VIP") }}</a>
        </div>
      </div>
    </section>

    <!-- FAQ -->
    <section id="faq" class="sec sec-alt">
      <div class="wrap">
        <div class="sec-head"><h2>{{ $t("常见问题") }}</h2></div>
        <div class="faq-grid">
          <el-collapse>
            <el-collapse-item v-for="(item, i) in FAQ" :key="i" :title="$t(item.q)" :name="i">
              <div class="faq-a">{{ $t(item.a) }}</div>
              <a v-if="item.linkUrl" class="faq-link" :href="item.linkUrl" target="_blank" rel="noopener">
                {{ $t(item.linkText) }} <ArrowRight :size="14" />
              </a>
            </el-collapse-item>
          </el-collapse>
        </div>
      </div>
    </section>

    <!-- 结尾 CTA -->
    <section class="cta">
      <div class="wrap cta-in">
        <h2>{{ $t("从下一条素材，开始你的内容工作") }}</h2>
        <p>{{ $t("在网页端开始理解与创作，按需转到桌面客户端完成发布。") }}</p>
        <a class="btn btn-primary btn-lg" @click="goCTA">{{ $t(loggedIn ? '进入工作台' : '注册并开始创作') }} <ArrowRight :size="18" /></a>
      </div>
    </section>

    <!-- 页脚 -->
    <footer class="foot">
      <div class="wrap foot-in">
        <div class="foot-brand">
          <div class="fb-name">{{ $t(brand) }}</div>
          <p>{{ $t("素材采集与视频理解 → AI / 数字人口播创作 → 多平台发布 → 互动工作台。各端与版本的可用范围见功能说明。") }}</p>
        </div>
        <div class="foot-col">
          <h4>{{ $t("产品") }}</h4>
          <a @click="goHash('showcase')">{{ $t("样片") }}</a>
          <a @click="goHash('workflow')">{{ $t("创作流程") }}</a>
          <a @click="goHash('publish')">{{ $t("多平台发布") }}</a>
          <a @click="goHash('engagement')">{{ $t("互动工作台") }}</a>
          <a @click="router.push('/pricing')">{{ $t("价格") }}</a>
        </div>
        <div class="foot-col">
          <h4>{{ $t("支持") }}</h4>
          <a :href="$localePath('/help/')">{{ $t("帮助中心") }}</a>
          <a @click="goHash('faq')">{{ $t("常见问题") }}</a>
          <a @click="router.push('/login')">{{ $t("登录 / 注册") }}</a>
          <a :href="$localePath('/open-platform')">{{ $t("开放平台") }}</a>
          <a :href="ALIYUN_REGISTER_URL" target="_blank" rel="noopener">{{ $t("注册阿里云账号") }}</a>
        </div>






      </div>
      <div class="foot-bottom">© 2026 {{ $t(brand) }}{{ $t(" · 请遵守各平台内容使用规范，数字人形象须为本人或已获授权 / AI 生成") }}</div>
    <ContactSupport v-if="locale === 'en'" /></footer>
  </div>
</template>

<style scoped>
.lp { background: var(--color-fill-white); color: var(--color-text-secondary); }
.wrap { max-width: 1120px; margin: 0 auto; padding: 0 24px; }

/* 按钮 */
.btn { display: inline-flex; align-items: center; gap: 6px; height: 40px; padding: 0 18px;
  border-radius: var(--radius-m); font-size: var(--font-size-body); font-weight: 600; cursor: pointer;
  white-space: nowrap; transition: all .15s; border: 1px solid transparent; }
.btn-lg { height: 46px; padding: 0 24px; font-size: var(--font-size-body); }
.btn-primary { background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow); }
.btn-primary:hover { filter: brightness(1.06); transform: translateY(-1px); }
.btn-ghost { color: var(--color-text-primary); background: transparent; }
.btn-ghost:hover { background: var(--color-list-hover); }
.btn-vip { background: #fff; border-color: var(--color-border-secondary); color: var(--color-text-brand); }
.btn-vip:hover { background: var(--color-selected-bg); }
.btn-outline { color: var(--color-text-primary); background: var(--color-bg-container, #fff);
  border-color: var(--color-border, #e5e7eb); }
.btn-outline:hover { background: var(--color-list-hover); transform: translateY(-1px); }

/* 顶部导航 */
.nav { position: sticky; top: 0; z-index: 20; background: var(--color-fill-white);
  border-bottom: 1px solid var(--color-border-primary); }
.nav-in { height: 64px; display: flex; align-items: center; gap: 24px; }
.logo { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); cursor: pointer; }
.links { display: flex; gap: 22px; flex: 1; }
.links a { color: var(--color-text-secondary); cursor: pointer; font-size: var(--font-size-body); }
.links a:hover { color: var(--color-text-primary); }
.nav-cta { display: flex; gap: 10px; }

/* Hero */
.hero { padding: 72px 0 56px; background:
  radial-gradient(900px 420px at 82% -12%, #eaf3ff 0%, transparent 62%),
  radial-gradient(760px 380px at 6% 0%, #dbeafe 0%, transparent 58%),
  var(--grad-page); }
.hero-in { display: grid; grid-template-columns: 1.15fr .85fr; gap: 48px; align-items: center; }
.eyebrow { display: inline-flex; align-items: center; gap: 6px; font-size: var(--font-size-meta); font-weight: 600;
  color: #2563eb; background: #edf5ff; border: 1px solid #e9d5ff; border-color: #dce8f6;
  padding: 5px 14px; border-radius: var(--radius-pill); margin-bottom: 18px; }
.hero h1 { font-size: var(--font-size-display); line-height: 1.18; color: var(--color-text-primary); font-weight: 700; margin: 0 0 16px; }
.lead { font-size: var(--font-size-body); line-height: 1.75; color: var(--color-text-secondary); margin: 0 0 24px; max-width: 540px; }
.hero-btns { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
.hero-pts { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 9px; }
.hero-pts li { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.hero-pts li :deep(svg) { color: var(--color-success-normal); flex-shrink: 0; }

/* 四步流程与发布互动说明复用全站卡片和渐变 token。 */
.workflow-card { display: flex; flex-direction: column; text-decoration: none; }
.workflow-card-top { display: flex; align-items: center; justify-content: space-between; }
.workflow-card-top > b { color: var(--color-text-tertiary); font-size: var(--font-size-section-title); font-variant-numeric: tabular-nums; }
.workflow-hint { display: inline-flex; align-items: center; gap: 8px; margin-top: auto; padding-top: 20px; color: var(--color-text-secondary); font-size: var(--font-size-meta); }
.workflow-menu { margin: 24px 0 0; text-align: center; color: var(--color-text-tertiary); font-size: var(--font-size-meta); line-height: 1.8; }
.delivery-list { margin: 16px 0 0; padding-left: 20px; color: var(--color-text-secondary); font-size: var(--font-size-body); line-height: 1.8; }
.release-tag { display: inline-block; margin-left: 4px; padding: 3px 8px; border-radius: var(--radius-pill); font-size: var(--font-size-meta); font-weight: 600; color: var(--color-warning-normal); background: var(--color-warning-bg); vertical-align: middle; }
.release-note { display: flex; align-items: flex-start; gap: 12px; margin-top: 24px; padding: 24px; border-radius: var(--radius-lg); background: var(--color-info-bg); color: var(--color-text-secondary); }
.release-note > svg { flex-shrink: 0; margin-top: 3px; color: var(--color-info-normal); }
.release-note p { margin: 0; font-size: var(--font-size-body); line-height: 1.8; }
.release-note a { display: inline-flex; align-items: center; gap: 4px; margin-left: 8px; color: var(--color-info-normal); }
.workflow-card:focus-visible { outline: 2px solid var(--color-info-normal); outline-offset: 4px; }

/* 多平台采集：首页第二屏，直接说明平台覆盖和完整工作流 */
.collect-sec { background: #fff; }
.collect-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 32px; margin-bottom: 28px; }
.collect-head > div { max-width: 720px; }
.section-kicker { display: inline-flex; align-items: center; gap: 7px; margin-bottom: 10px;
  color: var(--color-text-brand); font-size: var(--font-size-meta); font-weight: 600; }
.collect-head h2 { margin: 0 0 10px; color: var(--color-text-primary); font-size: var(--font-size-section-title); line-height: 1.3;  font-weight: 700; }
.collect-head p { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-size-body); line-height: 1.75; }
.collect-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.collect-card { display: flex; align-items: flex-start; gap: 14px; padding: 20px;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-lg); background: var(--color-fill-white);
  box-shadow: 0 8px 24px rgba(16, 24, 40, .04); }
/* 平台真实 Logo：56px 容器、保持原色与比例，不重染不裁切 */
.platform-logos { display: inline-flex; gap: 8px; flex: none; }
.platform-logo { width: 56px; height: 56px; object-fit: contain; border-radius: 14px; background: #fff;
  border: 1px solid var(--color-border-primary); }
.collect-card h3 { margin: 1px 0 6px; color: var(--color-text-primary); font-size: var(--font-size-card-title); }
.collect-card p { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-size-meta); line-height: 1.65; }
.flow-line { display: flex; align-items: center; justify-content: center; gap: 14px; margin-top: 24px; padding: 16px 20px;
  border-radius: var(--radius-lg); background: var(--grad-page); color: var(--color-text-secondary); font-size: var(--font-size-meta); }
.flow-line span { display: inline-flex; align-items: center; gap: 7px; }
.flow-line b { color: var(--color-text-brand); font-variant-numeric: tabular-nums; }

/* Hero 竖屏成片预览 */
.hero-media { display: flex; justify-content: center; }
.phone { width: 100%; max-width: 300px; aspect-ratio: 9 / 16; border-radius: 22px; overflow: hidden;
  background: #0b1020; border: 1px solid var(--color-border-secondary);
  box-shadow: 0 18px 40px rgba(16, 24, 40, .16); }
.phone-video { display: block; width: 100%; height: 100%; object-fit: cover; background: #0b1020; }
.phone-ph { width: 100%; height: 100%; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 8px; text-align: center; padding: 24px;
  background: linear-gradient(160deg, #edf5ff 0%, #f8fbff 100%); color: var(--color-text-tertiary); }
.phone-ph :deep(svg) { color: #9333ea; }
.phone-ph b { font-size: var(--font-size-body); color: var(--color-text-primary); font-weight: 600; }
.phone-ph span { font-size: var(--font-size-meta); }

/* 事实条 */
.strip { border-top: 1px solid var(--color-border-primary); border-bottom: 1px solid var(--color-border-primary);
  background: var(--color-fill-primary); }
.strip-in { display: grid; grid-template-columns: repeat(4, 1fr); }
.strip-in > div { padding: 22px 12px; text-align: center; border-right: 1px solid var(--color-border-primary); }
.strip-in > div:last-child { border-right: none; }
.strip-in b { display: block; font-size: var(--font-size-card-title); color: var(--color-text-primary); font-weight: 600; }
.strip-in span { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }

/* 区块通用 */
.sec { padding: 72px 0; }
.sec-alt { background: var(--color-fill-primary); }
.sec-head { text-align: center; max-width: 660px; margin: 0 auto 40px; }
.sec-head h2 { font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); margin: 0 0 10px; }
.sec-head p { font-size: var(--font-size-body); line-height: 1.7; color: var(--color-text-tertiary); margin: 0; }
.sub-head { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; margin: 44px 0 20px;
  padding-top: 28px; border-top: 1px solid var(--color-border-primary); }
.sub-head h3 { font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary); margin: 0; }
.sub-head p { font-size: var(--font-size-body); color: var(--color-text-tertiary); margin: 0; }
.grid { display: grid; gap: 20px; }
.grid-2 { grid-template-columns: repeat(2, 1fr); }
.grid-3 { grid-template-columns: repeat(3, 1fr); }
.grid-4 { grid-template-columns: repeat(4, 1fr); }
.card { background: #fff; border: 1px solid var(--color-border-primary); border-radius: var(--radius-lg); padding: 24px; }

/* 样片墙：列数跟着条数走（auto-fit）。最小 180px 是按「桌面 1120 容器放得下 5 条」定的
   （5×180 + 4×20 = 980 < 1072）；再多会自动折行，窄屏逐级降到 1 列。
   上限不能写成固定值（曾写过 minmax(180px,260px)）：max 是定长时浏览器按 max 算列数，
   floor(1092/280)=3 列，第 4 格就被挤到第二行。这里保持 1fr 让列数按 min 算（5 列），
   再用 .shc-item 的 max-width 防止格数少时把 9:16 竖屏拉成巨型竖条
   （2 格时 1fr 会各占 526px → 高近 935px）。 */
.shc-grid { display: grid; gap: 20px; justify-content: center;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
.shc-item { margin: 0; max-width: 300px; justify-self: center; width: 100%; }
.shc-media { border-radius: var(--radius-lg); overflow: hidden; background: #0b1020;
  border: 1px solid var(--color-border-secondary); box-shadow: 0 2px 8px rgba(16, 24, 40, .06); }
.shc-media video { display: block; width: 100%; aspect-ratio: 9 / 16; object-fit: cover; background: #0b1020; }
.shc-item figcaption { display: flex; flex-direction: column; gap: 6px; padding: 12px 2px 0; }
.shc-tag { align-self: flex-start; font-size: var(--font-size-meta); font-weight: 600; padding: 2px 10px;
  border-radius: var(--radius-pill); }
.st-blue { color: #1d4ed8; background: #dbeafe; }
.st-green { color: #2f7613; background: #dcfce7; }
.st-purple { color: #7e22ce; background: #f3e8ff; }
.st-amber { color: #af7b0b; background: #fef3c7; }
.st-rose { color: #b53333; background: #ffe4e6; }
.st-indigo { color: #4338ca; background: #e0e7ff; }
.shc-item figcaption b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.shc-item figcaption em { font-size: var(--font-size-meta); line-height: 1.55; color: var(--color-text-tertiary); font-style: normal; }

/* 样片未上传时的占位 */
.shc-empty { max-width: 560px; margin: 0 auto; text-align: center; padding: 48px 24px;
  border: 1px dashed var(--color-border-secondary); border-radius: var(--radius-lg);
  background: var(--color-fill-primary); display: flex; flex-direction: column; align-items: center; gap: 10px; }
.shc-empty-ic { display: inline-flex; align-items: center; justify-content: center; width: 56px; height: 56px;
  border-radius: var(--radius-lg); background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow); }
.shc-empty b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.shc-empty p { font-size: var(--font-size-body); line-height: 1.7; color: var(--color-text-tertiary); margin: 0 0 8px; }

/* 步骤 */
.steps .step { position: relative; background: #fff; border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg); padding: 24px; }
.step-no { position: absolute; top: 18px; right: 20px; font-size: var(--font-size-page-title); font-weight: 600; color: var(--color-border-secondary); }
.step-ic { display: inline-flex; align-items: center; justify-content: center; width: 42px; height: 42px;
  border-radius: var(--radius-m); background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow); }
.step h3 { font-size: var(--font-size-card-title); color: var(--color-text-primary); margin: 14px 0 8px; }
.step p { font-size: var(--font-size-body); color: var(--color-text-tertiary); margin: 0; line-height: 1.65; }
.step-hint { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--color-border-primary);
  font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); }

/* 安全条 */
.safe-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 18px 24px;
  list-style: none; margin: 32px 0 0; padding: 24px 0 0; border-top: 1px solid var(--color-border-primary); }
.safe-item { display: flex; align-items: flex-start; gap: 10px; }
.safe-ic { display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px;
  flex-shrink: 0; border-radius: var(--radius-m); background: var(--grad-primary); color: #fff;
  box-shadow: var(--grad-shadow); }
.safe-txt { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.safe-txt b { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); }
.safe-txt em { font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); font-style: normal; }

/* 为什么好（彩色卡） */
.feat h3 { font-size: var(--font-size-card-title); color: var(--color-text-primary); margin: 14px 0 8px; }
.feat p { font-size: var(--font-size-body); line-height: 1.65; color: var(--color-text-tertiary); margin: 0; }

/* 场景卡 */
.scene-ic { display: inline-flex; align-items: center; justify-content: center; width: 40px; height: 40px;
  border-radius: var(--radius-m); background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow); }
.scene h3 { font-size: var(--font-size-card-title); color: var(--color-text-primary); margin: 14px 0 8px; }
.scene p { font-size: var(--font-size-meta); line-height: 1.65; color: var(--color-text-tertiary); margin: 0; }

/* 更多能力：小尺寸 chip，明确低于数字人的视觉权重 */
.chips { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; }
.chip { display: flex; align-items: flex-start; gap: 10px; padding: 14px;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-m); background: #fff; }
.chip-ic { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px;
  flex-shrink: 0; border-radius: 8px; background: var(--color-fill-primary); color: var(--color-text-secondary); }
.chip-txt { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.chip-txt b { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); }
.chip-txt em { font-size: var(--font-size-meta); line-height: 1.5; color: var(--color-text-tertiary); font-style: normal; }

/* 支持平台：一行标签，不再是四张大卡 */
.plat-row { display: flex; flex-wrap: wrap; gap: 10px; }
.platform-mini-logo { width: 20px; height: 20px; object-fit: contain; }
.plat { display: inline-flex; align-items: center; gap: 7px; padding: 8px 14px;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-pill);
  background: #fff; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.plat :deep(svg) { color: var(--color-text-brand); }
.plat-logo { width: 24px; height: 24px; object-fit: contain; border-radius: 6px; flex: none; }

/* 宣传片 */
.promo { max-width: 860px; margin: 0 auto; border-radius: var(--radius-lg); overflow: hidden;
  border: 1px solid var(--color-border-secondary); background: #0b1020; box-shadow: var(--shadow-top); }
.promo-video { display: block; width: 100%; aspect-ratio: 16 / 9; height: auto; background: #0b1020; }

/* 桌面客户端 */
.shot-bar { height: 34px; display: flex; align-items: center; gap: 7px; padding: 0 12px;
  background: var(--color-fill-primary); border-bottom: 1px solid var(--color-border-primary); }
.shot-bar > span { width: 9px; height: 9px; border-radius: 50%; background: var(--primitive-gray-4); }
.shot-url { margin-left: 8px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); background: #fff;
  border: 1px solid var(--color-border-secondary); border-radius: 6px; padding: 2px 10px; }
.desk-show { display: grid; grid-template-columns: minmax(0, 300px) minmax(0, 1fr); gap: 24px;
  max-width: 1020px; margin: 0 auto; align-items: start; }
.desk-nav { display: flex; flex-direction: column; gap: 8px; }
.desk-nav-item { display: block; width: 100%; text-align: left; cursor: pointer;
  padding: 14px 16px; border-radius: var(--radius-m); border: 1px solid transparent;
  background: transparent; font: inherit; transition: background .16s ease, border-color .16s ease; }
.desk-nav-item b { display: block; font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-secondary); }
.desk-nav-item span { display: block; margin-top: 4px; font-size: var(--font-size-meta); line-height: 1.55;
  color: var(--color-text-tertiary); }
.desk-nav-item:hover { background: #fff; }
.desk-nav-item.on { background: #fff; border-color: var(--color-border-secondary);
  box-shadow: 0 2px 8px rgba(16, 24, 40, .06); }
.desk-nav-item.on b { color: var(--color-text-primary); }
.desk-stage { margin: 0; background: #fff; border: 1px solid var(--color-border-secondary);
  border-radius: var(--radius-lg); overflow: hidden; box-shadow: var(--shadow-top); }
.desk-stage-img { position: relative; width: 100%; aspect-ratio: 16 / 10; background: #fff; }
.desk-stage-img img { position: absolute; inset: 0; width: 100%; height: 100%;
  object-fit: contain; object-position: center top; opacity: 0; transition: opacity .22s ease; }
.desk-stage-img img.on { opacity: 1; }
@media (prefers-reduced-motion: reduce) { .desk-stage-img img { transition: none; } }
.skill-entry { padding:24px; margin-top:24px; }
.skill-entry p { color:var(--color-text-secondary); line-height:1.7; }
.desk-cta { display: flex; flex-direction: column; align-items: center; gap: 10px; margin-top: 32px; }
.desk-dl-row { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; }
@media (max-width: 560px) { .desk-dl-row { flex-direction: column; width: 100%; }
  .desk-dl-row .btn { width: 100%; justify-content: center; } }
.desk-cta-hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); text-align: center; }

/* 定价：数字人计费说明卡 */
.bill-card { max-width: 760px; margin: 0 auto 32px; background: #fff;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-lg); padding: 24px; }
.bill-head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.bill-ic { display: inline-flex; align-items: center; justify-content: center; width: 38px; height: 38px;
  flex-shrink: 0; border-radius: var(--radius-m); background: var(--grad-primary); color: #fff;
  box-shadow: var(--grad-shadow); }
.bill-head h3 { font-size: var(--font-size-card-title); font-weight: 600; color: var(--color-text-primary); margin: 0; }
.bill-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 11px; }
.bill-list li { display: flex; align-items: flex-start; gap: 9px; font-size: var(--font-size-body); line-height: 1.65;
  color: var(--color-text-secondary); }
.bill-list li :deep(svg) { color: var(--color-success-normal); flex-shrink: 0; margin-top: 3px; }
.bill-list b { color: var(--color-text-primary); font-weight: 600; }
.bill-note { margin: 16px 0 0; padding-top: 14px; border-top: 1px solid var(--color-border-primary);
  font-size: var(--font-size-meta); line-height: 1.7; color: var(--color-text-tertiary); }
.pricing-more { display: flex; justify-content: center; gap: 12px; flex-wrap: wrap; margin-top: 28px; }

/* FAQ */
.faq-grid :deep(.el-collapse) {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px; align-items: start; border: none;
}
.faq-grid :deep(.el-collapse-item) {
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-m);
  background: var(--color-fill-white); overflow: hidden;
}
.faq-grid :deep(.el-collapse-item__header) {
  height: auto; min-height: 52px; line-height: 1.55; padding: 14px 16px;
  border-bottom: none; background: transparent; font-size: var(--font-size-body); font-weight: 600;
  color: var(--color-text-primary); align-items: flex-start;
}
.faq-grid :deep(.el-collapse-item__arrow) { margin-top: 2px; flex-shrink: 0; }
.faq-grid :deep(.el-collapse-item__wrap) { border-bottom: none; background: transparent; }
.faq-grid :deep(.el-collapse-item__content) { padding: 0 16px 16px; }
.faq-a { color: var(--color-text-secondary); line-height: 1.7; font-size: var(--font-size-meta); }
.faq-link { display: inline-flex; align-items: center; gap: 4px; margin-top: 10px;
  font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-brand); cursor: pointer; }
.faq-link:hover { text-decoration: underline; }

.reg-link { color: var(--color-text-brand); font-weight: 600; cursor: pointer; }
.reg-link:hover { text-decoration: underline; }

/* 结尾 CTA */
.cta { padding: 72px 0; background: var(--grad-page); }
.cta-in { text-align: center; }
.cta h2 { color: var(--color-text-primary); font-size: var(--font-size-page-title); font-weight: 700; margin: 0 0 10px; }
.cta p { color: var(--color-text-secondary); font-size: var(--font-size-body); margin: 0 0 24px; }
.cta .btn-primary { background: var(--grad-primary); color: #fff; }
.cta .btn-primary:hover { background: var(--grad-primary-hover); }

/* 页脚 */
.foot { background: var(--color-fill-primary); border-top: 1px solid var(--color-border-primary); padding: 48px 0 0; }
.foot-in { display: grid; grid-template-columns: 2fr 1fr 1fr 1.2fr; gap: 32px; padding-bottom: 32px; }
.fb-name { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text-primary); margin-bottom: 10px; }
.foot-brand p { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin: 0; max-width: 340px; line-height: 1.6; }
.foot-col h4 { font-size: var(--font-size-meta); color: var(--color-text-primary); margin: 0 0 12px; }
.foot-col a { display: block; font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-bottom: 9px; cursor: pointer; }
.foot-col a:hover { color: var(--color-text-primary); }
.foot-contact-note { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin: 0 0 8px; line-height: 1.6; }
.foot-mail { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-brand); word-break: break-all; }
.foot-mail:hover { text-decoration: underline; }
.foot-bottom { border-top: 1px solid var(--color-border-primary); padding: 18px 0; text-align: center;
  font-size: var(--font-size-meta); color: var(--color-text-tertiary); }

/* 响应式 */
@media (max-width: 1040px) {
  .links { display: none; }
}
@media (max-width: 900px) {
  .hero-in { grid-template-columns: 1fr; gap: 32px; }
  .hero-media { order: 2; }
  .grid-3, .grid-4, .safe-row { grid-template-columns: 1fr 1fr; }
  .shc-grid { grid-template-columns: 1fr 1fr; }
  .chips { grid-template-columns: repeat(3, 1fr); }
  .faq-grid :deep(.el-collapse) { grid-template-columns: 1fr 1fr; }
  .foot-in { grid-template-columns: 1fr 1fr; }
  .collect-grid { grid-template-columns: 1fr 1fr; }
  .flow-line { flex-wrap: wrap; }
}
@media (max-width: 640px) {
  .hero { padding: 48px 0 40px; }
  .hero h1 { font-size: var(--font-size-display); }
  /* 按钮：flex 子元素默认 min-width:auto，配上 white-space:nowrap 后，
     长中文按钮会以「一行放得下全部文字」为最小宽度，无视声明的 width。
     放开最小宽度并允许换行，高度改自适应。 */
  .btn { min-width: 0; white-space: normal; height: auto; min-height: 40px;
    padding: 9px 16px; text-align: center; }
  .btn-lg { min-height: 46px; padding: 12px 20px; font-size: var(--font-size-body); }
  /* 窄屏主 CTA 占满整行，符合拇指操作习惯 */
  .hero-btns { flex-direction: column; }
  .hero-btns .btn { width: 100%; justify-content: center; }
  .strip-in { grid-template-columns: 1fr 1fr; }
  .strip-in > div:nth-child(2) { border-right: none; }
  .grid-2, .grid-3, .grid-4, .safe-row { grid-template-columns: 1fr; }
  /* 手机端一行只放一条：9:16 竖屏两列时每格只有 157px 宽，人脸和口型都看不清，
     样片墙的意义就没了。单列铺满，一屏正好一条。
     .shc-item 的 300px 上限是给桌面防拉伸用的，这里要放开，否则会缩在中间一条。 */
  .shc-grid { grid-template-columns: 1fr; gap: 20px; }
  .shc-item { max-width: 100%; }
  .chips { grid-template-columns: 1fr 1fr; }
  .faq-grid :deep(.el-collapse) { grid-template-columns: 1fr; }
  .desk-show { grid-template-columns: 1fr; gap: 16px; }
  .desk-nav { flex-direction: row; overflow-x: auto; gap: 8px; padding-bottom: 4px; }
  .desk-nav-item { flex: 0 0 200px; }
  .sec { padding: 48px 0; }
  .sec-head h2 { font-size: var(--font-size-section-title);  font-weight: 700; }
  .foot-in { grid-template-columns: 1fr; }
  .collect-head { align-items: flex-start; flex-direction: column; gap: 18px; }
  .collect-head h2 { font-size: var(--font-size-section-title);  font-weight: 700; }
  .collect-grid { grid-template-columns: 1fr; }
  .flow-line { align-items: flex-start; flex-direction: column; }
  .flow-line > :deep(svg) { transform: rotate(90deg); margin-left: 20px; }
}
</style>
