import { request } from '@/shared/request'

export interface AgentResponse {
  id: string
  name: string
  description: string | null
  owner_user_id: string
  status: 'active' | 'suspended'
  created_at: string
  updated_at: string
  knowledge_access: 'personal'
}

export interface AgentListItem extends AgentResponse {
  key_count: number
  active_key_count: number
  last_used_at: string | null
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

export interface AgentCreatePayload {
  name: string
  description?: string | null
}

export interface AgentUpdatePayload {
  name?: string
  description?: string | null
  status?: 'active' | 'suspended'
}

export const fetchMcpConfig = () => request<McpConfigResponse>({ url: '/sage-mcp/config', method: 'GET' })
export const fetchAgents = () => request<AgentListItem[]>({ url: '/sage-mcp/agents', method: 'GET' })
export const fetchAgent = (id: string) => request<AgentDetailResponse>({ url: `/sage-mcp/agents/${id}`, method: 'GET' })
export const createAgent = (data: AgentCreatePayload) => request<AgentResponse>({ url: '/sage-mcp/agents', method: 'POST', data })
export const updateAgent = (id: string, data: AgentUpdatePayload) => request<AgentResponse>({ url: `/sage-mcp/agents/${id}`, method: 'PATCH', data })
export const deleteAgent = (id: string) => request<void>({ url: `/sage-mcp/agents/${id}`, method: 'DELETE' })
export const createAgentKey = (id: string, name: string) => request<AgentKeyCreateResponse>({ url: `/sage-mcp/agents/${id}/keys`, method: 'POST', data: { name } })
export const fetchAgentKeys = (id: string) => request<AgentKeyListItem[]>({ url: `/sage-mcp/agents/${id}/keys`, method: 'GET' })
export const revokeAgentKey = (id: string) => request<void>({ url: `/sage-mcp/keys/${id}`, method: 'DELETE' })
