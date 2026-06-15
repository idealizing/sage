import { request } from '@/shared/request'

export interface McpServerItem {
  id: string
  name: string
  transport_type: string
  command: string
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

export function fetchMcpServers() {
  return request<McpServerItem[]>({
    url: '/admin/mcp-servers',
    method: 'GET'
  })
}

export function fetchAddMcpServer(data: McpServerCreate) {
  return request<McpServerItem>({
    url: '/admin/mcp-servers',
    method: 'POST',
    data
  })
}

export function fetchDeleteMcpServer(id: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}`,
    method: 'DELETE'
  })
}

export function fetchStartMcp(id: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}/start`,
    method: 'POST'
  })
}

export function fetchStopMcp(id: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}/stop`,
    method: 'POST'
  })
}

export function fetchRestartMcp(id: string) {
  return request<McpActionResponse>({
    url: `/admin/mcp-servers/${id}/restart`,
    method: 'POST'
  })
}
