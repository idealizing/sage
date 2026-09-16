import { expect, test } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('sage_access_token', 'test-token'))
  await page.route('**/sage/api/v1/auth/me', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'u1', username: 'tester', display_name: 'Tester', status: 'active', created_at: '2026-01-01T00:00:00Z' }) }))
  await page.route('**/sage/api/v1/sessions', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ sessions: [] }) }))
  await page.route('**/sage/api/v1/knowledge/documents**', async (route) => {
    if (route.request().method() === 'POST') {
      await route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({ document_id: 'd1', job_id: 'j1', status: 'queued' }) })
    } else {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [], total: 0, page: 1, page_size: 20 }) })
    }
  })
})

test('uploads a personal document', async ({ page }) => {
  await page.goto('/sage/knowledge')
  await page.locator('input[type="file"]').setInputFiles({ name: 'guide.md', mimeType: 'text/markdown', buffer: Buffer.from('# Guide') })
  await expect(page.getByText('guide.md')).toBeVisible()
  await expect(page.getByText('已完成', { exact: true })).toBeVisible()
})
