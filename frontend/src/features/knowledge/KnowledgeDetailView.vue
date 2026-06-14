<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { ApiError } from '@/shared/request'
import DocumentsTab from '@/features/knowledge/components/KBDetailTabs/DocumentsTab.vue'
import SearchTestTab from '@/features/knowledge/components/KBDetailTabs/SearchTestTab.vue'
import AccessTab from '@/features/knowledge/components/KBDetailTabs/AccessTab.vue'
import SettingsTab from '@/features/knowledge/components/KBDetailTabs/SettingsTab.vue'

type TabName = 'documents' | 'search' | 'access' | 'settings'
// Tri-state load result: 'loading' is the initial value; 'loaded' once we
// have currentKB; 'not_found' / 'forbidden' are terminal and render
// distinct empty states (Phase 1.1 hotfix — without this the user just sees
// a permanent "加载中…" + a blank KB header).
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

const activeTab = ref<TabName>(((route.query.tab as TabName) || 'documents') as TabName)
const validTabs: TabName[] = ['documents', 'search', 'access', 'settings']

function setTab(t: TabName) {
  activeTab.value = t
  // 用 router.replace 不留历史,避免在 tab 间切换堆栈增长
  router.replace({ query: { ...route.query, tab: t } })
}

// 浏览器前进/后退 → 反向同步到 activeTab
watch(() => route.query.tab, (t) => {
  const v = t as TabName
  if (v && validTabs.includes(v)) {
    activeTab.value = v
  } else if (!t) {
    activeTab.value = 'documents'
  }
})

// 直刷新场景:list 缓存里没这条 KB,需要单独拉一次拿到聚合字段
// (P0.8 修复了 GET /knowledge-bases/:id 现在返回 document_count 等)
//
// Phase 1.1 hotfix: previously the catch swallowed the error and the UI
// hung on "加载中…" forever. Now we inspect the ApiError status and flip
// loadState to a terminal value so the template renders a real empty state.
async function loadKB() {
  // Phase 1.1 hotfix: every code path MUST terminate loadState. Previously
  // ``selectKB`` (which calls loadDocuments) could throw on a permissions
  // / network error mid-flight, leaving loadState stuck on 'loading' —
  // the user just saw a blank header. We now wrap the whole function in
  // a try/catch so a transient documents-list failure can never block the
  // KB header + tab navigation from rendering.
  loadState.value = 'loading'
  try {
    if (store.knowledgeBases.length === 0 && workspaceStore.currentWorkspace) {
      await store.fetchKBs(workspaceStore.currentWorkspace.id)
    }
    let kb = store.knowledgeBases.find(k => k.id === kbId.value)
    if (kb) {
      // selectKB also kicks off loadDocuments — we don't want a doc-list
      // 403 / 5xx to mask the KB header, so we let the user see the KB
      // shell and the document tab will show its own error inline.
      try {
        await store.selectKB(kb)
      } catch (inner) {
        // currentKB is set by selectKB BEFORE the documents call, so even
        // if the doc fetch blows up, currentKB is now populated and the
        // template can render. Log it for the dev console.
        // eslint-disable-next-line no-console
        console.warn('[KnowledgeDetailView] documents load failed; KB shell still rendered', inner)
      }
      loadState.value = 'loaded'
      return
    }
    // 直接刷新或跨工作空间深链:走单一 KB 端点拿聚合
    try {
      kb = await store.fetchSingleKB(kbId.value)
      if (kb) {
        try {
          await store.selectKB(kb)
        } catch (inner) {
          // eslint-disable-next-line no-console
          console.warn('[KnowledgeDetailView] documents load failed after single-KB fetch', inner)
        }
        loadState.value = 'loaded'
      } else {
        loadState.value = 'not_found'
      }
    } catch (e: any) {
      // 404 = no such KB; 403 = exists but no membership. Anything else is
      // a real error and we surface it as not_found (the user can navigate
      // back; the real error has already been toasted by request/index.ts).
      if (e instanceof ApiError && e.status === 403) {
        loadState.value = 'forbidden'
      } else {
        loadState.value = 'not_found'
      }
    }
  } catch (e: any) {
    // Top-level safety net: if fetchKBs itself throws (workspace not
    // loaded, network blip, etc.) we still need a terminal state.
    // eslint-disable-next-line no-console
    console.error('[KnowledgeDetailView] loadKB top-level failure', e)
    loadState.value = 'not_found'
  }
}

