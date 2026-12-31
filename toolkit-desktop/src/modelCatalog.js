import { t as translate } from './i18n/index.js'
// 文案优化「大模型」精选目录：给小白用的固定下拉（级别 + 参考价），不让用户手写 model_id。
// 价格为近似参考值（人民币/百万 tokens，输入价量级），仅供直观对比，实际以各平台官网实时价为准。
// 火山方舟「文案优化」需填账号自建的「推理接入点」ep-id（直接填模型名会 404）；DeepSeek / 阿里百炼给预置模型下拉。

export const LLM_CATALOG = {
  deepseek: {
    label: 'DeepSeek',
    base_url: 'https://api.deepseek.com/v1',
    models: [
      { level: '中级', id: 'deepseek-chat', price: '约 ¥1 / 百万tokens', tag: '便宜' },
      { level: '高级', id: 'deepseek-reasoner', price: '约 ¥4 / 百万tokens', tag: '中等' },
    ],
  },
  volcengine: {
    label: '火山方舟',
    base_url: 'https://ark.cn-beijing.volces.com/api/v3',
    // 火山方舟 chat 必须用「推理接入点」ep-id 作为 model（直接填模型名会 404）。
    // 故文案优化这档走 ep-id 输入，不给预置模型下拉。
    epid: true,
    models: [],
  },
  qwen: {
    label: '阿里百炼',
    base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    models: [
      { level: '初级', id: 'qwen-turbo', price: '约 ¥0.3 / 百万tokens', tag: '便宜' },
      { level: '中级', id: 'qwen-plus', price: '约 ¥0.8 / 百万tokens', tag: '中等' },
      { level: '高级', id: 'qwen-max', price: '约 ¥2.4 / 百万tokens', tag: '贵' },
    ],
  },
}

// 下拉选项的直白展示文本：如「中级 · qwen-plus（约 ¥0.8 / 百万tokens）」
export function modelOptionLabel(m) {
  return `${translate(m.level)} · ${m.id}（${translate(m.price)}）`
}

// 文案优化「大模型」暂时只对外开放「阿里百炼(qwen)」；DeepSeek / 火山方舟 的目录与逻辑
// 全部保留（LLM_CATALOG 不动），仅从对用户可见的下拉/设置里隐藏。以后要重新启用，把对应
// provider id 从 HIDDEN_LLM_PROVIDERS 里移除即可，各处消费代码（ModelKeysPanel / VideoRewrite）无需改动。
export const HIDDEN_LLM_PROVIDERS = ['deepseek', 'volcengine']

export const LLM_PROVIDERS = Object.entries(LLM_CATALOG)
  .filter(([id]) => !HIDDEN_LLM_PROVIDERS.includes(id))
  .map(([id, v]) => ({ id, label: v.label }))

// 网络「视频转文本」：统一走阿里云百炼（DashScope）异步「录音文件识别」——真·语音转文字。
// 文档：https://help.aliyun.com/zh/model-studio/non-realtime-speech-recognition-user-guide
// mode='asr'：桌面直连 /services/audio/asr/transcription（X-DashScope-Async），提交素材公网直链 →
//   轮询 → 拉 transcription_url JSON 取 transcripts[].text（实现见 localAsrCloud.js）。该接口支持
//   常见视频容器（mp4/mov/…，单文件 ≤2GB、≤12 小时），会自动提取音轨转写，直接传素材视频链接即可。
// keyName：本地加密 Key 名（qwen→key_qwen）。needUrl：需素材公网直链。custom：允许选「自定义…」手填 model id。
// 每档字段：langs 支持语种；require 采样率等硬性要求 + 适用场景；hints 该模型 language_hints 取值
//（不支持 language_hints 的档位不带 hints，请求里不发该参数，避免被拒）。
// ⚠️ 适配点：录音文件识别需在百炼控制台开通；价格为参考值（按音频时长计），以官网实时价为准。本地 Whisper 仍为默认档。
export const VIDEO_TO_TEXT = {
  bailian: {
    label: '阿里云百炼',
    keyName: 'qwen',        // 复用 key_qwen（与脚本生成 / 视频合成同一把）
    mode: 'asr',            // 桌面直连异步录音文件识别（语音转文字）
    needUrl: true,
    custom: true,
    models: [
      {
        level: '推荐', id: 'fun-asr', price: '约 ¥0.29/小时', tag: '最新大模型', tone: 'ai',
        langs: '中文（含川渝、粤语等方言）、英文',
        require: '任意采样率；识别最准，口播 / 带货 / 教程视频首选',
        hints: ['zh', 'en'],
      },
      {
        level: '多语种', id: 'paraformer-v2', price: '约 ¥0.29/小时', tag: '7 国语言', tone: 'info',
        langs: '中（含粤语）、英、日、韩、德、法、俄',
        require: '任意采样率；素材含外语或中外混说时选它',
        hints: ['zh'],
      },
      {
        level: '经典', id: 'paraformer-v1', price: '约 ¥0.29/小时', tag: '中英通用', tone: 'neutral',
        langs: '中文普通话、英文',
        require: '仅 16kHz 及以上采样率；普通话清晰口播的稳妥老款',
      },
    ],
  },
}

