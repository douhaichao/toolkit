// AI 生成（万相）模型/尺寸目录——web 版（镜像桌面 modelCatalog，去掉 BYOK/参考价，价格由 /api/proxy/status 权威给出）。
// 模型 id 必须包含对应 family 串（后端 estimate_gen 校验：t2v/i2v/t2i/imageedit）。

export const T2V_MODELS = [
  { id: 'wanx2.1-t2v-turbo', label: '主力 · turbo（均衡较快）' },
  { id: 'wanx2.1-t2v-plus', label: '旗舰 · plus（电影级较慢）' },
]
export const I2V_MODELS = [
  { id: 'wanx2.1-i2v-turbo', label: '主力 · turbo（更快）' },
  { id: 'wanx2.1-i2v-plus', label: '旗舰 · plus（细节更好）' },
]
export const T2I_MODELS = [
  { id: 'wanx2.1-t2i-turbo', label: '主力 · turbo（更快）' },
  { id: 'wanx2.1-t2i-plus', label: '旗舰 · plus（更精细）' },
]
export const IMAGE_EDIT_MODEL = 'wanx2.1-imageedit'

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

export const IMAGE_EDIT_FUNCS = [
  { value: 'description_edit', label: '指令编辑', needPrompt: true, hint: '按描述改画面，例：把背景换成海边、给人物戴帽子' },
  { value: 'remove_watermark', label: '去水印/文字', needPrompt: false, hint: '自动擦除画面上的水印或文字' },
  { value: 'expand', label: '智能扩图', needPrompt: false, hint: '在原图四周智能补全更多画面' },
  { value: 'super_resolution', label: '高清放大', needPrompt: false, hint: '提升清晰度、放大分辨率' },
]

// ── 产品图处理（kind=imgproc）：万相「通用图像编辑」全 10 种 function ──────────────────
// 权威定义在后端 app/tools/ai_proxy/image_process.py（会再校验/夹紧一次），这里是 UI 镜像；
// 桌面端同一份见 toolkit-desktop/src/modelCatalog.js，改任一处都要同步三处。
// 计费：按次 0.20 元（价目表 image-process），一次固定出 1 张，与按张计价的「图像编辑」页分开。
export const IMAGE_PROCESS_MODEL = 'wanx2.1-imageedit'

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

