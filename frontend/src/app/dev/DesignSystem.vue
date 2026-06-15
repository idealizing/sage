<script setup lang="ts">
/**
 * DesignSystem.vue — Sage 内部设计系统预览页。
 *
 * 路由 /_design,只在 dev 环境可见(router guards + import.meta.env.DEV)。
 * 覆盖 26 个基础原语 + 2 个主题,作为后续 phase 退出手工 QA 的页面。
 */
import { ref, computed } from 'vue'
import {
  Alert,
  Avatar,
  Badge,
  Breadcrumb,
  Button,
  Card,
  Checkbox,
  Divider,
  Drawer,
  DropdownMenu,
  EmptyState,
  IconButton,
  Input,
  LoadingDots,
  Modal,
  Pagination,
  RadioGroup,
  Select,
  Skeleton,
  Spinner,
  StatusPill,
  Switch,
  Tabs,
  Tag,
  Textarea,
  Tooltip,
} from '@/shared/components'
import { useClipboard, useToast } from '@/shared/composables'

const theme = ref<'dark' | 'light'>('dark')
const demoText = ref('Sage 设计系统')
const demoCheck = ref(true)
const demoSwitch = ref(false)
const demoTab = ref('docs')
const radioValue = ref('1')
const modalOpen = ref(false)
const drawerOpen = ref(false)
const toast = useToast()
const { copy, copied } = useClipboard()

const tabItems = [
  { value: 'docs', label: '文档' },
  { value: 'search', label: '检索测试' },
  { value: 'settings', label: '设置' },
  { value: 'access', label: '权限', disabled: false },
  { value: 'audit', label: '审计日志', disabled: true },
]

const dropdownItems = [
  { key: 'rename', label: '重命名' },
  { key: 'duplicate', label: '复制' },
  { key: 'export', label: '导出' },
  { key: 'divider1', label: '___', divider: true },
  { key: 'archive', label: '归档' },
  { key: 'delete', label: '删除', danger: true },
]

const statusPillExamples = [
  { kind: 'kb-doc' as const, status: 'uploading' as const },
  { kind: 'kb-doc' as const, status: 'queued' as const },
  { kind: 'kb-doc' as const, status: 'parsing' as const },
  { kind: 'kb-doc' as const, status: 'chunking' as const },
  { kind: 'kb-doc' as const, status: 'embedding' as const },
  { kind: 'kb-doc' as const, status: 'ready' as const },
  { kind: 'kb-doc' as const, status: 'failed' as const },
  { kind: 'agent' as const, status: 'active' as const },
  { kind: 'agent' as const, status: 'suspended' as const },
  { kind: 'mcp' as const, status: 'running' as const },
  { kind: 'mcp' as const, status: 'error' as const },
]

const page = ref(3)
const total = 137
const pageSize = 10

const sectionStyle = computed(() => ({
  background: theme.value === 'dark' ? '#191C16' : '#E1DDCE',
  color: theme.value === 'dark' ? '#E3E5DD' : '#1A1A17',
}))

function setRootTheme(t: 'dark' | 'light') {
  theme.value = t
  if (typeof document !== 'undefined') {
    document.documentElement.setAttribute('data-theme', t)
  }
}

function showToast(variant: 'info' | 'success' | 'warning' | 'error') {
  toast[variant](`这是一条 ${variant} 通知`, { title: variant.toUpperCase() })
}

async function copyText() {
  const ok = await copy('hello from sage')
  if (ok) toast.success('已复制')
}
</script>