// 阿里云百炼(DashScope) 内置 Key：语音识别(fun-asr) / TTS / 视频合成 / 视频转文本 统一用平台提供的
// Key，用户无需自配。⚠️ 不再硬编码于此（打包 JS 解包即泄露、可被白嫖）——改为登录后从后端
// Platform calls use authenticated server endpoints.


export const ALIYUN_REGISTER_URL = 'https://www.aliyun.com/'

// 档位下拉里「自定义填写」这一项的哨兵值（选中后额外渲染一个输入框）。
export const VIDEO_MODEL_CUSTOM = '__custom__'

// 视频转文本服务商下拉（服务商级）。
export const VIDEO_PROVIDERS = Object.entries(VIDEO_TO_TEXT).map(([id, v]) => ({ id, label: v.label }))

// 视频转文本某档位的下拉展示文本：有价格时如「高 · 最准（约 ¥6 / 百万tokens）」，无价格则只显示「高 · 最准」。
export function videoModelLabel(m) {
  return m.price ? `${translate(m.level)} · ${translate(m.tag)}（${translate(m.price)}）` : `${translate(m.level)} · ${translate(m.tag)}`
}

// 数字人合成（对口型）走阿里云百炼 videoretalk 单模型（实现见 localVideoEdit.js），
// 不再有画质档位/字幕样式选择——原 VIDEO_EDIT_MODELS / SUBTITLE_STYLES 三档设计已随之移除。

// 文字转语音（TTS）+ 声音复刻：百炼 CosyVoice（实现见 localTts.js）。
// 用户录一段自己的声音 → 复刻出专属 voice_id → 文案用该音色合成语音 → 交 videoretalk 对口型。
// ⚠️ 硬约束：声音复刻的 target_model 必须与语音合成的 model 完全一致，故两处共用 TTS_MODEL。
// cosyvoice-v3.5-flash 支持声音复刻；若合成端不支持该模型，改 cosyvoice-v3.5-plus（同步改克隆）。
export const TTS_MODEL = 'cosyvoice-v3.5-flash'

// 网络语音识别（ASR）各平台可选的识别模型 id。用于「文字解析」网络档的第三个下拉。
export const ASR_CLOUD_MODELS = {
  dashscope: [
    { label: '通用 · paraformer-v2（推荐）', id: 'paraformer-v2' },
    { label: '通用 · paraformer-v1', id: 'paraformer-v1' },
  ],
  volcengine: [
    { label: '大模型 · bigmodel（推荐）', id: 'bigmodel' },
  ],
}