onMounted(loadKB)
// If the user navigates between KBs without unmounting (unlikely but
// possible via in-app links), reset the state and re-load.
watch(kbId, () => loadKB())

onUnmounted(() => {
  store.resetKBDetail()
})

function goBack() { router.push('/knowledge') }
function goRagChat() {
  router.push({ path: `/knowledge/${kbId.value}/chat`, query: { kbIds: kbId.value } })
}
</script>

<template>
  <div class="kb-detail">
    <!-- Breadcrumb (always visible so user can back out of any state) -->
    <div class="breadcrumb">
      <button class="bc-link" @click="goBack">← 知识库</button>
      <span class="bc-sep">/</span>
      <span class="bc-current">{{ currentKB?.name || '知识库详情' }}</span>
    </div>

    <!-- Terminal empty states (Phase 1.1 hotfix) -->
    <div v-if="loadState === 'not_found'" class="empty-state">
      <div class="empty-icon">🔍</div>
      <h3>未找到该知识库</h3>
      <p>可能链接已失效,或该知识库已被删除。</p>
      <button class="sage-btn-primary" @click="goBack">返回知识库列表</button>
    </div>
    <div v-else-if="loadState === 'forbidden'" class="empty-state">
      <div class="empty-icon">🔒</div>
      <h3>无权访问该知识库</h3>
      <p>该知识库存在,但你当前没有访问权限。请联系工作空间管理员。</p>
      <button class="sage-btn-primary" @click="goBack">返回知识库列表</button>
    </div>

    <template v-else-if="loadState === 'loaded'">
      <!-- KB header card -->
      <div class="kb-info-card">
        <div class="kb-avatar-lg">
          {{ currentKB?.name?.slice(0, 2).toUpperCase() || 'KB' }}
        </div>
        <div class="kb-info-body">
          <h2>{{ currentKB?.name || '加载中…' }}</h2>
          <p v-if="currentKB?.description" class="kb-desc">{{ currentKB.description }}</p>
          <p v-else class="kb-desc muted">暂无描述</p>
          <div class="kb-stats">
            <span class="stat-pill">📄 {{ currentKB?.document_count ?? 0 }} 文档</span>
            <span v-if="currentKB?.ready_document_count" class="stat-pill ok">
              ✓ {{ currentKB.ready_document_count }} 就绪
            </span>
            <span v-if="currentKB?.processing_document_count" class="stat-pill pending">
              ⟳ {{ currentKB.processing_document_count }} 处理中
            </span>
            <span v-if="currentKB?.failed_document_count" class="stat-pill err">
              ⚠ {{ currentKB.failed_document_count }} 失败
            </span>
            <span v-if="currentKB?.chunk_count" class="stat-pill">
              🧩 {{ currentKB.chunk_count }} 分块
            </span>
          </div>
        </div>
        <div class="kb-actions">
          <button class="action-link primary" @click="goRagChat">💬 在 RAG Chat 中试用</button>
        </div>
      </div>

      <!-- Tabs -->
      <nav class="tabs" role="tablist">
        <button
          v-for="t in (['documents','search','access','settings'] as TabName[])"
          :key="t"
          role="tab"
          :aria-selected="activeTab === t"
          class="tab"
          :class="{ active: activeTab === t }"
          @click="setTab(t)"
        >
          <span>{{ ({ documents: '文档', search: '检索测试', access: '访问权限', settings: '设置' } as Record<TabName, string>)[t] }}</span>
        </button>
      </nav>

      <!-- Tab content -->
      <div class="tab-content">
        <DocumentsTab v-if="activeTab === 'documents'" :kb-id="kbId" />
        <SearchTestTab v-else-if="activeTab === 'search'" :kb-id="kbId" />
        <AccessTab v-else-if="activeTab === 'access'" :kb-id="kbId" />
        <SettingsTab v-else-if="activeTab === 'settings'" :kb-id="kbId" />
      </div>
    </template>

    <!-- Initial loading skeleton -->
    <div v-else-if="loadState === 'loading'" class="loading-state">
      <span>加载中…</span>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.kb-detail { max-width: 1100px; margin: 0 auto; }

