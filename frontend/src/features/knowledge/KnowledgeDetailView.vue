<script setup lang="ts">
/**
 * KnowledgeDetailView — KB 详情页(头部 + Tabs + 各 tab 内容)。
 *
 * Phase 5 改造:
 *  - 8 色 stat-pill → StatusPill { kind: 'kb-doc', ... }(去 #22c55e / #f59e0b /
 *    var(--sage-error) 硬编码)
 *  - Tabs 原语(plan §1.2)
 *  - Breadcrumb 原语
 *  - sage-btn-primary / action-link → Button
 *  - 加载 / 错误 / 空态 → Spinner / EmptyState
 *  - 自实现 breadcrumb 自定义 key(KB 名可能长)
 *  - kb-stats / kb-avatar 大块色硬编码 → 语义 token
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { ApiError } from '@/shared/request'
import {
  Button, Tabs, Breadcrumb, EmptyState, Spinner, StatusPill,
} from '@/shared/components'
import type { TabItem } from '@/shared/components'
import DocumentsTab from '@/features/knowledge/components/KBDetailTabs/DocumentsTab.vue'
import SearchTestTab from '@/features/knowledge/components/KBDetailTabs/SearchTestTab.vue'
import AccessTab from '@/features/knowledge/components/KBDetailTabs/AccessTab.vue'
import SettingsTab from '@/features/knowledge/components/KBDetailTabs/SettingsTab.vue'

type TabName = 'documents' | 'search' | 'access' | 'settings'
type LoadState = 'loading' | 'loaded' | 'not_found' | 'forbidden'

const route = useRoute()
const router = useRouter()
const store = useKnowledgeStore()
const workspaceStore = useWorkspaceStore()

const kbId = computed(() => route.params.kbId as string)

const currentKB = computed(() =>
  store.knowledgeBases.find(kb => kb.id === kbId.value) || store.currentKB
)

const loadState = ref<LoadState>('loading')

const validTabs: TabName[] = ['documents', 'search', 'access', 'settings']
const activeTab = ref<TabName>(((route.query.tab as TabName) || 'documents') as TabName)

const tabs: TabItem[] = [
  { value: 'documents', label: '文档' },
  { value: 'search', label: '检索测试' },
  { value: 'access', label: '访问权限' },
  { value: 'settings', label: '设置' },
]

// Tab 变化 → URL 同步
watch(activeTab, (t) => {
  if (route.query.tab !== t) {
    router.replace({ query: { ...route.query, tab: t } })
  }
})
// 浏览器前进/后退 → 反向同步
watch(() => route.query.tab, (t) => {
  const v = t as TabName
  if (v && validTabs.includes(v)) {
    activeTab.value = v
  } else if (!t) {
    activeTab.value = 'documents'
  }
})

async function loadKB() {
  loadState.value = 'loading'
  try {
    if (store.knowledgeBases.length === 0 && workspaceStore.currentWorkspace) {
      await store.fetchKBs(workspaceStore.currentWorkspace.id)
    }
    let kb = store.knowledgeBases.find(k => k.id === kbId.value)
    if (kb) {
      try {
        await store.selectKB(kb)
      } catch (inner) {
        console.warn('[KnowledgeDetailView] documents load failed; KB shell still rendered', inner)
      }
      loadState.value = 'loaded'
      return
    }
    try {
      kb = await store.fetchSingleKB(kbId.value)
      if (kb) {
        try {
          await store.selectKB(kb)
        } catch (inner) {
          console.warn('[KnowledgeDetailView] documents load failed after single-KB fetch', inner)
        }
        loadState.value = 'loaded'
      } else {
        loadState.value = 'not_found'
      }
    } catch (e: unknown) {
      if (e instanceof ApiError && e.status === 403) {
        loadState.value = 'forbidden'
      } else {
        loadState.value = 'not_found'
      }
    }
  } catch (e: unknown) {
    console.error('[KnowledgeDetailView] loadKB top-level failure', e)
    loadState.value = 'not_found'
  }
}

onMounted(loadKB)
watch(kbId, () => loadKB())

onUnmounted(() => {
  store.resetKBDetail()
})

function goBack() { router.push('/knowledge') }
function goRagChat() {
  router.push({ path: `/knowledge/${kbId.value}/chat`, query: { kbIds: kbId.value } })
}

const breadcrumbItems = computed(() => [
  { label: '知识库', onClick: goBack },
  { label: currentKB.value?.name || '知识库详情' },
])
</script>

<template>
  <div class="kb-detail">
    <Breadcrumb :items="breadcrumbItems" />

    <!-- Terminal empty states -->
    <EmptyState
      v-if="loadState === 'not_found'"
      title="未找到该知识库"
      description="可能链接已失效,或该知识库已被删除。"
    >
      <template #icon>
        <span
          class="kb-detail__empty-icon"
          aria-hidden="true"
        >🔍</span>
      </template>
      <Button
        variant="primary"
        size="md"
        @click="goBack"
      >
        返回知识库列表
      </Button>
    </EmptyState>

    <EmptyState
      v-else-if="loadState === 'forbidden'"
      title="无权访问该知识库"
      description="该知识库存在,但你当前没有访问权限。请联系工作空间管理员。"
    >
      <template #icon>
        <span
          class="kb-detail__empty-icon"
          aria-hidden="true"
        >🔒</span>
      </template>
      <Button
        variant="primary"
        size="md"
        @click="goBack"
      >
        返回知识库列表
      </Button>
    </EmptyState>

    <template v-else-if="loadState === 'loaded'">
      <!-- KB header card -->
      <div class="kb-info-card">
        <div class="kb-avatar-lg">
          {{ currentKB?.name?.slice(0, 2).toUpperCase() || 'KB' }}
        </div>
        <div class="kb-info-body">
          <h2 class="kb-info-name">
            {{ currentKB?.name || '加载中…' }}
          </h2>
          <p
            v-if="currentKB?.description"
            class="kb-desc"
          >
            {{ currentKB.description }}
          </p>
          <p
            v-else
            class="kb-desc kb-desc--muted"
          >
            暂无描述
          </p>
          <div class="kb-stats">
            <span class="kb-stats__count">📄 {{ currentKB?.document_count ?? 0 }} 文档</span>
            <StatusPill
              v-if="currentKB?.ready_document_count"
              :status="{ kind: 'kb-doc', status: 'ready' }"
              :label="`✓ ${currentKB.ready_document_count} 就绪`"
              class="kb-stats__pill"
            />
            <StatusPill
              v-if="currentKB?.processing_document_count"
              :status="{ kind: 'kb-doc', status: 'parsing' }"
              :label="`⟳ ${currentKB.processing_document_count} 处理中`"
              class="kb-stats__pill"
            />
            <StatusPill
              v-if="currentKB?.failed_document_count"
              :status="{ kind: 'kb-doc', status: 'failed' }"
              :label="`⚠ ${currentKB.failed_document_count} 失败`"
              class="kb-stats__pill"
            />
            <span
              v-if="currentKB?.chunk_count"
              class="kb-stats__count"
            >🧩 {{ currentKB.chunk_count }} 分块</span>
          </div>
        </div>
        <div class="kb-actions">
          <Button
            variant="primary"
            size="md"
            @click="goRagChat"
          >
            💬 在 RAG Chat 中试用
          </Button>
        </div>
      </div>

      <!-- Tabs -->
      <Tabs
        v-model="activeTab"
        :items="tabs"
      />

      <div class="tab-content">
        <DocumentsTab
          v-if="activeTab === 'documents'"
          :kb-id="kbId"
        />
        <SearchTestTab
          v-else-if="activeTab === 'search'"
          :kb-id="kbId"
        />
        <AccessTab
          v-else-if="activeTab === 'access'"
          :kb-id="kbId"
        />
        <SettingsTab
          v-else-if="activeTab === 'settings'"
          :kb-id="kbId"
        />
      </div>
    </template>

    <div
      v-else-if="loadState === 'loading'"
      class="kb-detail__loading"
    >
      <Spinner label="加载知识库" />
    </div>
  </div>
</template>

<style lang="scss" scoped>
.kb-detail { max-width: 1100px; margin: 0 auto; }

.kb-info-card {
  display: flex; align-items: center; gap: var(--space-lg);
  padding: var(--space-lg);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-lg);
  margin-bottom: var(--space-md);
}
.kb-avatar-lg {
  width: 64px; height: 64px; flex-shrink: 0;
  background: linear-gradient(135deg, var(--color-accent-500), var(--color-accent-400));
  color: var(--color-text-on-accent);
  border-radius: var(--radius-lg);
  display: flex; align-items: center; justify-content: center;
  font-family: var(--font-display);
  font-weight: var(--font-bold);
  font-size: var(--text-xl);
}
.kb-info-body { flex: 1; min-width: 0; }
.kb-info-name {
  margin: 0 0 4px;
  font-family: var(--font-display);
  font-size: var(--text-xl);
  line-height: var(--lh-snug);
  color: var(--color-text-heading);
}
.kb-desc {
  margin: 0 0 var(--space-sm);
  font-size: var(--text-sm); color: var(--color-text-secondary);
  &--muted { color: var(--color-text-muted); font-style: italic; }
}
.kb-stats { display: flex; gap: var(--space-sm); flex-wrap: wrap; align-items: center; }
.kb-stats__count {
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
}
.kb-stats__pill {
  font-size: var(--text-xs);
}
.kb-actions { display: flex; flex-direction: column; gap: var(--space-sm); }

.tab-content { padding-top: var(--space-sm); }

.kb-detail__empty-icon {
  font-size: 48px;
  opacity: 0.7;
  display: inline-block;
}
.kb-detail__loading {
  padding: var(--space-3xl);
  display: flex; justify-content: center;
}

@media (max-width: 720px) {
  .kb-info-card { flex-direction: column; align-items: flex-start; }
  .kb-actions { width: 100%; }
}
</style>
