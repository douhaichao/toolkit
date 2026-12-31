// 本地加密存储 BYOK Key：用 WebCrypto 生成一把「不可导出」的 AES-GCM 主密钥存 IndexedDB，
// 用它加密各平台的 API Key，密文存 localStorage。Key 只在本机、只在用时解密，绝不上传服务器。
//
// 命名约定：secret name 形如 'llm_deepseek' / 'llm_volcengine' / 'llm_qwen' / 'asr_dashscope' / 'synth_volc_ark'。

const DB_NAME = 'tk_secure'
const STORE = 'meta'
const MASTER_ID = 'master_key'
const PREFIX = 'tk_sec_'

function _openDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1)
    req.onupgradeneeded = () => { req.result.createObjectStore(STORE) }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}
function _idbGet(db, key) {
  return new Promise((resolve, reject) => {
    const r = db.transaction(STORE, 'readonly').objectStore(STORE).get(key)
    r.onsuccess = () => resolve(r.result)
    r.onerror = () => reject(r.error)
  })
}
function _idbSet(db, key, val) {
  return new Promise((resolve, reject) => {
    const r = db.transaction(STORE, 'readwrite').objectStore(STORE).put(val, key)
    r.onsuccess = () => resolve()
    r.onerror = () => reject(r.error)
  })
}

let _master = null
async function _masterKey() {
  if (_master) return _master
  const db = await _openDB()
  let k = await _idbGet(db, MASTER_ID)
  if (!k) {
    // 不可导出（extractable=false）：主密钥只能用于加解密、无法被读出，随应用数据目录持久化
    k = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
    await _idbSet(db, MASTER_ID, k)
  }
  _master = k
  return k
}

function _b64(buf) { return btoa(String.fromCharCode(...new Uint8Array(buf))) }
function _unb64(s) { return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)) }

// 加密保存一个密钥（明文不落盘，只存密文）。
export async function setSecret(name, plaintext) {
  if (!plaintext) return
  const key = await _masterKey()
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(plaintext))
  localStorage.setItem(PREFIX + name, JSON.stringify({ iv: _b64(iv), ct: _b64(ct) }))
}

// 取出并解密（仅在用时调用；失败返回空串）。
export async function getSecret(name) {
  const raw = localStorage.getItem(PREFIX + name)
  if (!raw) return ''
  try {
    const { iv, ct } = JSON.parse(raw)
    const key = await _masterKey()
    const pt = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: _unb64(iv) }, key, _unb64(ct))
    return new TextDecoder().decode(pt)
  } catch (_) { return '' }
}

export function hasSecret(name) { return !!localStorage.getItem(PREFIX + name) }
export function deleteSecret(name) { localStorage.removeItem(PREFIX + name) }

// 掩码展示（本地解密后只回掩码，用于「已配置 ****abcd」）。
export async function secretMask(name) {
  const v = await getSecret(name)
  if (!v) return ''
  return v.length <= 8 ? '****' : v.slice(0, 4) + '****' + v.slice(-4)
}