.breadcrumb {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: var(--space-md); font-size: var(--text-sm);
}
.bc-link { background: transparent; border: none; cursor: pointer; color: var(--sage-accent-light); padding: 0;
  &:hover { text-decoration: underline; } }
.bc-sep { color: var(--sage-text-muted); }
.bc-current { color: var(--sage-text-primary); font-weight: var(--font-medium); }

.kb-info-card {
  display: flex; align-items: center; gap: var(--space-lg);
  padding: var(--space-lg);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-lg);
  margin-bottom: var(--space-md);
}
.kb-avatar-lg {
  width: 64px; height: 64px; flex-shrink: 0;
  background: linear-gradient(135deg, var(--sage-accent), var(--sage-accent-light));
  color: white; border-radius: var(--radius-lg);
  display: flex; align-items: center; justify-content: center;
  font-weight: var(--font-bold); font-size: var(--text-xl);
}
.kb-info-body { flex: 1; min-width: 0; }
.kb-info-body h2 { margin: 0 0 4px; font-size: var(--text-xl); }
.kb-desc {
  margin: 0 0 var(--space-sm);
  font-size: var(--text-sm); color: var(--sage-text-secondary);
  &.muted { color: var(--sage-text-muted); font-style: italic; }
}
.kb-stats { display: flex; gap: var(--space-sm); flex-wrap: wrap; }
.stat-pill {
  font-size: var(--text-xs);
  padding: 2px 8px;
  border-radius: var(--radius-full);
  background: var(--sage-surface-hover);
  color: var(--sage-text-secondary);
  &.ok { background: rgba(34, 197, 94, 0.15); color: #22c55e; }
  &.pending { background: rgba(245, 158, 11, 0.15); color: #f59e0b; }
  &.err { background: rgba(239, 68, 68, 0.15); color: var(--sage-error); }
}
.kb-actions { display: flex; flex-direction: column; gap: var(--space-sm); }
.action-link {
  padding: 8px 16px; border-radius: var(--radius-md);
  background: var(--sage-surface-active); color: var(--sage-text-primary);
  border: 1px solid var(--sage-surface-active);
  font-size: var(--text-sm); cursor: pointer;
  &:hover { background: var(--sage-accent); color: white; border-color: var(--sage-accent); }
  &.primary { background: var(--sage-accent); color: white; border-color: var(--sage-accent); }
}

.tabs {
  display: flex; gap: var(--space-xs);
  margin: var(--space-md) 0;
  border-bottom: 1px solid var(--sage-surface-active);
}
.tab {
  display: flex; align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: transparent; border: none; cursor: pointer;
  font-size: var(--text-sm); color: var(--sage-text-tertiary);
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  transition: all var(--transition-fast);
  &:hover { color: var(--sage-text-primary); }
  &.active {
    color: var(--sage-accent-light);
    border-bottom-color: var(--sage-accent);
  }
}
.tab-content { padding-top: var(--space-sm); }

/* Phase 1.1 hotfix: terminal empty states for not_found / forbidden and a
   non-perpetual loading skeleton. The previous UI silently rendered a
   blank header + 4 tab buttons with no content when the user landed on a
   KB id they don't have access to (404 / 403 from backend). */
.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: var(--space-3xl) var(--space-xl);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-lg);
  text-align: center;
  h3 { margin: var(--space-md) 0 var(--space-xs); color: var(--sage-text-secondary); font-weight: var(--font-medium); }
  p { margin: 0 0 var(--space-lg); font-size: var(--text-sm); color: var(--sage-text-tertiary); max-width: 420px; }
}
.empty-icon { font-size: 48px; opacity: 0.7; }
.loading-state {
  padding: var(--space-3xl);
  text-align: center;
  color: var(--sage-text-tertiary);
  font-size: var(--text-sm);
}

@media (max-width: 720px) {
  .kb-info-card { flex-direction: column; align-items: flex-start; }
  .kb-actions { width: 100%; }
  .action-link { width: 100%; }
}
</style>
