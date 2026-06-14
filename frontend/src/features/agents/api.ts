import { request } from '@/shared/request'

// =============================================================================
// Types — mirror backend Pydantic schemas (Pydantic v2 emits UUIDs as strings)
// =============================================================================

export interface AgentListItem {
  id: string
  name: string
  description: string | null
  workspace_id: string
  owner_user_id: string
  allowed_kb_ids: string[] | null
  status: 'active' | 'suspended'
  created_at: string
  updated_at: string
  /** P0 #1: aggregated counter — live keys (not revoked, not expired, agent active). */
  key_count: number
  /** Alias of key_count; UI shows both for naming clarity. */
  active_key_count: number
  /** MAX(last_used_at) across all keys; null = never used. */
  last_used_at: string | null
}

export interface AgentResponse {
  id: string
  name: string
  description: string | null
  workspace_id: string
  owner_user_id: string
  allowed_kb_ids: string[] | null
  status: 'active' | 'suspended'
  created_at: string
  updated_at: string
}

export interface AgentKeyListItem {
  id: string
  name: string
  key_prefix: string
  created_at: string
  last_used_at: string | null
  expires_at: string | null
  revoked_at: string | null
}

export interface AgentDetailResponse extends AgentResponse {
  keys: AgentKeyListItem[]
}

export interface AgentKeyCreateResponse {
  id: string
  name: string
  key_prefix: string
  /** Plaintext API key. RETURNED ONCE — never available again. */
  plaintext: string
  created_at: string
}

export interface McpConfigResponse {
  mcp_url: string
  mcp_path: string
  transport: 'streamable-http'
  authentication: 'bearer'
  mcp_url_configured: boolean
  fallback_url: string | null
}

// =============================================================================
// Knowledge scope: 'all' = current and future KBs in workspace;
// 'subset' = restrict to allowed_kb_ids. P0 #2.
// =============================================================================

export type KnowledgeScope = 'all' | 'subset'

// =============================================================================
// Request payloads
// =============================================================================

export interface AgentCreatePayload {
  name: string
  description?: string | null
  workspace_id: string
  knowledge_scope?: KnowledgeScope
  allowed_kb_ids?: string[]
}

export interface AgentUpdatePayload {
  name?: string
  description?: string | null
  status?: 'active' | 'suspended'
  knowledge_scope?: KnowledgeScope
  allowed_kb_ids?: string[]
}

// =============================================================================
// API calls
// =============================================================================

export function fetchMcpConfig() {
  return request<McpConfigResponse>({
    url: '/sage-mcp/config',
    method: 'GET'
  })
}

export function fetchAgents(workspaceId: string) {
  return request<AgentListItem[]>({
    url: '/sage-mcp/agents',
    method: 'GET',
    params: { workspace_id: workspaceId }
  })
}

export function fetchAgent(agentId: string) {
  return request<AgentDetailResponse>({
    url: `/sage-mcp/agents/${agentId}`,
    method: 'GET'
  })
}

export function createAgent(payload: AgentCreatePayload) {
  return request<AgentResponse>({
    url: '/sage-mcp/agents',
    method: 'POST',
    data: payload
  })
}

export function updateAgent(agentId: string, payload: AgentUpdatePayload) {
  return request<AgentResponse>({
    url: `/sage-mcp/agents/${agentId}`,
    method: 'PATCH',
    data: payload
  })
}

export function deleteAgent(agentId: string) {
  return request<void>({
    url: `/sage-mcp/agents/${agentId}`,
    method: 'DELETE'
  })
}

export function createAgentKey(agentId: string, name: string) {
  return request<AgentKeyCreateResponse>({
    url: `/sage-mcp/agents/${agentId}/keys`,
    method: 'POST',
    data: { name }
  })
}

export function fetchAgentKeys(agentId: string) {
  return request<AgentKeyListItem[]>({
    url: `/sage-mcp/agents/${agentId}/keys`,
    method: 'GET'
  })
}

export function revokeAgentKey(keyId: string) {
  return request<void>({
    url: `/sage-mcp/keys/${keyId}`,
    method: 'DELETE'
  })
}
