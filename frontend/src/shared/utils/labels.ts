/**
 * shared/utils/labels — 跨 feature 的枚举 → 中文 label 集中映射。
 *
 * 背景:memory / knowledge / agents / mcp 各处都自己写
 *   const TYPE_LABEL: Record<string,string> = { preference: '偏好', ... }
 * 一份漂移,几份也漂移;且同一份 hardcode 在 view / store / 详情页三处
 * 各写一遍,改文案要 grep + 同步。
 *
 * 这里统一在 shared 层维护;枚举类型从对应 api.ts 导入,避免重复定义。
 *
 * 用法:
 *   import { typeLabel, sourceLabel } from '@/shared/utils/labels'
 *   <Tag>{{ typeLabel(memory.type) }}</Tag>
 */

import type { MemoryType } from '@/features/memory/api'

// ---- Memory ---------------------------------------------------------

const MEMORY_TYPE_LABEL: Record<MemoryType, string> = {
  preference: '偏好',
  fact: '事实',
  entity: '实体',
  event: '事件',
  goal: '目标',
}

const MEMORY_SOURCE_LABEL: Record<string, string> = {
  chat: 'Chat',
  mcp: 'MCP',
  web: 'Web',
}

/** 记忆类型 → 中文 label(未知值原样回退,便于排查后端新增 type)。 */
export function typeLabel(t: string | null | undefined): string {
  if (!t) return '—'
  return MEMORY_TYPE_LABEL[t as MemoryType] ?? t
}

/** 记忆来源 → 中文 label。null / 未知值显示 "—"。 */
export function sourceLabel(s: string | null | undefined): string {
  if (!s) return '—'
  return MEMORY_SOURCE_LABEL[s] ?? s
}
