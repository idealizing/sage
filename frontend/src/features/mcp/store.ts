import { onSessionChange } from '@/shared/request/shared'
import { defineStore } from 'pinia'
import { ref } from 'vue'
import {
  fetchMcpServers,
  fetchAddMcpServer,
  fetchDeleteMcpServer,
  fetchStartMcp,
  fetchStopMcp,
  fetchRestartMcp
} from '@/features/mcp/api'
import type { McpServerItem, McpServerCreate } from '@/features/mcp/api'

export type McpServer = McpServerItem
export type McpServerForm = McpServerCreate

export const useMcpStore = defineStore('mcp', () => {
  const servers = ref<McpServer[]>([])
  const isLoading = ref(false)
  const isAuthorized = ref(false)
  let adminPassword = ''

  async function fetchServers() {
    if (!adminPassword) throw new Error('请先输入 MCP 管理口令')
    isLoading.value = true
    try {
      servers.value = await fetchMcpServers(adminPassword)
      isAuthorized.value = true
    } catch (error: unknown) {
      isAuthorized.value = false
      throw error
    } finally {
      isLoading.value = false
    }
  }

  async function authorize(password: string) {
    adminPassword = password
    try {
      await fetchServers()
    } catch (error: unknown) {
      adminPassword = ''
      throw error
    }
  }

  async function addServer(payload: McpServerCreate) {
    const s = await fetchAddMcpServer(payload, adminPassword)
    if (s) servers.value.push(s)
    return s
  }

  async function deleteServer(id: string) {
    await fetchDeleteMcpServer(id, adminPassword)
    servers.value = servers.value.filter(s => s.id !== id)
  }

  async function startServer(id: string) {
    await fetchStartMcp(id, adminPassword)
    await fetchServers()
  }

  async function stopServer(id: string) {
    await fetchStopMcp(id, adminPassword)
    await fetchServers()
  }

  async function restartServer(id: string) {
    await fetchRestartMcp(id, adminPassword)
    await fetchServers()
  }

  onSessionChange(() => {
    servers.value = []
    adminPassword = ''
    isAuthorized.value = false
    isLoading.value = false
  })

  return {
    servers, isLoading, isAuthorized,
    authorize, fetchServers, addServer, deleteServer,
    startServer, stopServer, restartServer
  }
})
