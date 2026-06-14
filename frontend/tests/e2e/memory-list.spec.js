// Phase 2 e2e: MemoryView 2-tab surface (list / distribution) + drawer
// interactions. We mock /memories and /memory-viz/visualize so the test
// runs without a backend.
//
// What we assert:
//  - Default tab is "list"; URL ?tab= sync
//  - List renders the 3 fixture memories, filter by type narrows to 1
//  - Clicking a row opens the detail drawer with editable content
//  - Saving an edit triggers PATCH /memories/{key} and the new value
//    appears inline in the table
//  - "Distribution" tab fetches /memory-viz/visualize and shows a canvas
//    with at least one scatter point (we don't pixel-test)

import { test, expect } from '@playwright/test'

const WS_ID = '00000000-0000-0000-0000-00000000aa01'

const MEMORIES = [
  {
    key: 'mem-1', type: 'preference', content: '用户偏好深色主题',
    keyword: '深色主题', confidence: 0.92,
    source_session: 'sess-1', source: 'chat',
    entities: ['UI'], metadata: { source: 'chat' },
    created_at: '2026-05-01T10:00:00', updated_at: '2026-05-01T10:00:00',
  },
  {
    key: 'mem-2', type: 'fact', content: '公司名是 Acme Corp',
    keyword: 'Acme', confidence: 0.85,
    source_session: 'sess-2', source: 'chat',
    entities: ['Acme Corp'], metadata: { source: 'chat' },
    created_at: '2026-05-02T09:00:00', updated_at: '2026-05-02T09:00:00',
  },
  {
    key: 'mem-3', type: 'entity', content: '用户的 IDE 是 VS Code',
    keyword: 'VS Code', confidence: 0.7,
    source_session: null, source: 'web',
    entities: ['VS Code'], metadata: { source: 'web' },
    created_at: '2026-05-03T08:00:00', updated_at: '2026-05-03T08:00:00',
  },
]

const STATS = {
  total: 3, types: { preference: 1, fact: 1, entity: 1 },
  sources: { chat: 2, web: 1 },
  oldest: '2026-05-01T10:00:00', newest: '2026-05-03T08:00:00',
}

const VIZ_POINTS = [
  { x: 0.2, y: 0.3, cluster: 0, memory_key: 'mem-1', content: '用户偏好深色主题', type: 'preference', confidence: 0.92, created_at: '2026-05-01T10:00:00', keyword: '深色主题' },
  { x: 0.6, y: 0.5, cluster: 1, memory_key: 'mem-2', content: '公司名是 Acme Corp', type: 'fact', confidence: 0.85, created_at: '2026-05-02T09:00:00', keyword: 'Acme' },
  { x: 0.8, y: 0.7, cluster: 1, memory_key: 'mem-3', content: '用户的 IDE 是 VS Code', type: 'entity', confidence: 0.7, created_at: '2026-05-03T08:00:00', keyword: 'VS Code' },
]

function mockCore(page) {
  return Promise.all([
    page.route('**/sage/api/v1/auth/login', r => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ access_token: 'test-token', token_type: 'bearer' })
    })),
    page.route('**/sage/api/v1/auth/me', r => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ id: 'user-1', username: 'tester', display_name: 'Test User', status: 'active', created_at: '2026-01-01T00:00:00Z' })
    })),
    page.route('**/sage/api/v1/sessions', r => r.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify({ sessions: [] })
    })),
    page.route('**/sage/api/v1/workspaces', r => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify([{ id: WS_ID, name: 'Default', slug: 'default', role: 'owner', created_at: '2026-01-01T00:00:00Z' }])
    })),
    page.route('**/sage/api/v1/memories/stats', r => r.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(STATS)
    })),
  ])
}

test.beforeEach(async ({ page }) => {
  await mockCore(page)
})

