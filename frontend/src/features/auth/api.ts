import { request } from '@/shared/request'

export interface UserInfo {
  id: string
  username: string
  display_name: string
  status: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  refresh_token?: string | null
  token_type: string
  expires_in?: number | null
}

export function fetchLogin(username: string, password: string) {
  return request<TokenResponse>({
    url: '/auth/login',
    method: 'POST',
    data: { username, password }
  })
}

export function fetchRegister(username: string, password: string, display_name: string) {
  return request<UserInfo>({
    url: '/auth/register',
    method: 'POST',
    data: { username, password, display_name }
  })
}

export function fetchMe() {
  return request<UserInfo>({
    url: '/auth/me',
    method: 'GET'
  })
}

export function fetchLogout() {
  return request<{ detail?: string }>({
    url: '/auth/logout',
    method: 'POST'
  })
}

export function fetchRefresh() {
  return request<TokenResponse>({
    url: '/auth/refresh',
    method: 'POST'
  })
}
