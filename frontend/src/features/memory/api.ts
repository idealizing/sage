import { request } from '@/shared/request'

// ----- Personal memory management surface -----

/** rc.2:新增 'goal' 类型,与 ForgetPolicyGoal 双向绑定。 */
export type MemoryType = 'entity' | 'preference' | 'fact' | 'event' | 'goal'
export type MemorySource = 'chat' | 'mcp' | 'web' | string

/** rc.2:lifecycle 状态。前端默认只显示 active,'forgotten' tab 才看得到已遗忘。 */
export type MemoryLifecycle = 'active' | 'forgotten'

/** rc.2:列表查询时的 lifecycle 过滤。'all' 用于审计/管理视图。 */
export type LifecycleFilter = 'active' | 'forgotten' | 'all'

/**
 * 记忆 metadata 是开放 key-value 表(后端可能塞任意 JSON)。
 * 使用方必须先 narrow `unknown` 才能进一步取值，避免宽泛类型污染调用栈。
 */
export type MemoryMetadata = Record<string, unknown>

// ----- ForgetPolicy(rc.2)-----
//
// 后端用 pydantic discriminated union by `kind`;前端 narrow 时按 kind 分支。
// 持久化层不校验 future / 完整性,这些校验在 API 输入边界(Create/Revive)做。

export interface ForgetPolicyTTL {
  kind: 'ttl'
  /** ISO 8601 with timezone(后端持久化层接受任意 ISO,但写入时必须未来) */
  expires_at: string
}

export interface ForgetPolicyGoal {
  kind: 'goal'
  goal_description: string
  completed: boolean
  completed_at: string | null
  /** 兜底:超过此天数仍未完成 → 自动 goal_max_age 遗忘 */
  max_age_days: number
}

export type ForgetPolicy = ForgetPolicyTTL | ForgetPolicyGoal

/** 转 forgotten 的原因(rc.2)。 */
export type ForgottenReason =
  | 'ttl_expired'
  | 'goal_completed'
  | 'goal_max_age'
  | 'manual'
  | 'superseded'

export interface MemoryDetail {
  key: string
  type: MemoryType
  content: string
  keyword: string
  confidence: number
  source_session: string | null
  source: MemorySource | null
  entities: string[]
  metadata: MemoryMetadata
  created_at: string
  updated_at: string
  score?: number | null
  // rc.2 lifecycle fields
  lifecycle: MemoryLifecycle
  forget_policy: ForgetPolicy | null
  forgotten_at: string | null
  forgotten_reason: ForgottenReason | null
  superseded_by: string | null
  is_pinned: boolean
  revived_at: string | null
}

export interface MemoryListResponse {
  items: MemoryDetail[]
  total: number
  page: number
  page_size: number
}

export interface MemoryListParams {
  query?: string
  /** rc.2:lifecycle 过滤,默认 'active'。 */
  lifecycle?: LifecycleFilter
  page?: number
  page_size?: number
}

export interface MemoryCreateRequest {
  content: string
  type?: MemoryType
  confidence?: number
  source_session?: string
  entities?: string[]
  metadata?: MemoryMetadata
  is_pinned?: boolean
  // 三个 expires_* 互斥;或直接传 forget_policy
  expires_at?: string
  expires_in_hours?: number
  expires_in_days?: number
  forget_policy?: ForgetPolicy
}

export interface MemoryUpdateRequest {
  content?: string
  confidence?: number
  entities?: string[]
  metadata?: MemoryMetadata
  forget_policy?: ForgetPolicy
  is_pinned?: boolean
}

export interface MemoryReviveRequest {
  new_expires_at?: string
  new_expires_in_days?: number
  clear_policy?: boolean
  pin_after_revive?: boolean
}

export interface MemoryForgetRequest {
  reason?: 'manual' | 'superseded'
  superseded_by?: string
}

function toQuery(params: MemoryListParams | Record<string, unknown>): string {
  const usp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    usp.set(k, String(v))
  }
  const s = usp.toString()
  return s ? `?${s}` : ''
}

export function fetchMemoryList(params: MemoryListParams = {}) {
  return request<MemoryListResponse>({
    url: `/memories${toQuery(params)}`,
    method: 'GET',
  })
}

/**
 * 详情:rc.2 加 lifecycle 参数 —— 默认 'active'(走后端 get_active),
 * 'all' 时可返回已 forgotten 的记忆详情(详情抽屉看 forgotten 用)。
 */
export function fetchMemoryDetail(key: string, lifecycle: 'active' | 'all' = 'active') {
  // Backend uses {key:path}, so slashes in the key are URL-encoded.
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}${toQuery({ lifecycle })}`,
    method: 'GET',
  })
}

export function fetchCreateMemory(payload: MemoryCreateRequest) {
  return request<MemoryDetail>({
    url: '/memories',
    method: 'POST',
    data: payload,
  })
}

export function fetchUpdateMemory(key: string, payload: MemoryUpdateRequest) {
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}`,
    method: 'PATCH',
    data: payload,
  })
}

export function fetchDeleteMemory(key: string) {
  const encoded = encodeURIComponent(key)
  return request<null>({
    url: `/memories/${encoded}`,
    method: 'DELETE',
  })
}

// ----- Lifecycle endpoints(rc.2,5 个)-----

/** 软标记 forgotten —— 可通过 revive 恢复,与 delete(硬删)语义不同。 */
export function fetchForgetMemory(key: string, payload?: MemoryForgetRequest) {
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}/forget`,
    method: 'POST',
    data: payload || {},
  })
}

/**
 * 从 forgotten 恢复。TTL 类记忆必须传 new_expires_in_days /
 * new_expires_at / clear_policy / pin_after_revive 之一,否则 400。
 */
export function fetchReviveMemory(key: string, payload: MemoryReviveRequest = {}) {
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}/revive`,
    method: 'POST',
    data: payload,
  })
}

/** 钉选 —— 豁免所有自动遗忘。 */
export function fetchPinMemory(key: string) {
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}/pin`,
    method: 'POST',
  })
}

/** 取消钉选 —— 立即重新评估遗忘条件,过期 TTL 等会立刻 forgotten。 */
export function fetchUnpinMemory(key: string) {
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}/unpin`,
    method: 'POST',
  })
}

/** 标记目标记忆已完成 —— 立即 forgotten,可 revive。仅 type='goal' 有效。 */
export function fetchCompleteGoalMemory(key: string) {
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}/complete`,
    method: 'POST',
  })
}
