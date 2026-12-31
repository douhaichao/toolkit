/** 金额显示统一口径：四舍五入保留 2 位小数。
 *
 * 为什么要有这么个小模块：余额/扣费在库里是 float，`balance + commission_balance`
 * 这种运算会漂出 40.809999999999995，直接 {{ }} 到页面上就露馅了。服务端已按分
 * 四舍五入下发（app/core/wallet.py、app/api/main.py），这里再兜一层，保证任何来源
 * 的金额落到界面上都是「两位小数」。
 *
 * 只负责显示，不参与扣费计算——扣费的权威计算在服务端。
 */

/** 金额 → 两位小数字符串（'40.80'）。空值/非数字按 0。 */
export function money(v) {
  const n = Number(v)
  return (Number.isFinite(n) ? n : 0).toFixed(2)
}

/** 金额 → 带人民币符号（'¥40.80'）。 */
export function yuan(v) {
  return '¥' + money(v)
}

/** 金额 → 四舍五入到分的数字（用于比较/求和，不用于显示）。 */
export function money2(v) {
  const n = Number(v)
  return Number.isFinite(n) ? Math.round(n * 100) / 100 : 0
}

export default money
