// Phase 1 e2e: KB list view toggle + KB detail 4-tab navigation.
//
// Strategy: mock all backend endpoints the app touches between /sage/login
// and /knowledge/:kbId?tab=settings with the minimum payload needed to render.
// We assert DOM structure (tabs visible, URL query updates) — not backend
// behaviour, which is covered by backend/tests/unit/.

import { test, expect } from '@playwright/test'

const KB_ID = '00000000-0000-0000-0000-00000000bb01'
const WS_ID = '00000000-0000-0000-0000-00000000aa01'

const KB_LIST = [{
  id: KB_ID, workspace_id: WS_ID,
  name: '产品手册', description: '用于测试的 KB',
  status: 'active', role: 'owner',
  created_at: '2026-05-01T00:00:00Z',
  updated_at: '2026-06-10T00:00:00Z',
  document_count: 5, ready_document_count: 3,
  processing_document_count: 1, failed_document_count: 1,
  chunk_count: 42, total_size_bytes: 102400, agent_count: 2
}]

const WORKSPACES = [{
  id: WS_ID, name: 'Default', slug: 'default', role: 'owner', created_at: '2026-01-01T00:00:00Z'
}]

const KB_BY_ID = KB_LIST[0]

const AGENTS = [
  { id: 'a1', name: 'Agent Alpha', status: 'active', allowed_kb_ids: null, workspace_id: WS_ID, key_count: 1, last_used_at: null },
  { id: 'a2', name: 'Agent Beta', status: 'active', allowed_kb_ids: [KB_ID], workspace_id: WS_ID, key_count: 0, last_used_at: null }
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
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ sessions: [] })
    })),
    page.route('**/sage/api/v1/workspaces', r => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify(WORKSPACES)
    })),
    page.route('**/sage/api/v1/knowledge-bases/workspaces/*/knowledge-bases*', r => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify(KB_LIST)
    })),
    page.route(`**/sage/api/v1/knowledge-bases/${KB_ID}`, r => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify(KB_BY_ID)
    })),
    page.route(`**/sage/api/v1/knowledge-bases/${KB_ID}/members`, r => r.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify([])
    })),
    page.route('**/sage/api/v1/sage-mcp/agents*', r => r.fulfill({
      status: 200, contentType: 'application/json', body: JSON.stringify(AGENTS)
    })),
    page.route('**/sage/api/v1/documents/knowledge-bases/*/documents*', r => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ items: [], total: 0, page: 1, page_size: 50 })
    }))
  ])
}

async function loginAndOpenKB(page) {
  await mockCore(page)
  await page.goto('/sage/login')
  await page.getByPlaceholder('请输入用户名').fill('tester')
  await page.getByPlaceholder('请输入密码').fill('secret')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.waitForURL(/\/sage\/$/)
  await page.goto(`/sage/knowledge/${KB_ID}`)
  // 4 tabs visible (wait for KB load + first tab mount)
  await expect(page.getByRole('tab', { name: '文档' })).toBeVisible()
}

test.describe('KB list — Phase 1', () => {
  test('view toggle cards <-> table persists in localStorage', async ({ page }) => {
    await mockCore(page)
    await page.goto('/sage/login')
    await page.getByPlaceholder('请输入用户名').fill('tester')
    await page.getByPlaceholder('请输入密码').fill('secret')
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.waitForURL(/\/sage\/$/)
    await page.goto('/sage/knowledge')
    await expect(page.getByText('产品手册').first()).toBeVisible()

    // Default: cards — viewport is 1280×720, so we check by class structure
    // rather than specific elements that change shape. The .kb-grid only
    // exists in cards mode.
    await expect(page.locator('.kb-grid').first()).toBeVisible()

    // Flip to table view
    await page.getByRole('button', { name: '表格视图' }).click()
    await expect(page.locator('.kb-table').first()).toBeVisible()
    await expect(page.locator('.kb-grid')).toHaveCount(0)

    // Reload — preference should persist
    await page.reload()
    await expect(page.locator('.kb-table').first()).toBeVisible()
  })

  test('archived filter triggers include_archived=true', async ({ page }) => {
    const captured = []
    await page.route('**/sage/api/v1/knowledge-bases/workspaces/*/knowledge-bases*', async r => {
      const url = r.request().url()
      captured.push(url)
      await r.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify(KB_LIST)
      })
    })
    await mockCore(page)
    // also re-mock the workspace call after the first generic mock
    await page.goto('/sage/login')
    await page.getByPlaceholder('请输入用户名').fill('tester')
    await page.getByPlaceholder('请输入密码').fill('secret')
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.waitForURL(/\/sage\/$/)
    await page.goto('/sage/knowledge')
    await expect(page.getByText('产品手册').first()).toBeVisible()

    // No include_archived yet (default is 'active')
    expect(captured.some(u => u.includes('include_archived'))).toBe(false)

    // Switch to 'archived'
    await page.locator('.filter-select').first().selectOption('archived')
    expect(captured.some(u => u.includes('include_archived=true'))).toBe(true)
  })
})

test.describe('KB detail — 4 tabs (Phase 1)', () => {
  test('4 tabs render in order: documents, search, access, settings', async ({ page }) => {
    await loginAndOpenKB(page)
    const tabs = page.getByRole('tab')
    await expect(tabs).toHaveCount(4)
    await expect(tabs.nth(0)).toHaveText('文档')
    await expect(tabs.nth(1)).toHaveText('检索测试')
    await expect(tabs.nth(2)).toHaveText('访问权限')
    await expect(tabs.nth(3)).toHaveText('设置')
  })

  test('clicking a tab updates ?tab= query in URL', async ({ page }) => {
    await loginAndOpenKB(page)
    // initial: ?tab=documents
    await expect(page).toHaveURL(new RegExp(`tab=documents`))

    await page.getByRole('tab', { name: '设置' }).click()
    await expect(page).toHaveURL(new RegExp(`tab=settings`))

    await page.getByRole('tab', { name: '检索测试' }).click()
    await expect(page).toHaveURL(new RegExp(`tab=search`))
  })

  test('deep-link with ?tab=access renders the Access tab', async ({ page }) => {
    await mockCore(page)
    await page.goto('/sage/login')
    await page.getByPlaceholder('请输入用户名').fill('tester')
    await page.getByPlaceholder('请输入密码').fill('secret')
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.waitForURL(/\/sage\/$/)
    await page.goto(`/sage/knowledge/${KB_ID}?tab=access`)

    // The Access tab should be active and the Agent auth section visible
    // (workspace role is 'owner' so it satisfies isWorkspaceAdmin).
    const accessTab = page.getByRole('tab', { name: '访问权限' })
    await expect(accessTab).toHaveAttribute('aria-selected', 'true')
    await expect(page.getByText('Agent 授权')).toBeVisible()
    await expect(page.getByText('Agent Alpha')).toBeVisible()
  })

  test('legacy /knowledge/:kbId/search redirects to ?tab=search', async ({ page }) => {
    await mockCore(page)
    await page.goto('/sage/login')
    await page.getByPlaceholder('请输入用户名').fill('tester')
    await page.getByPlaceholder('请输入密码').fill('secret')
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.waitForURL(/\/sage\/$/)

    await page.goto(`/sage/knowledge/${KB_ID}/search`)
    await expect(page).toHaveURL(new RegExp(`tab=search`))
  })
})
