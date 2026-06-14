// Phase 1.1 repro: simulate "create KB then land on detail" and dump
// console errors + DOM state of /knowledge/:kbId.

import { test } from '@playwright/test'

const KB_ID = '00000000-0000-0000-0000-000000000099'
const WS_ID = '00000000-0000-0000-0000-00000000aa99'

const CREATED_KB = {
  id: KB_ID, workspace_id: WS_ID, name: '新建的 KB', description: '测试',
  status: 'active', role: 'owner',
  created_at: '2026-06-14T00:00:00Z', updated_at: '2026-06-14T00:00:00Z',
  // aggregation fields INTENTIONALLY missing — that's what POST returns
}

const LIST_KB = { ...CREATED_KB, document_count: 0 }

const WORKSPACES = [{ id: WS_ID, name: 'Default', slug: 'default', role: 'owner', created_at: '2026-01-01T00:00:00Z' }]

test('repro: create KB then visit detail, dump everything', async ({ page }) => {
  page.on('console', msg => console.log(`[console:${msg.type()}]`, msg.text()))
  page.on('pageerror', err => console.log('[pageerror]', err.message, err.stack))
  page.on('requestfailed', req => console.log('[reqfail]', req.url(), req.failure()?.errorText))
  page.on('response', resp => {
    if (!resp.ok() && resp.status() >= 400) {
      console.log(`[http ${resp.status()}]`, resp.url())
    }
  })

  // core
  await page.route('**/sage/api/v1/auth/login', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ access_token: 't', token_type: 'bearer' }) }))
  await page.route('**/sage/api/v1/auth/me', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'u1', username: 'u', display_name: 'U', status: 'active', created_at: '2026-01-01T00:00:00Z' }) }))
  await page.route('**/sage/api/v1/sessions', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ sessions: [] }) }))
  await page.route('**/sage/api/v1/workspaces', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(WORKSPACES) }))
  await page.route('**/sage/api/v1/knowledge-bases/workspaces/*/knowledge-bases*', async r => {
    if (r.request().method() === 'GET') {
      await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([LIST_KB]) })
    } else {
      await r.continue()
    }
  })
  await page.route('**/sage/api/v1/knowledge-bases', async r => {
    if (r.request().method() === 'POST') {
      await r.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(CREATED_KB) })
    } else {
      await r.continue()
    }
  })
  await page.route(`**/sage/api/v1/knowledge-bases/${KB_ID}`, async r => {
    if (r.request().method() === 'GET') {
      await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(CREATED_KB) })
    } else {
      await r.continue()
    }
  })
  await page.route('**/sage/api/v1/documents/knowledge-bases/*/documents*', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [], total: 0, page: 1, page_size: 50 }) }))

  await page.goto('/sage/login')
  await page.getByPlaceholder('请输入用户名').fill('u')
  await page.getByPlaceholder('请输入密码').fill('p')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.waitForURL(/\/sage\/$/)
  await page.goto('/sage/knowledge')
  await page.waitForSelector('.kb-card, .kb-table', { timeout: 5000 })

  // now directly visit the detail page (mimics the post-create router.push)
  await page.goto(`/sage/knowledge/${KB_ID}`)
  await page.waitForTimeout(2000)

  // dump rendered HTML
  const main = await page.locator('.sage-main').innerHTML()
  console.log('=== .sage-main innerHTML ===')
  console.log(main.substring(0, 3000))
  console.log('=== END ===')
})
