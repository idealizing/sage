import { request } from '@/shared/request'

export interface WorkspaceItem {
  id: string
  name: string
  slug: string
  role: string
  created_at: string
}

export function fetchWorkspaces() {
  return request<WorkspaceItem[]>({
    url: '/workspaces',
    method: 'GET'
  })
}

export function fetchCreateWorkspace(data: { name: string; slug: string }) {
  return request<WorkspaceItem>({
    url: '/workspaces',
    method: 'POST',
    data
  })
}

export interface WorkspaceMember {
  user_id: string
  username: string
  display_name: string
  role: string
}

export function fetchWorkspaceMembers(workspaceId: string) {
  return request<WorkspaceMember[]>({
    url: `/workspaces/${workspaceId}/members`,
    method: 'GET'
  })
}

export function fetchAddMember(workspaceId: string, data: { username: string; role: string }) {
  return request<WorkspaceMember>({
    url: `/workspaces/${workspaceId}/members`,
    method: 'POST',
    data
  })
}

export function fetchRemoveMember(workspaceId: string, userId: string) {
  return request<{ message: string }>({
    url: `/workspaces/${workspaceId}/members/${userId}`,
    method: 'DELETE'
  })
}
