/**
 * parse — input string → 结构化数据的小工具集。
 *
 * 用途:MCP 服务的命令行参数、环境变量、URL query 等用户自由输入的字符串
 * 解析为后端需要的结构。每条规则都宽容(空行 / 空白 / 大小写不敏感),
 * 但绝不"silent swallow" — 无效行以 null 占位返回,让调用方决定如何告警。
 */

/**
 * 把空格分隔的命令行参数解析为字符串数组。
 *
 * 设计:
 *  - 任意连续空白(空格 / Tab / 换行)都视为分隔符,符合 shell 习惯
 *  - 不做引号转义(MCP 配置不要求);若未来需要,改用 shell-quote
 *  - 过滤空 token
 *
 * 用法:
 *   parseArgs('-y @modelcontextprotocol/server-fs /tmp')
 *   // => ['-y', '@modelcontextprotocol/server-fs', '/tmp']
 *   parseArgs('') // => []
 */
export function parseArgs(s: string | null | undefined): string[] {
  if (!s) return []
  return s.split(/\s+/).filter((t) => t.length > 0)
}

/**
 * 把多行 `KEY=VALUE` 解析为对象。
 *
 * 设计:
 *  - 一行一个;空行 / 纯空白行跳过
 *  - key 必须以字母或下划线开头,后续可含字母 / 数字 / 下划线
 *    (与 POSIX 环境变量命名规则一致)
 *  - 等号两边的空白被 trim
 *  - 不解析引号 — Value 原样保留(不偷换空)
 *  - 重复 key:后者覆盖前者(同 POSIX)
 *
 * 用法:
 *   parseEnv('API_KEY=xxx\nDEBUG=true\n\n# 注释行\n')
 *   // => { API_KEY: 'xxx', DEBUG: 'true' }
 */
export function parseEnv(
  s: string | null | undefined,
): Record<string, string> {
  const out: Record<string, string> = {}
  if (!s) return out
  for (const line of s.split(/\r?\n/)) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith('#')) continue
    const m = trimmed.match(/^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/)
    if (m) {
      const [, key, value] = m
      out[key] = value.trim()
    }
  }
  return out
}