// ── AI 短视频·生成（万相：文生视频 / 图生视频 / 文生图 / 视频延长）───────────────────────
// 桌面直连阿里云百炼 DashScope 异步任务（X-DashScope-Async → 轮询 /tasks/{id}），实现见 localVideoGen.js。
// BYOK：复用同一把百炼 Key（key_qwen，与文案/语音同一把）；费用按所选模型走用户自己的阿里云账户。
// ✅ 已实证（2026-07-11 真实 Key 联调）：wanx2.1-t2v-turbo（output.video_url）、wanx2.1-t2i-turbo
//   （output.results[].url）、wanx2.1-imageedit（function=description_edit）均可用；plus 档 / i2v 同族
//   未逐一探测，报错时以百炼控制台「模型广场」为准。用户也可在下拉选「自定义…」手填 model id。
export const VIDEO_GEN_BASE = 'https://dashscope.aliyuncs.com/api/v1'
export const VIDEO_GEN_KEY = 'qwen' // 复用 key_qwen

// 文生视频（万相视频合成 video-synthesis）
export const T2V_MODELS = [
  { level: '旗舰', id: 'wanx2.1-t2v-plus', price: '电影级 · 较慢', tag: 'HappyHorse 级', tone: 'ai' },
  { level: '主力', id: 'wanx2.1-t2v-turbo', price: '均衡 · 较快', tag: '万相2.x', tone: 'info' },
]
// 图生视频（万相视频合成，input 带 img_url）
export const I2V_MODELS = [
  { level: '旗舰', id: 'wanx2.1-i2v-plus', price: '细节更好', tag: '图生视频', tone: 'ai' },
  { level: '主力', id: 'wanx2.1-i2v-turbo', price: '更快', tag: '图生视频', tone: 'info' },
]
// 文生图（万相图像合成 image-synthesis）
export const T2I_MODELS = [
  { level: '旗舰', id: 'wanx2.1-t2i-plus', price: '更精细', tag: '文生图', tone: 'ai' },
  { level: '主力', id: 'wanx2.1-t2i-turbo', price: '更快', tag: '文生图', tone: 'info' },
]

// 竖屏短视频常用分辨率（万相支持的尺寸随模型不同，取常见档；⚠️ 适配点：以模型文档为准）
export const GEN_VIDEO_SIZES = [
  { label: '竖屏 9:16（720×1280）', value: '720*1280' },
  { label: '横屏 16:9（1280×720）', value: '1280*720' },
  { label: '方形 1:1（960×960）', value: '960*960' },
]
export const GEN_IMAGE_SIZES = [
  { label: '竖屏 9:16（720×1280）', value: '720*1280' },
  { label: '横屏 16:9（1280×720）', value: '1280*720' },
  { label: '方形 1:1（1024×1024）', value: '1024*1024' },
]
// 文生视频时长档（秒）。2026-07-11 真实 Key 实证：duration=5 被 wanx2.1-t2v-turbo 接受；
// 万相 turbo 档支持 3~5 秒整数，8 秒会 InvalidParameter，故不提供。
export const GEN_DURATIONS = [3, 4, 5]

// 某生成档位的下拉展示文本：「旗舰 · HappyHorse 级（电影级 · 较慢）」
export function genModelLabel(m) {
  return m.price ? `${translate(m.level)} · ${translate(m.tag)}（${translate(m.price)}）` : `${translate(m.level)} · ${translate(m.tag)}`
}

// AI 图片编辑（万相图像编辑 image2image）。⚠️ 适配点：model id / function 取值以百炼文档为准。
export const IMAGE_EDIT_MODEL = 'wanx2.1-imageedit'
export const IMAGE_EDIT_FUNCS = [
  { value: 'description_edit', label: '指令编辑（按描述改画面）', needPrompt: true, hint: '例：把背景换成海边、给人物戴上帽子' },
  { value: 'remove_watermark', label: '去除水印 / 文字', needPrompt: false, hint: '自动擦除画面上的水印或文字' },
  { value: 'expand', label: '智能扩图（外扩画面）', needPrompt: false, hint: '在原图四周智能补全更多画面' },
  { value: 'super_resolution', label: '高清放大', needPrompt: false, hint: '提升清晰度、放大分辨率' },
]

