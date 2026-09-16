import { expect, test } from '@playwright/test'

test('renders a streaming answer and citations', async ({ page }) => {
  let chatRequests = 0
  await page.addInitScript(() => localStorage.setItem('sage_access_token', 'test-token'))
  await page.route('**/sage/api/v1/auth/me', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ id: 'u1', username: 'tester', display_name: 'Tester', status: 'active', created_at: '2026-01-01T00:00:00Z' }) }))
  await page.route('**/sage/api/v1/sessions', (route) => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ sessions: [] }) }))
  await page.route('**/sage/api/v1/chat/completions/stream', async (route) => {
    chatRequests += 1
    await route.fulfill({
      status: 200,
      contentType: 'text/event-stream; charset=utf-8',
      body: [
        'data: {"type":"token","content":"这是基于文档的回答。"}\n\n',
        'data: {"type":"citations","citations":[{"chunk_id":"c1","document_id":"d1","source":"guide.md","content":"文档依据","page_start":1,"score":0.02}]}\n\n',
        'data: [DONE]\n\n',
      ].join(''),
    })
  })

  await page.goto('/sage/')
  await page.getByRole('textbox', { name: '消息' }).fill('文档说了什么？')
  const streamResponse = page.waitForResponse('**/sage/api/v1/chat/completions/stream')
  await page.getByRole('button', { name: '发送消息' }).click()
  await expect.poll(() => chatRequests).toBe(1)
  await expect((await streamResponse).text()).resolves.toContain('这是基于文档的回答。')
  await expect(page.getByText('这是基于文档的回答。')).toBeVisible()
  await expect(page.getByText('guide.md')).toBeVisible()
})