// 10 种 function。needPrompt=必须自己写指令；needMask=要再传一张涂白蒙版；
// presets=面向电商/产品图的一键指令（点了填进指令框，可再改）。
export const IMAGE_PROCESS_FUNCS = [
  {
    value: 'description_edit', label: '指令编辑', needPrompt: true, needMask: false,
    params: ['strength'],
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
    params: [],
    hint: '只改你涂白的那块：换 logo、换标签、补瑕疵。需再传一张同尺寸蒙版图（白=要改，黑=不动）',
    presets: [
      { label: '涂白处换纯白底', prompt: '将涂白区域替换为干净的纯白背景，与周围光影自然衔接' },
      { label: '涂白处补全产品', prompt: '将涂白区域按周围内容自然补全，保持材质与纹理一致' },
    ],
  },
  {
    value: 'stylization_all', label: '全局风格化', needPrompt: true, needMask: false,
    params: ['strength'],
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
    params: [],
    hint: '只把画面里的一部分换风格（如只换背景风格），产品主体尽量保持原样',
    presets: [
      { label: '只换背景风格', prompt: '仅将背景转换为水彩插画风格，产品主体保持实拍原样' },
      { label: '只做质感升级', prompt: '仅提升背景与光影的质感，产品主体保持原样' },
    ],
  },
  {
    value: 'remove_watermark', label: '去文字水印', needPrompt: false, needMask: false,
    params: [],
    hint: '自动擦掉画面上的文字与水印（同行素材二次利用前先清干净）',
    presets: [],
  },
  {
    value: 'expand', label: '智能扩图', needPrompt: false, needMask: false,
    params: ['top_scale', 'bottom_scale', 'left_scale', 'right_scale'],
    hint: '四周补画面：竖图补成方图做主图、方图补成长图做详情页',
    presets: [
      { label: '补成主图留白', prompt: '向四周自然延展干净的浅色背景，产品保持居中' },
      { label: '补出场景空间', prompt: '向四周自然延展同风格的场景环境，光影连贯' },
    ],
  },
  {
    value: 'super_resolution', label: '高清放大', needPrompt: false, needMask: false,
    params: ['upscale_factor'],
    hint: '提清晰度、放大分辨率——老图/小图上架前先过一道',
    presets: [],
  },
  {
    value: 'colorization', label: '图像上色', needPrompt: false, needMask: false,
    params: [],
    hint: '黑白/线稿图自动上色，可用指令指定配色',
    presets: [
      { label: '按产品原色上色', prompt: '按真实产品的自然配色上色，色彩干净不过饱和' },
      { label: '指定主色调', prompt: '以品牌蓝为主色调上色，背景浅灰' },
    ],
  },
  {
    value: 'doodle', label: '线稿生图', needPrompt: true, needMask: false,
    params: ['is_sketch'],
    hint: '手绘线稿/产品草图 → 成品效果图，打样前先看效果',
    presets: [
      { label: '产品实拍效果', prompt: '按线稿生成写实的产品实拍效果图，纯白背景、柔和影棚打光' },
      { label: '3D 效果图', prompt: '按线稿生成 3D 渲染效果图，材质细腻、光影真实' },
    ],
  },
  {
    value: 'control_cartoon_feature', label: '卡通形象生图', needPrompt: true, needMask: false,
    params: [],
    hint: '以图里的卡通 IP 形象为参考，生成同一形象的新画面（IP 周边、表情包）',
    presets: [
      { label: '同形象新场景', prompt: '参考该卡通形象，生成它在阳光草地上开心奔跑的画面' },
      { label: '同形象拿产品', prompt: '参考该卡通形象，生成它手举产品做推荐的画面，背景干净' },
    ],
  },
]

// AI 看图写产品文案：走 /api/proxy/vl-prompt 的 image_url 分支（qwen-vl 按 token 计费，多退少补）。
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

// 每个功能页的配置：由单一组件 AiGen.vue 按 kind 驱动渲染。
// output: 'video' | 'images'；imageKey/videoKey: 上传直链写入 input 的字段名。
export const GEN_CONFIGS = {
  t2v: {
    kind: 't2v', title: '文生视频', icon: 'Clapperboard',
    subtitle: '输入画面提示词，万相生成一段短视频',
    models: T2V_MODELS, sizes: GEN_VIDEO_SIZES,
    needPrompt: true, needNegative: true, output: 'video',
  },
  i2v: {
    kind: 'i2v', title: '图生视频', icon: 'Film',
    subtitle: '上传首帧图（+可选提示词），生成动态视频',
    models: I2V_MODELS, sizes: GEN_VIDEO_SIZES,
    needImage: true, imageKey: 'img_url', imageAccept: 'image/*',
    needPrompt: true, output: 'video',
  },
  video_extend: {
    kind: 'video_extend', title: '视频延长', icon: 'GalleryHorizontalEnd',
    subtitle: '上传一段视频，AI 续写延长（沿用文生视频计价）',
    models: T2V_MODELS, sizes: null,
    needVideo: true, videoKey: 'video_url', videoAccept: 'video/*',
    needPrompt: true, output: 'video',
  },
  t2i: {
    kind: 't2i', title: '文生图', icon: 'Image',
    subtitle: '输入提示词，万相生成图片（可批量 1-4 张）',
    models: T2I_MODELS, sizes: GEN_IMAGE_SIZES,
    needPrompt: true, needNegative: true, needCount: true, output: 'images',
  },
  imageedit: {
    kind: 'imageedit', title: '图像编辑', icon: 'Wand2',
    subtitle: '上传图片，指令改图 / 去水印 / 扩图 / 高清放大',
    model: IMAGE_EDIT_MODEL, funcs: IMAGE_EDIT_FUNCS,
    needImage: true, imageKey: 'base_image_url', imageAccept: 'image/*',
    needCount: true, output: 'images',
  },
}