// ── 产品图处理（kind=imgproc）：万相「通用图像编辑」全 10 种 function ──────────────────
// 文档 https://help.aliyun.com/zh/model-studio/wanx-image-edit-api-reference
// 权威定义在后端 app/tools/ai_proxy/image_process.py（代理模式会再校验/夹紧一次），这里是 UI 镜像；
// 网页端同一份见 toolkit/web/src/aiCatalog.js，改任一处都要同步三处。
// 代理模式计费：按次 0.20 元（价目表 image-process），一次固定出 1 张；CYOK 模式走用户自己的阿里云账户。
// ⚠️ prompt 是官方必填字段（任何 function 都要带），指令留空时用 defaultPrompt 兜底，绝不发空 prompt。
export const IMAGE_PROCESS_MODEL = 'wanx2.1-imageedit'
export const IMAGE_PROCESS_PATH = '/services/aigc/image2image/image-synthesis'
export const IMAGE_PROCESS_N = 1

// 各参数的 UI 规格（取值域与后端 _FLOAT_RANGES / _INT_RANGES 一致）。
export const IMAGE_PROCESS_PARAMS = {
  strength: {
    type: 'slider', label: '改动幅度', min: 0, max: 1, step: 0.05, default: 0.5,
    hint: '越大改得越狠。产品主体要保真就往小调（0.3~0.5），只换氛围可以调大',
  },
  top_scale: { type: 'slider', label: '向上扩展', min: 1, max: 2, step: 0.05, default: 1, hint: '' },
  bottom_scale: { type: 'slider', label: '向下扩展', min: 1, max: 2, step: 0.05, default: 1, hint: '' },
  left_scale: { type: 'slider', label: '向左扩展', min: 1, max: 2, step: 0.05, default: 1, hint: '' },
  right_scale: { type: 'slider', label: '向右扩展', min: 1, max: 2, step: 0.05, default: 1, hint: '' },
  upscale_factor: {
    type: 'select', label: '放大倍数', default: 1,
    options: [
      { value: 1, label: '1 倍（只增强清晰度，不放大）' },
      { value: 2, label: '2 倍' },
      { value: 3, label: '3 倍' },
      { value: 4, label: '4 倍' },
    ],
    hint: '倍数越大越慢；放大后边长不要超过 4096',
  },
  is_sketch: {
    type: 'switch', label: '上传的已经是线稿', default: false,
    hint: '关：先从图里提取线稿再生成；开：直接把上传图当线稿用',
  },
}

