<script setup lang="ts">
/**
 * MemoryList — 记忆管理列表(含 filter / 表格 / 分页)。
 *
 * Phase 4 改造:
 *  - 5 个 onChange+loadList → setFilterAndLoad 一个 action(store 收口)
 *  - 输入框加 250ms 防抖(useDebounceFn from @vueuse/core,plan §4)
 *  - <input>/<select>/<button> → Input/Select/Pagination 原语
 *  - 8 色硬编码 type-pill → Tag variant 映射
 *  - "加载中" / "失败 / 重试" / "空态" → Spinner / Alert / EmptyState
 *  - `<table>` 行加 role=button + tabindex + Enter/Space 键盘可达
 *  - 错用 `(e: any)` 改用真实 Event
 *  - TYPE_LABEL/SOURCE_LABEL/fmtDate/pct 走 shared/utils/{labels,format}
 *
 * rc.2 改造:
 *  - 顶部 lifecycle Tabs(active / forgotten / all);默认 active
 *  - 列表行加生命周期徽章(forgotten / pinned / TTL 倒计时 / goal 进度)
 *  - lifecycle != active 时显示"语义搜索退化为子串匹配"提示
 */
import { useDebounceFn } from '@vueuse/core'
import { computed } from 'vue'
import { useMemoryStore } from '@/features/memory/store'
import type { LifecycleFilter, MemoryDetail, MemoryType } from '@/features/memory/api'
import { fmtDate, pct } from '@/shared/utils/format'
import { typeLabel, sourceLabel } from '@/shared/utils/labels'
import {
  Input, Select, Button, Tag, Tabs, Pagination, EmptyState, Alert,
} from '@/shared/components'
import type { SelectOption, TabItem } from '@/shared/components'

const emit = defineEmits<{
  openDetail: [key: string]
}>()

const memoryStore = useMemoryStore()

// 搜索防抖:输入即改 store 的 filters.query(响应式),但 reload 250ms 后才发
const debouncedQueryReload = useDebounceFn((v: string) => {
  void memoryStore.setFilterAndLoad('query', v)
}, 250)

// 输入即改 store(让 Input 的 v-model 立即反映),但 reload 走防抖
function onQueryInput(v: string) {
  memoryStore.setFilter('query', v)
  debouncedQueryReload(v)
}

function onTypeChange(v: string | number) {
  void memoryStore.setFilterAndLoad('type', v as '' | MemoryType)
}
function onSourceChange(v: string | number) {
  void memoryStore.setFilterAndLoad('source', String(v))
}
function onMinConfChange(v: number) {
  void memoryStore.setFilterAndLoad('min_confidence', v)
}
function onLifecycleChange(v: string | number) {
  void memoryStore.setFilterAndLoad('lifecycle', v as LifecycleFilter)
}
function onReset() {
  memoryStore.resetFilters()
  void memoryStore.loadList()
}

const totalPages = computed(() =>
  Math.max(1, Math.ceil(memoryStore.total / memoryStore.pageSize))
)

const TYPE_OPTIONS: SelectOption[] = [
  { value: '', label: '全部类型' },
  { value: 'preference', label: '偏好' },
  { value: 'fact', label: '事实' },
  { value: 'entity', label: '实体' },
  { value: 'event', label: '事件' },
  { value: 'goal', label: '目标' },
]

const SOURCE_OPTIONS: SelectOption[] = [
  { value: '', label: '全部来源' },
  { value: 'chat', label: 'Chat' },
  { value: 'mcp', label: 'MCP' },
  { value: 'web', label: 'Web (管理面)' },
]

const LIFECYCLE_TABS: TabItem[] = [
  { value: 'active', label: '活跃' },
  { value: 'forgotten', label: '已遗忘' },
  { value: 'all', label: '全部' },
]

const lifecycleFilterValue = computed<LifecycleFilter>(() => memoryStore.filters.lifecycle)

/** 当前是否走语义搜索 —— 退化提示用。 */
const semanticDegraded = computed(() =>
  Boolean(memoryStore.filters.query.trim()) && memoryStore.filters.lifecycle !== 'active'
)

// 进入抽屉的 keyboard 处理
function rowKey(e: KeyboardEvent, key: string) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    emit('openDetail', key)
  }
}

function memoryTypeVariant(t: string): 'accent' | 'info' | 'success' | 'warning' | 'neutral' {
  switch (t) {
    case 'preference': return 'accent'
    case 'fact': return 'info'
    case 'entity': return 'success'
    case 'event': return 'warning'
    case 'goal': return 'warning'
    default: return 'neutral'
  }
}

