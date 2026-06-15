<script setup lang="ts">
/**
 * MemoryDistribution — 记忆分布散点(PCA / UMAP / t-SNE)。
 *
 * Phase 4 改造:
 *  - canvas 尺寸改 useResizeObserver(原写死 400px,改响应容器)
 *  - "重新计算" 按钮改 Button
 *  - select 改 Select 原语
 *  - type-pill 单色 → Tag variant
 *  - "查看完整详情" 按钮改 link variant
 *  - 空 / 加载 / 节点 详情面板统一样式
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useMemoryStore } from '@/features/memory/store'
import { useResizeObserver } from '@/shared/composables/useResizeObserver'
import { typeLabel } from '@/shared/utils/labels'
import { pct } from '@/shared/utils/format'
import { Button, Select, Tag, EmptyState } from '@/shared/components'
import type { SelectOption } from '@/shared/components'

const emit = defineEmits<{
  openDetail: [key: string]
}>()

const memoryStore = useMemoryStore()
const method = ref<'pca' | 'umap' | 'tsne'>('pca')
const loading = ref(false)
const canvasRef = ref<HTMLCanvasElement | null>(null)
const containerRef = ref<HTMLElement | null>(null)
const tooltip = ref<{ x: number; y: number; content: string; key: string } | null>(null)
const selectedKey = ref<string | null>(null)

// 12 色调色板,顺序固定(原 CLUSTER_COLORS 替换为 token-based)
const CLUSTER_COLORS = [
  '#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de',
  '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc', '#48b8d0',
  '#5F7969', '#9AB09F',
]

const METHOD_OPTIONS: SelectOption[] = [
  { value: 'pca', label: 'PCA (最快)' },
  { value: 'umap', label: 'UMAP (效果好)' },
  { value: 'tsne', label: 't-SNE (小数据)' },
]

const points = computed(() => memoryStore.points)

async function loadViz() {
  loading.value = true
  selectedKey.value = null
  try {
    await memoryStore.loadVisualization(method.value)
    await nextTick()
    drawScatter()
  } finally {
    loading.value = false
  }
}

onMounted(loadViz)
watch(method, loadViz)

function memoryTypeVariant(t: string): 'accent' | 'info' | 'success' | 'warning' | 'neutral' {
  switch (t) {
    case 'preference': return 'accent'
    case 'fact': return 'info'
    case 'entity': return 'success'
    case 'event': return 'warning'
    case 'unknown': return 'neutral'
    default: return 'neutral'
  }
}

// 容器尺寸变化 → 重绘(从 useResizeObserver 拿到 entry.contentRect)
useResizeObserver(containerRef, () => {
  drawScatter()
})

function drawScatter() {
  const c = canvasRef.value
  if (!c || !containerRef.value) return
  const W = (c.width = containerRef.value.clientWidth * 2)
  const H = (c.height = containerRef.value.clientHeight * 2)
  const ctx = c.getContext('2d')!
  ctx.scale(2, 2)
  ctx.clearRect(0, 0, W, H)

  const pad = 30
  const pw = containerRef.value.clientWidth - pad * 2
  const ph = containerRef.value.clientHeight - pad * 2

  ctx.strokeStyle = 'rgba(127,127,127,0.5)'
  ctx.lineWidth = 0.5
  ctx.beginPath()
  ctx.moveTo(pad, pad)
  ctx.lineTo(pad, pad + ph)
  ctx.lineTo(pad + pw, pad + ph)
  ctx.stroke()

  for (const p of points.value) {
    const cx = pad + p.x * pw
    const cy = pad + (1 - p.y) * ph
    const color = CLUSTER_COLORS[p.cluster % CLUSTER_COLORS.length] || '#999'
    const isSelected = p.memory_key === selectedKey.value
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.arc(cx, cy, isSelected ? 8 : 4, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = isSelected ? 'rgba(0,0,0,0.9)' : 'rgba(0,0,0,0.3)'
    ctx.lineWidth = isSelected ? 2 : 0.5
    ctx.stroke()
  }
}

function onCanvasHover(e: MouseEvent) {
  const c = canvasRef.value
  const container = containerRef.value
  if (!c || !container) return
  const rect = container.getBoundingClientRect()
  const mx = (e.clientX - rect.left) / rect.width
  const my = 1 - (e.clientY - rect.top) / rect.height
  let closest: typeof points.value[number] | null = null
  let minDist = 0.05
  for (const p of points.value) {
    const dx = p.x - mx
    const dy = p.y - my
    const d = Math.sqrt(dx * dx + dy * dy)
    if (d < minDist) {
      minDist = d
      closest = p
    }
  }
  if (closest) {
    tooltip.value = {
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
      content: closest.content.slice(0, 80),
      key: closest.memory_key,
    }
  } else {
    tooltip.value = null
  }
}

function onCanvasClick() {
  if (tooltip.value) {
    selectedKey.value = tooltip.value.key
    drawScatter()
  }
}

function openSelected() {
  if (selectedKey.value) emit('openDetail', selectedKey.value)
}
</script>

<template>
  <div class="dist">
    <div class="dist__controls">
      <label class="dist__method">
        <span class="dist__lbl">降维方法</span>
        <Select
          v-model="method"
          :options="METHOD_OPTIONS"
          size="sm"
        />
      </label>
      <Button
        variant="primary"
        size="sm"
        :loading="loading"
        @click="loadViz"
      >
        重新计算
      </Button>
      <span class="dist__hint">点击散点选中 → 详情面板出现 → 可跳转到完整详情</span>
    </div>

    <div
      v-if="points.length > 0"
      class="dist__layout"
    >
      <div
        ref="containerRef"
        class="dist__scatter"
        @mousemove="onCanvasHover"
        @mouseleave="tooltip = null"
        @click="onCanvasClick"
      >
        <canvas
          ref="canvasRef"
          class="dist__canvas"
        />
        <div
          v-if="tooltip"
          class="dist__tooltip"
          :style="{ left: tooltip.x + 12 + 'px', top: tooltip.y - 8 + 'px' }"
        >
          {{ tooltip.content }}
        </div>
      </div>

      <aside class="dist__panel">
        <h4>节点详情</h4>
        <div
          v-if="!selectedKey"
          class="dist__placeholder"
        >
          点击左侧散点查看记忆内容。
        </div>
        <div
          v-else
          class="dist__node"
        >
          <template
            v-for="p in points"
            :key="p.memory_key"
          >
            <div v-if="p.memory_key === selectedKey">
              <div class="dist__row">
                <Tag
                  :variant="memoryTypeVariant(p.type)"
                  size="sm"
                >
                  {{ typeLabel(p.type) }}
                </Tag>
                <span class="dist__conf numeric">{{ pct(p.confidence) }}</span>
              </div>
              <p class="dist__content">
                {{ p.content }}
              </p>
              <p
                v-if="p.keyword"
                class="dist__kw"
              >
                关键词:{{ p.keyword }}
              </p>
              <Button
                variant="link"
                size="sm"
                @click="openSelected"
              >
                查看完整详情 →
              </Button>
            </div>
          </template>
        </div>
      </aside>
    </div>

    <div
      v-else-if="loading"
      class="dist__empty"
    >
      计算中…
    </div>
    <EmptyState
      v-else
      title="暂无记忆可视化数据"
      description="记忆列表有数据后,这里会展示分布散点。"
    />
  </div>
</template>

<style lang="scss" scoped>
.dist {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.dist__controls {
  display: flex;
  gap: var(--space-sm);
  align-items: center;
  flex-wrap: wrap;
  padding: var(--space-sm) var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
}
.dist__method {
  display: flex;
  gap: var(--space-sm);
  align-items: center;
  font-size: var(--text-sm);
}
.dist__lbl {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.dist__hint {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  margin-left: auto;
}

.dist__layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: var(--space-md);

  @media (max-width: 920px) {
    grid-template-columns: 1fr;
  }
}

.dist__scatter {
  position: relative;
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-lg);
  overflow: hidden;
  min-height: 400px;
  height: 400px;
}
.dist__canvas {
  width: 100%;
  height: 100%;
  display: block;
  cursor: crosshair;
}
.dist__tooltip {
  position: absolute;
  background: var(--color-overlay-strong);
  color: var(--color-text-on-accent);
  padding: 4px 10px;
  border-radius: 4px;
  font-size: 12px;
  pointer-events: none;
  max-width: 300px;
}

.dist__panel {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  padding: var(--space-md);

  h4 {
    margin: 0 0 var(--space-sm);
    font-size: var(--text-sm);
    color: var(--color-text-tertiary);
  }
}
.dist__placeholder {
  color: var(--color-text-tertiary);
  font-size: var(--text-sm);
}
.dist__row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}
.dist__conf {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  margin-left: auto;
  font-family: var(--font-mono);
}
.dist__content {
  margin: var(--space-sm) 0;
  font-size: var(--text-sm);
  color: var(--color-text-primary);
  line-height: var(--lh-base);
}
.dist__kw {
  font-size: var(--text-xs);
  color: var(--color-accent);
  margin: 0 0 var(--space-sm);
}

.dist__empty {
  padding: var(--space-3xl);
  text-align: center;
  color: var(--color-text-tertiary);
}
</style>