export const IMAGE_PROCESS_FUNCS = [
  {
    value: 'description_edit', label: '指令编辑', needPrompt: true, needMask: false,
    params: ['strength'], defaultPrompt: '按指令修改图片',
    hint: '一句话改画面——产品图最常用：换背景、换配色、加道具、改氛围',
    presets: [
      { label: '纯白主图底', prompt: '将背景替换为纯白色电商主图背景，产品居中、边缘干净、柔和均匀打光，不改变产品本身的外观与文字' },
      { label: '原木质感场景', prompt: '将背景替换为原木桌面场景，浅色柔光从左上打入，带轻微自然投影，产品保持原样' },
      { label: '高级深色质感', prompt: '将背景替换为深灰渐变影棚背景，加入柔和的顶部轮廓光，营造高端质感，产品保持原样' },
      { label: '户外自然光', prompt: '将背景替换为户外自然光场景，浅绿植物虚化背景，阳光柔和，产品保持原样' },
      { label: '节日促销氛围', prompt: '为画面加入喜庆的节日促销氛围，暖红色背景与少量彩带装饰，产品保持原样、不遮挡' },
      { label: '去除杂物', prompt: '去除画面中除产品以外的杂物与干扰元素，保持背景干净整洁，产品保持原样' },
    ],
  },
  {
    value: 'description_edit_with_mask', label: '局部重绘', needPrompt: true, needMask: true,
    params: [], defaultPrompt: '按指令重绘涂白区域',
    hint: '只改你涂白的那块：换 logo、换标签、补瑕疵。需再传一张同尺寸蒙版图（白=要改，黑=不动）',
    presets: [
      { label: '涂白处换纯白底', prompt: '将涂白区域替换为干净的纯白背景，与周围光影自然衔接' },
      { label: '涂白处补全产品', prompt: '将涂白区域按周围内容自然补全，保持材质与纹理一致' },
    ],
  },
  {
    value: 'stylization_all', label: '全局风格化', needPrompt: true, needMask: false,
    params: ['strength'], defaultPrompt: '转换为另一种艺术风格',
    hint: '整张图换风格：把实拍产品图转成插画、3D、手绘等，做详情页配图很好用',
    presets: [
      { label: '日系小清新', prompt: '转换为日系小清新插画风格，浅色调、柔和线条' },
      { label: '3D 立体质感', prompt: '转换为 3D 渲染风格，圆润立体、柔和高光' },
      { label: '简约扁平插画', prompt: '转换为简约扁平插画风格，纯色块、干净构图' },
      { label: '黑金高奢', prompt: '转换为黑金高奢风格，深色背景配金属光泽' },
    ],
  },
  {
    value: 'stylization_local', label: '局部风格化', needPrompt: true, needMask: false,
    params: [], defaultPrompt: '局部转换为另一种艺术风格',
    hint: '只把画面里的一部分换风格（如只换背景风格），产品主体尽量保持原样',
    presets: [
      { label: '只换背景风格', prompt: '仅将背景转换为水彩插画风格，产品主体保持实拍原样' },
      { label: '只做质感升级', prompt: '仅提升背景与光影的质感，产品主体保持原样' },
    ],
  },
  {
    value: 'remove_watermark', label: '去文字水印', needPrompt: false, needMask: false,
    params: [], defaultPrompt: '去除图像中的文字',
    hint: '自动擦掉画面上的文字与水印（同行素材二次利用前先清干净）',
    presets: [],
  },
  {
    value: 'expand', label: '智能扩图', needPrompt: false, needMask: false,
    params: ['top_scale', 'bottom_scale', 'left_scale', 'right_scale'],
    defaultPrompt: '在原图基础上向外自然延展画面',
    hint: '四周补画面：竖图补成方图做主图、方图补成长图做详情页',
    presets: [
      { label: '补成主图留白', prompt: '向四周自然延展干净的浅色背景，产品保持居中' },
      { label: '补出场景空间', prompt: '向四周自然延展同风格的场景环境，光影连贯' },
    ],
  },
  {
    value: 'super_resolution', label: '高清放大', needPrompt: false, needMask: false,
    params: ['upscale_factor'], defaultPrompt: '图像超分',
    hint: '提清晰度、放大分辨率——老图/小图上架前先过一道',
    presets: [],
  },
  {
    value: 'colorization', label: '图像上色', needPrompt: false, needMask: false,
    params: [], defaultPrompt: '为图像自然上色',
    hint: '黑白/线稿图自动上色，可用指令指定配色',
    presets: [
      { label: '按产品原色上色', prompt: '按真实产品的自然配色上色，色彩干净不过饱和' },
      { label: '指定主色调', prompt: '以品牌蓝为主色调上色，背景浅灰' },
    ],
  },
  {
    value: 'doodle', label: '线稿生图', needPrompt: true, needMask: false,
    params: ['is_sketch'], defaultPrompt: '根据线稿生成完整图像',
    hint: '手绘线稿/产品草图 → 成品效果图，打样前先看效果',
    presets: [
      { label: '产品实拍效果', prompt: '按线稿生成写实的产品实拍效果图，纯白背景、柔和影棚打光' },
      { label: '3D 效果图', prompt: '按线稿生成 3D 渲染效果图，材质细腻、光影真实' },
    ],
  },
  {
    value: 'control_cartoon_feature', label: '卡通形象生图', needPrompt: true, needMask: false,
    params: [], defaultPrompt: '参考该卡通形象生成新画面',
    hint: '以图里的卡通 IP 形象为参考，生成同一形象的新画面（IP 周边、表情包）',
    presets: [
      { label: '同形象新场景', prompt: '参考该卡通形象，生成它在阳光草地上开心奔跑的画面' },
      { label: '同形象拿产品', prompt: '参考该卡通形象，生成它手举产品做推荐的画面，背景干净' },
    ],
  },
]