/**
 * 计算 TTL 类记忆的剩余天数;过期返回负数。非 TTL / 无 policy 返 null。
 * 列表行的"还剩 N 天 / 已过期"徽章用。
 */
function ttlDaysLeft(m: MemoryDetail): number | null {
  if (!m.forget_policy || m.forget_policy.kind !== 'ttl') return null
  const exp = new Date(m.forget_policy.expires_at).getTime()
  const ms = exp - Date.now()
  return Math.round(ms / 86_400_000)
}

/** Goal 类型的状态徽章文案;非 goal 返 null。 */
function goalStatusLabel(m: MemoryDetail): string | null {
  if (!m.forget_policy || m.forget_policy.kind !== 'goal') return null
  if (m.forget_policy.completed) return '已完成'
  return `进行中(${m.forget_policy.max_age_days}d 兜底)`
}
</script>

<template>
  <div class="memory-list">
    <!-- Lifecycle Tabs(rc.2)-->
    <Tabs
      :model-value="lifecycleFilterValue"
      :items="LIFECYCLE_TABS"
      @update:model-value="onLifecycleChange"
    />

    <!-- Filter row -->
    <div class="memory-list__filters">
      <Input
        :model-value="memoryStore.filters.query"
        type="search"
        inputmode="search"
        :placeholder="semanticDegraded ? '🔍 子串匹配(已遗忘记忆无 vector,不支持语义)...' : '🔍 语义搜索记忆内容...'"
        class="memory-list__search"
        @update:model-value="(v) => onQueryInput(String(v))"
      />
      <Select
        :model-value="memoryStore.filters.type"
        :options="TYPE_OPTIONS"
        size="sm"
        @update:model-value="onTypeChange"
      />
      <Select
        :model-value="memoryStore.filters.source"
        :options="SOURCE_OPTIONS"
        size="sm"
        @update:model-value="onSourceChange"
      />
      <label class="memory-list__conf">
        <span>置信度 ≥ {{ Math.round(memoryStore.filters.min_confidence * 100) }}%</span>
        <input
          :value="memoryStore.filters.min_confidence"
          type="range"
          min="0"
          max="1"
          step="0.05"
          @input="(e) => onMinConfChange(Number((e.target as HTMLInputElement).value))"
        >
      </label>
      <Button
        variant="secondary"
        size="sm"
        @click="onReset"
      >
        重置
      </Button>
    </div>

    <!-- 语义搜索退化提示(lifecycle != active 时)-->
    <Alert
      v-if="semanticDegraded"
      variant="info"
    >
      已遗忘记忆的向量已硬删,搜索退化为内容子串匹配(不区分大小写)。
    </Alert>

    <!-- Table -->
    <div class="memory-list__table-wrap">
      <table
        v-if="!memoryStore.isLoadingList && memoryStore.memories.length > 0"
        class="memory-list__table"
      >
        <thead>
          <tr>
            <th style="width: 50%">
              内容
            </th>
            <th style="width: 8%">
              类型
            </th>
            <th style="width: 14%">
              生命周期
            </th>
            <th style="width: 8%">
              置信度
            </th>
            <th style="width: 8%">
              来源
            </th>
            <th style="width: 12%">
              创建时间
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="m in memoryStore.memories"
            :key="m.key"
            class="memory-list__row"
            :class="{ 'memory-list__row--forgotten': m.lifecycle === 'forgotten' }"
            role="button"
            tabindex="0"
            :aria-label="`查看记忆: ${m.content.slice(0, 40)}`"
            @click="emit('openDetail', m.key)"
            @keydown="(e) => rowKey(e, m.key)"
          >
            <td class="memory-list__cell-content">
              <span class="memory-list__content-text">{{ m.content }}</span>
              <span
                v-if="m.score != null"
                class="memory-list__score numeric"
              >{{ m.score.toFixed(2) }}</span>
            </td>
            <td>
              <Tag
                :variant="memoryTypeVariant(m.type)"
                size="sm"
              >
                {{ typeLabel(m.type) }}
              </Tag>
            </td>
            <td class="memory-list__lifecycle">
              <!-- 生命周期徽章组合(rc.2)-->
              <Tag
                v-if="m.lifecycle === 'forgotten'"
                variant="neutral"
                size="sm"
              >
                已遗忘
              </Tag>
              <Tag
                v-else-if="m.is_pinned"
                variant="accent"
                size="sm"
              >
                📌 已钉选
              </Tag>
              <template v-else-if="m.forget_policy?.kind === 'ttl'">
                <Tag
                  :variant="(ttlDaysLeft(m) ?? 0) < 7 ? 'warning' : 'info'"
                  size="sm"
                >
                  <template v-if="(ttlDaysLeft(m) ?? 0) < 0">
                    待清理
                  </template>
                  <template v-else>
                    {{ ttlDaysLeft(m) }}天后过期
                  </template>
                </Tag>
              </template>
              <template v-else-if="m.forget_policy?.kind === 'goal'">
                <Tag
                  :variant="m.forget_policy.completed ? 'success' : 'warning'"
                  size="sm"
                >
                  {{ goalStatusLabel(m) }}
                </Tag>
              </template>
              <span
                v-else
                class="memory-list__lifecycle-empty"
              >—</span>
            </td>
            <td class="numeric">
              {{ pct(m.confidence) }}
            </td>
            <td>{{ sourceLabel(m.source) }}</td>
            <td class="memory-list__date numeric">
              {{ fmtDate(m.created_at) }}
            </td>
          </tr>
        </tbody>
      </table>

      <div
        v-else-if="memoryStore.isLoadingList"
        class="memory-list__loading"
      >
        加载中…
      </div>
      <Alert
        v-else-if="memoryStore.listError"
        variant="error"
        :title="'加载失败'"
      >
        {{ memoryStore.listError }}
        <template #footer>
          <Button
            variant="primary"
            size="sm"
            @click="memoryStore.loadList()"
          >
            重试
          </Button>
        </template>
      </Alert>
      <EmptyState
        v-else-if="memoryStore.filters.lifecycle === 'forgotten'"
        title="没有已遗忘的记忆"
        description="过期 TTL / 已完成目标 / 手动 forget 的记忆会出现在这里。"
      />
      <EmptyState
        v-else
        title="暂无符合条件的记忆"
        description="在 Chat 中说出你的偏好/事实,系统会自动写入这里。"
      />
    </div>

    <!-- Pagination -->
    <div
      v-if="memoryStore.total > 0"
      class="memory-list__pager"
    >
      <span class="memory-list__pager-info numeric">
        共 {{ memoryStore.total }} 条 · 第 {{ memoryStore.page }} / {{ totalPages }} 页
      </span>
      <Pagination
        :page="memoryStore.page"
        :total="memoryStore.total"
        :page-size="memoryStore.pageSize"
        @update:page="(p) => memoryStore.setPageAndLoad(p)"
      />
    </div>
  </div>
