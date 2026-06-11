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

  async function fetchServers() {
    isLoading.value = true
    try {
      servers.value = await fetchMcpServers()
    } finally {
      isLoading.value = false
    }
  }

  async function addServer(payload: McpServerCreate) {
    const s = await fetchAddMcpServer(payload)
    if (s) servers.value.push(s)
    return s
  }

  async function deleteServer(id: string) {
    await fetchDeleteMcpServer(id)
    servers.value = servers.value.filter(s => s.id !== id)
  }

  async function startServer(id: string) {
    await fetchStartMcp(id)
    await fetchServers()
  }

  async function stopServer(id: string) {
    await fetchStopMcp(id)
    await fetchServers()
  }

  async function restartServer(id: string) {
    await fetchRestartMcp(id)
    await fetchServers()
  }

  return {
    servers, isLoading,
    fetchServers, addServer, deleteServer,
    startServer, stopServer, restartServer
  }
})
