/**
 * shared/utils/format — 纯函数格式化工具。
 *
 * 不依赖 Vue / Pinia / 任何 feature 模块。在 memory / knowledge /
 * agents / mcp 之间复用同一份日期 / 字节 / 字符串处理实现,避免
 * 各 feature 复制 fmtDate / humanBytes 漂移。
 */

/**
 * ISO 时间字符串 → "YYYY-MM-DD HH:mm" 显示格式。
 *
 * 不依赖用户 locale,服务端返回的 ISO 字符串本身已经带时区,直接 slice
 * 拿到可读部分;超过 16 字符才截断,避免裸 "1970-01-01" 这种不完整值。
 *
 * @example
 *   fmtDate('2026-06-14T08:30:00Z') // '2026-06-14 08:30'
 *   fmtDate('')                    // '—'
 *   fmtDate('2026-06-14')          // '2026-06-14'
 */
export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  return iso.length >= 16 ? iso.replace('T', ' ').slice(0, 16) : iso
}

/**
 * ISO 时间字符串 → "YYYY-MM-DD HH:mm:ss" 显示格式(详情用)。
 */
export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return iso.length >= 19 ? iso.replace('T', ' ').slice(0, 19) : iso
}

/**
 * 字节数 → 人类可读("1.2 MB" / "8 B" / "3.4 GB")。
 *
 * 1024 进制;保留 1 位小数但 < 10 时 2 位(避免 "1.0 KB" 看着像缺数字)。
 */
export function humanBytes(n: number | null | undefined): string {
  if (n == null || isNaN(n)) return '—'
  if (n < 1024) return `${n} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let v = n / 1024
  let i = 0
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024
    i++
  }
  return `${v.toFixed(v < 10 ? 2 : 1)} ${units[i]}`
}

/**
 * 把长字符串截断为不超过 maxLen 的片段,末尾加 "…"(如已 < maxLen 则原样返回)。
 */
export function snippet(s: string | null | undefined, maxLen = 200): string {
  if (!s) return ''
  if (s.length <= maxLen) return s
  return s.slice(0, maxLen) + '…'
}

/**
 * 置信度(0~1) → "NN%" 字符串。空值 / NaN 兜底为 "—"。
 */
export function pct(v: number | null | undefined): string {
  if (v == null || isNaN(v)) return '—'
  return `${Math.round(v * 100)}%`
}