<template>
  <div
    class="design-system"
    :data-theme="theme"
    :style="{
      background: theme === 'dark' ? '#0E100D' : '#F4F1E8',
      color: theme === 'dark' ? '#E3E5DD' : '#1A1A17',
      minHeight: '100vh',
      padding: 'var(--space-3xl) var(--space-2xl)',
    }"
  >
    <div class="design-system__header">
      <span class="marginalia">§XX / DESIGN SYSTEM</span>
      <h1 class="design-system__title">
        Sage 设计系统
      </h1>
      <p class="design-system__subtitle">
        内部预览页 · Phase 1 退出检查用 · 仅在 dev 环境可访问
      </p>
      <div class="design-system__themes">
        <Button
          :variant="theme === 'dark' ? 'primary' : 'secondary'"
          size="sm"
          @click="setRootTheme('dark')"
        >
          深色
        </Button>
        <Button
          :variant="theme === 'light' ? 'primary' : 'secondary'"
          size="sm"
          @click="setRootTheme('light')"
        >
          浅色
        </Button>
      </div>
    </div>

    <Divider inset="lg" />

    <!-- Section: Marginalia signature -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§00.1 / SIGNATURE</span>
      <h2 class="section__title">
        签名细节: Marginalia 编号
      </h2>
      <p class="section__hint">
        每个页面 header 配 §NN / FEATURE 小标,Commit Mono 大写。
      </p>
      <div class="row">
        <span class="marginalia">§01 / CHAT</span>
        <span class="marginalia">§02 / KNOWLEDGE</span>
        <span class="marginalia">§03 / MEMORY</span>
        <span class="marginalia">§04 / AGENTS</span>
        <span class="marginalia">§05 / MCP</span>
      </div>
    </section>

    <!-- Section: Filament scan -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§00.2 / SIGNATURE</span>
      <h2 class="section__title">
        签名细节: Filament scan
      </h2>
      <p class="section__hint">
        1px 横线扫过容器顶端,SSE / 上传 / 检索的全局唯一"在动"信号。
      </p>
      <div class="filament-host">
        <div
          class="filament-scan"
          role="status"
          aria-label="加载中"
        />
        <div class="filament-host__body">
          容器
        </div>
      </div>
    </section>

    <!-- Section: Hairline -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§00.3 / SIGNATURE</span>
      <h2 class="section__title">
        签名细节: Hairline rhythm
      </h2>
      <p class="section__hint">
        0.5px hairline 替代 box-shadow;列表与表格的密度感来源。
      </p>
      <div class="row column">
        <div class="hairline-row">
          行 1
        </div>
        <div class="hairline-row">
          行 2
        </div>
        <div class="hairline-row">
          行 3
        </div>
      </div>
    </section>

    <Divider inset="lg" />

    <!-- Section: Buttons -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§01 / BUTTONS</span>
      <h2 class="section__title">
        Button
      </h2>
      <div class="row">
        <Button variant="primary">
          Primary
        </Button>
        <Button variant="secondary">
          Secondary
        </Button>
        <Button variant="ghost">
          Ghost
        </Button>
        <Button variant="danger">
          Danger
        </Button>
        <Button variant="danger-ghost">
          Danger ghost
        </Button>
        <Button variant="link">
          Link
        </Button>
      </div>
      <h3 class="section__sub">
        Sizes
      </h3>
      <div class="row">
        <Button size="xs">
          XS
        </Button>
        <Button size="sm">
          SM
        </Button>
        <Button size="md">
          MD
        </Button>
        <Button size="lg">
          LG
        </Button>
      </div>
      <h3 class="section__sub">
        Loading + block
      </h3>
      <div class="row">
        <Button loading>
          Loading
        </Button>
        <Button
          block
          variant="primary"
        >
          Block
        </Button>
        <Button disabled>
          Disabled
        </Button>
      </div>
      <h3 class="section__sub">
        IconButton(强制 label)
      </h3>
      <div class="row">
        <IconButton label="新建">
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M8 3v10M3 8h10"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
            />
          </svg>
        </IconButton>
        <IconButton
          label="搜索"
          variant="secondary"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <circle
              cx="7"
              cy="7"
              r="4.5"
              stroke="currentColor"
              stroke-width="1.4"
            />
            <path
              d="M10.5 10.5L14 14"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
            />
          </svg>
        </IconButton>
        <IconButton
          label="删除"
          variant="danger-ghost"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M3 4h10M6 4V2.5h4V4M5 4l1 9h4l1-9"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </IconButton>
        <Tooltip content="点击重命名">
          <IconButton label="重命名">
            <svg
              width="16"
              height="16"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M11 2l3 3-8 8H3v-3l8-8z"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linejoin="round"
              />
            </svg>
          </IconButton>
        </Tooltip>
      </div>
    </section>

    <Divider inset="lg" />

    <!-- Section: Form -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§02 / FORMS</span>
      <h2 class="section__title">
        Form 系
      </h2>
      <div class="row column">
        <label
          :for="`inp-1`"
          class="form-label"
        >Input</label>
        <Input
          :id="`inp-1`"
          v-model="demoText"
          placeholder="输入文字…"
        />
        <label
          :for="`ta-1`"
          class="form-label"
        >Textarea</label>
        <Textarea
          :id="`ta-1`"
          v-model="demoText"
          :rows="3"
          placeholder="多行输入…"
        />
        <label
          :for="`sel-1`"
          class="form-label"
        >Select</label>
        <Select
          :id="`sel-1`"
          v-model="demoText"
          :options="[
            { value: 'pdf', label: 'PDF 文档' },
            { value: 'md', label: 'Markdown' },
            { value: 'txt', label: '纯文本' },
          ]"
          placeholder="选择类型…"
        />
        <Checkbox
          v-model="demoCheck"
          label="我同意服务条款"
          description="勾选以继续"
        />
        <Switch
          v-model="demoSwitch"
          label="启用通知"
        />
        <RadioGroup
          v-model="radioValue"
          :options="[
            { value: '1', label: '编辑', description: '可读写' },
            { value: '2', label: '只读', description: '仅查看' },
            { value: '3', label: '管理员', description: '全部权限' },
          ]"
        />
      </div>
    </section>

    <Divider inset="lg" />

    <!-- Section: Card / Tabs / Status -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§03 / DATA DISPLAY</span>
      <h2 class="section__title">
        Card / Tabs / Status
      </h2>
      <div class="row">
        <Card style="width: 280px;">
          <template #header>
            Card with header
          </template>
          Body content
          <template #footer>
            Footer
          </template>
        </Card>
        <Card
          interactive
          style="width: 280px;"
          @click="toast.info('clicked')"
        >
          Interactive card
        </Card>
        <Card style="width: 280px; padding: 0;">
          <div style="padding: 16px;">
            Padding none
          </div>
        </Card>
      </div>
      <h3 class="section__sub">
        Tabs
      </h3>
      <Tabs
        v-model="demoTab"
        :items="tabItems"
      />
      <div class="tab-content">
        当前: {{ demoTab }}
      </div>
      <h3 class="section__sub">
        StatusPill
      </h3>
      <div class="row">
        <StatusPill
          v-for="(s, i) in statusPillExamples"
          :key="i"
          :status="s"
        />
      </div>
      <h3 class="section__sub">
        Badge / Tag
      </h3>
      <div class="row">
        <Badge>Default</Badge>
        <Badge variant="accent">
          Accent
        </Badge>
        <Badge variant="success">
          Success
        </Badge>
        <Badge variant="warning">
          Warning
        </Badge>
        <Badge variant="error">
          Error
        </Badge>
        <Badge variant="info">
          Info
        </Badge>
        <Tag>preference</Tag>
        <Tag variant="accent">
          entity
        </Tag>
        <Tag
          variant="success"
          closable
        >
          fact
        </Tag>
        <Tag variant="warning">
          event
        </Tag>
      </div>
      <h3 class="section__sub">
        Avatar
      </h3>
      <div class="row">
        <Avatar
          name="Sage"
          size="xs"
        />
        <Avatar
          name="Sage"
          size="sm"
        />
        <Avatar
          name="Sage"
          size="md"
        />
        <Avatar
          name="Sage"
          size="lg"
        />
        <Avatar
          name="Sage"
          size="xl"
        />
        <Avatar
          name="张三"
          size="md"
        />
        <Avatar
          name="知识库管理员"
          size="md"
        />
      </div>
    </section>

    <Divider inset="lg" />

    <!-- Section: Feedback -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§04 / FEEDBACK</span>
      <h2 class="section__title">
        Feedback
      </h2>
      <div class="row column">
        <Alert
          variant="info"
          title="提示"
        >
          这是一条 info 通知,role=status aria-live=polite。
        </Alert>
        <Alert
          variant="success"
          closable
        >
          成功完成,5 秒后自动消失。
        </Alert>
        <Alert
          variant="warning"
          title="注意"
        >
          警告,role=alert aria-live=assertive。
        </Alert>
        <Alert
          variant="error"
          title="错误"
          closable
        >
          加载失败,role=alert。
        </Alert>
      </div>
      <h3 class="section__sub">
        Spinner / LoadingDots / Skeleton
      </h3>
      <div class="row">
        <Spinner size="xs" />
        <Spinner size="sm" />
        <Spinner size="md" />
        <Spinner size="lg" />
        <LoadingDots />
        <LoadingDots size="sm" />
        <Skeleton
          :width="120"
          :height="14"
        />
        <Skeleton
          :width="200"
          :height="14"
        />
        <Skeleton
          :width="80"
          :height="14"
        />
      </div>
      <h3 class="section__sub">
        EmptyState
      </h3>
      <EmptyState
        title="还没有记忆"
        description="对话过程中产生的偏好 / 事实 / 实体 / 事件会自动出现在这里。"
      >
        <Button variant="primary">
          开始对话
        </Button>
      </EmptyState>
    </section>

    <Divider inset="lg" />

    <!-- Section: Navigation -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§05 / NAVIGATION</span>
      <h2 class="section__title">
        Breadcrumb / Pagination / Dropdown
      </h2>
      <Breadcrumb
        :items="[
          { label: '知识库', to: '/knowledge' },
          { label: '设计文档', to: '#' },
          { label: '当前页面', current: true },
        ]"
      />
      <h3 class="section__sub">
        Pagination
      </h3>
      <Pagination
        :page="page"
        :total="total"
        :page-size="pageSize"
        @update:page="(p) => (page = p)"
      />
      <h3 class="section__sub">
        Dropdown
      </h3>
      <div class="row">
        <DropdownMenu
          :items="dropdownItems"
          @select="(k) => toast.info('选择: ' + k)"
        >
          <template #trigger>
            <Button
              variant="secondary"
              size="sm"
            >
              更多操作 ▾
            </Button>
          </template>
        </DropdownMenu>
      </div>
    </section>

    <Divider inset="lg" />

    <!-- Section: Overlays -->
    <section
      :style="sectionStyle"
      class="section"
    >
      <span class="marginalia">§06 / OVERLAYS</span>
      <h2 class="section__title">
        Modal / Drawer / Tooltip
      </h2>
      <div class="row">
        <Button
          variant="primary"
          @click="modalOpen = true"
        >
          打开 Modal
        </Button>
        <Button
          variant="secondary"
          @click="drawerOpen = true"
        >
          打开 Drawer
        </Button>
        <Button
          variant="ghost"
          @click="copyText"
        >
          {{ copied ? '已复制' : '复制 hello' }}
        </Button>
        <Button
          variant="ghost"
          @click="showToast('info')"
        >
          Toast info
        </Button>
        <Button
          variant="ghost"
          @click="showToast('success')"
        >
          Toast success
        </Button>
        <Button
          variant="ghost"
          @click="showToast('warning')"
        >
          Toast warning
        </Button>
        <Button
          variant="ghost"
          @click="showToast('error')"
        >
          Toast error
        </Button>
      </div>

      <Modal
        :open="modalOpen"
        title="确认删除"
        description="此操作不可撤销"
        primary-label="删除"
        secondary-label="取消"
        @close="modalOpen = false"
        @confirm="(modalOpen = false, toast.success('已删除'))"
      >
        <p>Modal 内容:role=dialog aria-modal=true,焦点 trap,Esc 关闭,scrim 点击关闭,关闭时焦点回触发器。</p>
      </Modal>

      <Drawer
        :open="drawerOpen"
        title="记忆详情"
        @close="drawerOpen = false"
      >
        <p>Drawer 内容:从右侧滑入,同 Modal 的 a11y,但 slide 方向动画。</p>
        <EmptyState
          title="还没有内容"
          description="选中一条记忆以查看详情"
        />
      </Drawer>
    </section>
  </div>
