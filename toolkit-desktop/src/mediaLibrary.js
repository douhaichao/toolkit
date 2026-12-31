// 二创附件的本机结构化存储服务（封装 Rust 命令）。
// 类型（kind）与 Rust 子目录一一对应：
//   'source-video' → source-videos/   源视频（供文字解析）
//   'voice'        → voices/           录音（本机采集）
//   'talking-head' → talking-heads/    出镜视频（合成模板，单独上传）
//   'output'       → outputs/          合成成片
// 所有文件都落在用户本机；媒体不经平台后端（合成时直连火山方舟）。

import { invoke } from '@tauri-apps/api/core'
import { getMediaRoot, setMediaRoot } from './config'

export const MEDIA_KINDS = ['source-video', 'voice', 'talking-head', 'output']

let cachedRoot = ''

// 解析当前附件根目录：优先「设置」自定义，否则应用数据目录下的默认 attachments。
export async function resolveMediaRoot() {
  const custom = getMediaRoot()
  if (custom) {
    cachedRoot = custom
    return custom
  }
  if (cachedRoot) return cachedRoot
  cachedRoot = await invoke('default_media_root')
  return cachedRoot
}

// 确保根目录与四个类型子目录都存在。应用启动或进入二创页时调一次。
export async function ensureDirs() {
  const root = await resolveMediaRoot()
  await invoke('ensure_media_dirs', { root })
  return root
}

// 保存字节流为某类型附件（如录音 blob）。bytes 可为 Uint8Array / ArrayBuffer。返回本机路径。
export async function saveBytes(kind, filename, bytes) {
  const root = await resolveMediaRoot()
  const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes)
  return invoke('save_media_bytes', { root, kind, filename, data: Array.from(u8) })
}

// 把一个已存在的本机文件复制进某类型目录（如用户选的出镜/源视频）。返回新路径。
export async function importFile(kind, srcPath, filename = '') {
  const root = await resolveMediaRoot()
  return invoke('import_media_file', { root, kind, srcPath, filename })
}

// 列举某类型目录下的附件（按修改时间新→旧）。返回 [{ name, path, size, mtime }]。
export async function list(kind) {
  const root = await resolveMediaRoot()
  return invoke('list_media', { root, kind })
}

export async function remove(path) {
  return invoke('delete_media', { path })
}

// 在系统文件管理器中打开该文件所在目录。
export async function reveal(path) {
  return invoke('reveal_path', { path })
}

// 更改附件根目录（持久化 + 失效缓存）。传空恢复默认。
export async function setRoot(dir) {
  setMediaRoot(dir)
  cachedRoot = dir || ''
  if (dir) await invoke('ensure_media_dirs', { root: dir })
}

// Explicit S02 listing: one existing known media category only, never recursive discovery.
export async function listForCreation(kind) {
  if (!MEDIA_KINDS.includes(kind)) throw new Error('请选择已支持的媒体库类别')
  const rows = await list(kind)
  return rows.filter(row => row && typeof row.path === 'string' && typeof row.name === 'string' && row.size > 0)
    .map(row => ({ path: row.path, name: row.name, size: row.size }))
}
