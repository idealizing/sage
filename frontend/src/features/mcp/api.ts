import { request } from '@/shared/request'

export interface McpServerItem {
  id: string
  name: string
  transport_type: string
  command?: string
  args: string[]
  status: string
  url?: string
  tools_count: number
  tools: string[]
  error_message?: string
}

export interface McpServerCreate {
  name: string
  transport_type: 'stdio' | 'sse' | 'streamable-http'
  command?: string
  args?: string[]
  env_vars?: Record<string, string>
  url?: string
  headers?: Record<string, string>
}

export interface McpActionResponse {
  message: string
}

function adminHeaders(adminPassword: string) {
  return { 'X-Admin-Password': adminPassword }
}

export function fetchMcpServers(adminPassword: string) {
  return request<McpServerItem[]>({
    url: '/admin/mcp-servers',
    method: 'GET',
    headers: adminHeaders(adminPassword),
  })
}

export function fetchAddMcpServer(data: McpServerCreate, adminPassword: string) {
  return request<McpServerItem>({
    url: '/admin/mcp-servers',
    method: 'POST',
    data,
    headers: adminHeaders(adminPassword),
  })
}

export function fetchDeleteMcpServer(id: string, adminPassword: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}`,
    method: 'DELETE',
    headers: adminHeaders(adminPassword),
  })
}

export function fetchStartMcp(id: string, adminPassword: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}/start`,
    method: 'POST',
    headers: adminHeaders(adminPassword),
  })
}

export function fetchStopMcp(id: string, adminPassword: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}/stop`,
    method: 'POST',
    headers: adminHeaders(adminPassword),
  })
}

export function fetchRestartMcp(id: string, adminPassword: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}/restart`,
    method: 'POST',
    headers: adminHeaders(adminPassword),
  })
}