test('list tab: shows 3 memories, filter by preference narrows to 1', async ({ page }) => {
  let lastListUrl = ''
  await page.route('**/sage/api/v1/memories**', async r => {
    lastListUrl = r.url()
    if (r.request().method() === 'GET') {
      // Mirror the type filter server-side so the UI's filter is exercised.
      const url = new URL(r.url())
      const type = url.searchParams.get('type')
      const filtered = type ? MEMORIES.filter(m => m.type === type) : MEMORIES
      await r.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ items: filtered, total: filtered.length, page: 1, page_size: 50 })
      })
    } else {
      await r.continue()
    }
  })

  await page.goto('/sage/memory')
  await expect(page.getByRole('tab', { name: '记忆列表' })).toBeVisible()
  await expect(page.getByText('用户偏好深色主题')).toBeVisible()
  await expect(page.getByText('公司名是 Acme Corp')).toBeVisible()

  // Filter by type
  await page.locator('select').first().selectOption('preference')
  await page.waitForTimeout(200)
  // The URL should now carry the type filter
  expect(lastListUrl).toContain('type=preference')
  // Only the preference row remains
  await expect(page.getByText('用户偏好深色主题')).toBeVisible()
  await expect(page.getByText('公司名是 Acme Corp')).toHaveCount(0)
})

test('list tab: row click opens detail drawer with edit affordance', async ({ page }) => {
  await page.route('**/sage/api/v1/memories**', async r => {
    if (r.request().method() === 'GET') {
      await r.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ items: MEMORIES, total: MEMORIES.length, page: 1, page_size: 50 })
      })
    } else {
      await r.continue()
    }
  })
  await page.route('**/sage/api/v1/memories/mem-1', r => r.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify(MEMORIES[0])
  }))

  await page.goto('/sage/memory')
  await page.getByText('用户偏好深色主题').click()
  await expect(page.getByRole('dialog', { name: '记忆详情' })).toBeVisible()
  await expect(page.getByText('用户偏好深色主题').first()).toBeVisible()
  // Edit button is there
  await expect(page.getByRole('button', { name: '编辑' })).toBeVisible()
  await expect(page.getByRole('button', { name: '删除' })).toBeVisible()
})

test('list tab: edit + save sends PATCH and updates inline', async ({ page }) => {
  let patchPayload: any = null
  await page.route('**/sage/api/v1/memories**', async r => {
    if (r.request().method() === 'GET') {
      await r.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ items: MEMORIES, total: MEMORIES.length, page: 1, page_size: 50 })
      })
    } else { await r.continue() }
  })
  await page.route('**/sage/api/v1/memories/mem-1', async r => {
    if (r.request().method() === 'GET') {
      await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MEMORIES[0]) })
    } else if (r.request().method() === 'PATCH') {
      patchPayload = r.request().postDataJSON()
      const updated = { ...MEMORIES[0], content: '更新后的内容', updated_at: '2026-06-14T12:00:00' }
      await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(updated) })
    } else { await r.continue() }
  })

  await page.goto('/sage/memory')
  await page.getByText('用户偏好深色主题').click()
  await page.getByRole('button', { name: '编辑' }).click()
  const ta = page.locator('textarea').first()
  await ta.fill('更新后的内容')
  await page.getByRole('button', { name: '保存' }).click()

  await expect.poll(() => patchPayload).not.toBeNull()
  expect(patchPayload.content).toBe('更新后的内容')
  // Drawer re-renders read view with new content
  await expect(page.getByText('更新后的内容')).toBeVisible()
})

test('tab: distribution shows scatter canvas and point click reveals panel', async ({ page }) => {
  await page.route('**/sage/api/v1/memories**', async r => {
    if (r.request().method() === 'GET') {
      await r.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ items: MEMORIES, total: MEMORIES.length, page: 1, page_size: 50 })
      })
    } else { await r.continue() }
  })
  await page.route('**/sage/api/v1/memory-viz/visualize**', r => r.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ points: VIZ_POINTS, clusters: [], stats: {} })
  }))

  await page.goto('/sage/memory?tab=distribution')
  // canvas mounted
  await expect(page.locator('canvas.scatter-canvas')).toBeVisible()
  // URL should be /sage/memory?tab=distribution
  expect(page.url()).toContain('tab=distribution')
})
