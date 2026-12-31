// Wan 2.1 image editing only. Other media/model limits are intentionally separate.
export const IMAGE_EDIT_ACCEPT = '.jpg,.jpeg,.png,.bmp,.tif,.tiff,.webp'

export function validateImageInfo(info, base = null) {
  const { width, height } = info || {}
  if (![width, height].every(v => Number.isInteger(v) && v >= 512 && v <= 4096)) {
    throw new Error(`图片宽高都必须在 512–4096 像素之间，当前为 ${width || 0}×${height || 0}。请调整后重新上传。`)
  }
  if (base && (width !== base.width || height !== base.height)) {
    throw new Error(`原图为 ${base.width}×${base.height}，蒙版为 ${width}×${height}，尺寸不一致。请基于原图制作同尺寸黑白蒙版，不要截图或裁切后上传。`)
  }
  return { width, height }
}

export function validateMaskPixels(pixels) {
  let black = 0, white = 0, gray = 0, colored = 0
  for (let i = 0; i < pixels.length; i += 4) {
    const r = pixels[i], g = pixels[i + 1], b = pixels[i + 2]
    if (pixels[i + 3] !== 255) throw new Error('蒙版不能含透明区域，请使用不透明的黑白图片：黑色保留，白色修改。')
    if (Math.max(r, g, b) - Math.min(r, g, b) > 8) {
      colored++
    }
    if (Math.max(r, g, b) <= 16) black++
    else if (Math.min(r, g, b) >= 239) white++
    else gray++
  }
  // Drawing/export edges can retain a few colored pixels. Evaluate the whole mask
  // instead of rejecting it on the first colored pixel (108 / 3,981,312 in the reported file).
  if (colored > pixels.length / 4 * 0.001) throw new Error('请上传黑白蒙版，不能使用涂白的彩色原图或截图。黑色表示保留，白色表示修改。')
  if (gray > pixels.length / 4 * 0.01) throw new Error('蒙版含过多灰色区域，请改为黑白蒙版：黑色保留，白色修改。')
  if (!white) throw new Error('蒙版没有白色修改区域，请将要处理的部分涂白。')
  if (!black) throw new Error('蒙版没有黑色保留区域，请只将要处理的部分涂白，其余涂黑。')
}

// Inspect local bytes before uploading (uploads may themselves consume attachment quota).
export async function inspectImageFile(file, { mask = false, base = null } = {}) {
  if (!file || !file.size) throw new Error('图片为空，请重新选择有效图片。')
  if (file.size > 10 * 1024 * 1024) throw new Error('图片不能超过 10MB，请压缩后重新上传。')
  if (!/\.(jpe?g|png|bmp|tiff?|webp)$/i.test(file.name || '')) {
    throw new Error('图片格式不支持，请上传 JPG、PNG、WEBP、BMP 或 TIFF 图片。')
  }
  const url = URL.createObjectURL(file)
  try {
    const img = await new Promise((resolve, reject) => {
      const image = new Image()
      image.onload = () => resolve(image)
      image.onerror = () => reject(new Error('无法读取图片，文件可能损坏或浏览器不支持此编码。请另存为 PNG/JPG 后重新上传。'))
      image.src = url
    })
    const info = validateImageInfo({ width: img.naturalWidth, height: img.naturalHeight }, base)
    if (mask) {
      const canvas = document.createElement('canvas')
      canvas.width = info.width
      canvas.height = info.height
      try {
        const ctx = canvas.getContext('2d', { willReadFrequently: true })
        if (!ctx) throw new Error('当前浏览器无法检查蒙版，请更换浏览器后重试。')
        ctx.drawImage(img, 0, 0)
        validateMaskPixels(ctx.getImageData(0, 0, info.width, info.height).data)
      } finally { canvas.width = 0; canvas.height = 0 }
    }
    return info
  } finally { URL.revokeObjectURL(url) }
}