</template>

<style lang="scss" scoped>
.memory-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.memory-list__filters {
  display: flex;
  gap: var(--space-sm);
  align-items: center;
  flex-wrap: wrap;
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
}
.memory-list__search {
  flex: 1;
  min-width: 220px;
}
.memory-list__conf {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);

  input[type="range"] { width: 110px; }
}

.memory-list__table-wrap {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  overflow: hidden;
}
.memory-list__table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}
.memory-list__table th,
.memory-list__table td {
  text-align: left;
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-hairline);
}
.memory-list__table th {
  background: var(--color-bg-hover);
  color: var(--color-text-tertiary);
  font-weight: var(--font-medium);
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.memory-list__table tbody tr:last-child td {
  border-bottom: none;
}

.memory-list__row {
  cursor: pointer;
  transition: background var(--transition-fast);

  &:hover { background: var(--color-bg-hover); }
  &:focus-visible {
    outline: none;
    box-shadow: var(--ring-focus);
  }
}

.memory-list__row--forgotten {
  // 已遗忘记忆视觉降权:整行半透明 + 内容删除线
  opacity: 0.6;

  .memory-list__content-text {
    text-decoration: line-through;
    text-decoration-color: var(--color-text-tertiary);
  }
}

.memory-list__cell-content {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}
.memory-list__content-text {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  line-height: var(--lh-base);
  color: var(--color-text-primary);
}
.memory-list__score {
  font-size: var(--text-xs);
  padding: 1px 6px;
  border-radius: var(--radius-full);
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  flex-shrink: 0;
  font-family: var(--font-mono);
}
.memory-list__date {
  color: var(--color-text-tertiary);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.memory-list__lifecycle {
  font-size: var(--text-xs);
}
.memory-list__lifecycle-empty {
  color: var(--color-text-tertiary);
}

.memory-list__loading {
  padding: var(--space-3xl) var(--space-xl);
  text-align: center;
  color: var(--color-text-tertiary);
}

.memory-list__pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-sm) 0;
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.memory-list__pager-info {
  font-family: var(--font-mono);
}
</style>