</template>

<style lang="scss" scoped>
.design-system {
  font-family: var(--font-body);
  font-size: var(--text-sm);
  line-height: var(--lh-loose);
  max-width: 1200px;
  margin: 0 auto;
}

.design-system__header {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
  margin-bottom: var(--space-xl);
}

.design-system__title {
  font-family: var(--font-display);
  font-size: var(--text-display);
  font-weight: var(--font-normal);
  line-height: var(--lh-tight);
  letter-spacing: var(--tracking-display);
  margin: 0;
}

.design-system__subtitle {
  font-size: var(--text-sm);
  color: var(--color-text-tertiary);
  margin: 0;
}

.design-system__themes {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-md);
}

.section {
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  margin: var(--space-lg) 0;
}

.section__title {
  font-family: var(--font-display);
  font-size: var(--text-2xl);
  font-weight: var(--font-semibold);
  letter-spacing: var(--tracking-heading);
  margin: var(--space-md) 0 var(--space-sm);
}

.section__sub {
  font-size: var(--text-sm);
  font-weight: var(--font-medium);
  color: var(--color-text-tertiary);
  margin: var(--space-lg) 0 var(--space-sm);
}

.section__hint {
  font-size: var(--text-sm);
  color: var(--color-text-tertiary);
  margin: 0 0 var(--space-md);
}

.row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-md);
  align-items: center;
  margin: var(--space-sm) 0;
}

.row.column {
  flex-direction: column;
  align-items: stretch;
}

.form-label {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-medium);
  display: block;
  margin-top: var(--space-md);
}

.tab-content {
  padding: var(--space-md);
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.filament-host {
  position: relative;
  height: 48px;
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-sm);
  display: flex;
  align-items: center;
  padding: 0 var(--space-md);
  background: rgba(0, 0, 0, 0.04);
}

.filament-host__body {
  font-size: var(--text-sm);
  color: var(--color-text-tertiary);
}

.hairline-row {
  padding: var(--space-md) 0;
  border-bottom: 1px solid var(--color-hairline);
  font-size: var(--text-sm);
  color: var(--color-text-primary);
}
</style>
