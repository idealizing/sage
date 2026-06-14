/**
 * Pinia store for the Agent 管理 feature.
 *
 * State:
 *   - `agents`             cached list of AgentListItem (the page-list view)
 *   - `currentAgent`       the AgentDetailResponse for the open detail page
 *   - `currentPlaintextKey` plaintext API key from a freshly-issued key;
 *                          in-memory only, never persisted (P0 #4 lifecycle).
 *                          Cleared via `clearCurrentKey()` on dialog close.
 *   - `mcpConfig`          result of GET /sage-mcp/config (cached for the
 *                          session so we don't re-fetch on every dialog open)
 *
 * Note: the user should generally use the page-level composable wrappers
 *       (`loadAgents`, `loadAgent`, `issueKey`, `revokeKey`) rather than poking
 *       at refs directly, to keep the loading flags in sync.
 */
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
  /** P0 #4: plaintext key held in memory only; cleared on dialog close. */
  const currentPlaintextKey = ref<string | null>(null)
  const mcpConfig = ref<McpConfigResponse | null>(null)

  const isLoadingAgents = ref(false)
  const isLoadingAgent = ref(false)
  const isLoadingConfig = ref(false)
  const isMutating = ref(false)

  async function loadAgents(workspaceId: string) {
    isLoadingAgents.value = true
    try {
      agents.value = await apiFetchAgents(workspaceId)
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
      const resp = await apiCreateAgentKey(agentId, name)
      // Hold the plaintext key in memory; cleared on dialog close.
      currentPlaintextKey.value = resp.plaintext
      return resp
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

  /** P0 #4: clear in-memory plaintext when the dialog closes. */
  function clearCurrentKey() {
    currentPlaintextKey.value = null
  }

  return {
    // state
    agents,
    currentAgent,
    currentKeys,
    currentPlaintextKey,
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
    clearCurrentKey,
  }
})
