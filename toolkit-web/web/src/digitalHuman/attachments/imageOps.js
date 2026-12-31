// 附件编辑器的裁剪与打码。全部在浏览器里完成，上传的只是处理后的结果——
// 素材落的是永久公开直链且没有删除接口，带密钥的原图一旦传上去就收不回来（design §3）。
export const MAX_EDGE = 2560
export const SOLID_COLOR = '#2b2b33'
// 超过这个体积就改存 JPEG，保证落在服务端 10MB 上限以内
const PNG_BUDGET = 9.5 * 1024 * 1024

export function normalizeRect(a, b) {
  return { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y) }
}

export function clampRect(rect, width, height) {
  const x = Math.max(0, Math.min(rect.x, width)), y = Math.max(0, Math.min(rect.y, height))
  return { x, y, w: Math.max(0, Math.min(rect.x + rect.w, width) - x), h: Math.max(0, Math.min(rect.y + rect.h, height) - y) }
}

export function fitWithin(width, height, max = MAX_EDGE) {
  const scale = Math.min(1, max / Math.max(width, height))
  return { w: Math.max(1, Math.round(width * scale)), h: Math.max(1, Math.round(height * scale)), scale }
}

// 马赛克格子要比一行字高，才能把密钥这类细长文字盖到不可辨认
export function mosaicBlock(w, h) {
  return Math.max(16, Math.min(48, Math.round(Math.min(w, h) / 2)))
}

// 原图坐标里的裁剪框 + 打码框 → 导出画布尺寸与画布坐标里的打码框
export function planExport(width, height, crop, masks = []) {
  const area = crop && crop.w >= 2 && crop.h >= 2 ? clampRect(crop, width, height) : { x: 0, y: 0, w: width, h: height }
  const out = fitWithin(area.w, area.h)
  const mapped = masks.map(m => ({ type: m.type === 'solid' ? 'solid' : 'mosaic',
    ...clampRect({ x: m.x - area.x, y: m.y - area.y, w: m.w, h: m.h }, area.w, area.h) }))
    .filter(m => m.w >= 1 && m.h >= 1)
    .map(m => ({ type: m.type,
      x: Math.round(m.x * out.scale), y: Math.round(m.y * out.scale),
      w: Math.max(1, Math.round(m.w * out.scale)), h: Math.max(1, Math.round(m.h * out.scale)) }))
  return { crop: area, out, masks: mapped }
}

export function paintMasks(ctx, masks, makeCanvas) {
  for (const m of masks) {
    if (m.type === 'solid') { ctx.fillStyle = SOLID_COLOR; ctx.fillRect(m.x, m.y, m.w, m.h); continue }
    // 缩小再放大：缩小时平滑取平均，放大时关掉平滑，得到块状马赛克
    const block = mosaicBlock(m.w, m.h)
    const small = makeCanvas(Math.max(1, Math.ceil(m.w / block)), Math.max(1, Math.ceil(m.h / block)))
    const sctx = small.getContext('2d')
    sctx.imageSmoothingEnabled = true
    sctx.drawImage(ctx.canvas, m.x, m.y, m.w, m.h, 0, 0, small.width, small.height)
    ctx.save()
    ctx.imageSmoothingEnabled = false
    ctx.drawImage(small, 0, 0, small.width, small.height, m.x, m.y, m.w, m.h)
    ctx.restore()
  }
}

function browserCanvas(w, h) {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  return canvas
}

const toBlob = (canvas, type, quality) => new Promise((resolve, reject) =>
  canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error('图片导出失败')), type, quality))

// image: 已加载的 HTMLImageElement / ImageBitmap；masks 用原图坐标
export async function renderEdited(image, { crop, masks }, makeCanvas = browserCanvas) {
  const width = image.naturalWidth || image.width, height = image.naturalHeight || image.height
  const plan = planExport(width, height, crop, masks)
  const canvas = makeCanvas(plan.out.w, plan.out.h)
  const ctx = canvas.getContext('2d')
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(image, plan.crop.x, plan.crop.y, plan.crop.w, plan.crop.h, 0, 0, plan.out.w, plan.out.h)
  paintMasks(ctx, plan.masks, makeCanvas)
  const png = await toBlob(canvas, 'image/png')
  if (png.size <= PNG_BUDGET) return { blob: png, ext: '.png', width: plan.out.w, height: plan.out.h }
  return { blob: await toBlob(canvas, 'image/jpeg', 0.9), ext: '.jpg', width: plan.out.w, height: plan.out.h }
}
