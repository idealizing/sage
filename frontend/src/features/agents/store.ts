import { onSessionChange } from '@/shared/request/shared'
/** Agent, key, and MCP client configuration state. */
import { defineStore } from 'pinia'
import { ref } from 'vue'

import {
  createAgent as apiCreateAgent,
  createAgentKey as apiCreateAgentKey,
  deleteAgent as apiDeleteAgent,
  fetchAgent as apiFetchAgent,
  fetchAgentKeys as apiFetchAgentKeys,
  fetchAgents as apiFetchAgents,
  fetchMcpConfig as apiFetchMcpConfig,
  revokeAgentKey as apiRevokeAgentKey,
  updateAgent as apiUpdateAgent,
  type AgentDetailResponse,
  type AgentKeyListItem,
  type AgentListItem,
  type AgentUpdatePayload,
  type McpConfigResponse,
} from '@/features/agents/api'

export const useAgentsStore = defineStore('agents', () => {
  const agents = ref<AgentListItem[]>([])
  const currentAgent = ref<AgentDetailResponse | null>(null)
  const currentKeys = ref<AgentKeyListItem[]>([])
  const mcpConfig = ref<McpConfigResponse | null>(null)

  const isLoadingAgents = ref(false)
  const isLoadingAgent = ref(false)
  const isLoadingConfig = ref(false)
  const isMutating = ref(false)

  async function loadAgents() {
    isLoadingAgents.value = true
    try {
      agents.value = await apiFetchAgents()
    } finally {
      isLoadingAgents.value = false
    }
  }

  async function loadAgent(agentId: string) {
    isLoadingAgent.value = true
    try {
      currentAgent.value = await apiFetchAgent(agentId)
      currentKeys.value = currentAgent.value.keys
    } finally {
      isLoadingAgent.value = false
    }
  }

  async function loadKeys(agentId: string) {
    currentKeys.value = await apiFetchAgentKeys(agentId)
  }

  async function loadConfig(force = false) {
    if (mcpConfig.value && !force) return mcpConfig.value
    isLoadingConfig.value = true
    try {
      mcpConfig.value = await apiFetchMcpConfig()
      return mcpConfig.value
    } finally {
      isLoadingConfig.value = false
    }
  }

  async function createAgent(payload: Parameters<typeof apiCreateAgent>[0]) {
    isMutating.value = true
    try {
      return await apiCreateAgent(payload)
    } finally {
      isMutating.value = false
    }
  }

  async function updateAgent(agentId: string, payload: AgentUpdatePayload) {
    isMutating.value = true
    try {
      return await apiUpdateAgent(agentId, payload)
    } finally {
      isMutating.value = false
    }
  }

  async function deleteAgentById(agentId: string) {
    isMutating.value = true
    try {
      await apiDeleteAgent(agentId)
    } finally {
      isMutating.value = false
    }
  }

  async function issueKey(agentId: string, name: string) {
    isMutating.value = true
    try {
      return await apiCreateAgentKey(agentId, name)
    } finally {
      isMutating.value = false
    }
  }

  async function revokeKey(keyId: string) {
    isMutating.value = true
    try {
      await apiRevokeAgentKey(keyId)
    } finally {
      isMutating.value = false
    }
  }

  onSessionChange(() => {
    agents.value = []
    currentAgent.value = null
    currentKeys.value = []
    mcpConfig.value = null
  })

  return {
    // state
    agents,
    currentAgent,
    currentKeys,
    mcpConfig,
    isLoadingAgents,
    isLoadingAgent,
    isLoadingConfig,
    isMutating,
    // actions
    loadAgents,
    loadAgent,
    loadKeys,
    loadConfig,
    createAgent,
    updateAgent,
    deleteAgentById,
    issueKey,
    revokeKey,
  }
})