export function imageProcessFunc(value) {
  return IMAGE_PROCESS_FUNCS.find((f) => f.value === value) || IMAGE_PROCESS_FUNCS[0]
}

// AI 产品文案（看图写）：qwen-vl 多模态读图 → 产品描述 / 卖点 / 标题 / 种草 / 改图指令建议。
export const PRODUCT_COPY_MODELS = [
  { id: 'qwen-vl-max', label: '旗舰 · qwen-vl-max（看得最准）' },
  { id: 'qwen-vl-plus', label: '主力 · qwen-vl-plus（更快更省）' },
]

export const PRODUCT_COPY_STYLES = [
  {
    value: 'detail', label: '产品描述',
    ask: '请为这张产品图写一段电商详情页用的产品描述：先一句话点出它是什么、给谁用，再分 3-5 条讲清材质/工艺/规格/使用场景。只写图里看得见和能合理推断的内容，不要编造参数。',
  },
  {
    value: 'selling', label: '卖点提炼',
    ask: '请从这张产品图提炼 5 条卖点，每条一句话、20 字以内，按打动买家的顺序排列，直接输出条目，不要前后缀。',
  },
  {
    value: 'title', label: '标题/主图文案',
    ask: '请为这张产品图写 5 个电商标题（每个 30 字以内，含核心关键词）和 3 句主图短文案（每句 12 字以内）。分两组输出。',
  },
  {
    value: 'social', label: '种草文案',
    ask: '请为这张产品图写一段小红书种草文案：口语化第一人称，150 字左右，开头有钩子，结尾带 5 个话题标签。',
  },
  {
    value: 'edit_prompt', label: '改图指令建议',
    ask: '请以电商主图标准点评这张产品图（背景、构图、光影、清晰度各一句），然后给出 3 条可直接用于 AI 修图的中文指令，每条一行、以「指令：」开头。',
  },
]

export const PRODUCT_COPY_SYSTEM =
  '你是资深电商产品文案与视觉顾问。只依据图片里真实可见的信息来写，看不出的参数（尺寸、成分、认证、价格）一律不要编造。' +
  '输出中文，不要 Markdown 标题，不要任何解释性前后缀。'

// Resolve built-in instructions at invocation time, without touching user text.
export function productCopySystem() {
  return translate('你是资深电商产品文案与视觉顾问。只依据图片里真实可见的信息来写，看不出的参数（尺寸、成分、认证、价格）一律不要编造。')
    + translate('输出中文，不要 Markdown 标题，不要任何解释性前后缀。')
}

// 把 UI 参数按所选 function 收敛成云侧 parameters（与后端 image_process.build_payload 同规则）。
export function buildImageProcessParams(funcValue, raw) {
  const cfg = imageProcessFunc(funcValue)
  const out = { n: IMAGE_PROCESS_N }
  for (const key of cfg.params) {
    const spec = IMAGE_PROCESS_PARAMS[key]
    if (!spec || raw == null || raw[key] === undefined) continue
    if (spec.type === 'switch') out[key] = !!raw[key]
    else if (spec.type === 'select') out[key] = Number(raw[key]) || spec.default
    else {
      const v = Number(raw[key])
      if (Number.isFinite(v)) out[key] = Math.min(Math.max(v, spec.min), spec.max)
    }
  }
  return out
}

// 指令兜底：官方要求 prompt 必填，留空就用该 function 的 defaultPrompt。
export function buildImageProcessPrompt(funcValue, prompt) {
  const cfg = imageProcessFunc(funcValue)
  const t = (prompt || '').trim()
  return (t || translate(cfg.defaultPrompt)).slice(0, 800)
}
