import { expect, test } from '@playwright/test'

const user = { id: 'u1', username: 'tester', display_name: 'Tester', status: 'active', created_at: '2026-01-01T00:00:00Z' }
const json = body => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) })
const doneStream = 'data: {"type":"token","content":"保留这条回复"}\n\ndata: [DONE]\n\n'
async function authenticate(page, sessions = []) {
  await page.addInitScript(() => localStorage.setItem('sage_access_token', 'old-token'))
  await page.route('**/sage/api/v1/auth/me', route => route.fulfill(json(user)))
  await page.route('**/sage/api/v1/sessions', route => route.fulfill(json({ sessions })))
}

function document(name, status = 'ready') {
  return { id: name, filename: name, file_type: 'md', file_size: 100, status, created_at: user.created_at, updated_at: user.created_at }
}

test('concurrent REST and chat 401s share one token refresh', async ({ page }) => {
  await authenticate(page)
  let refreshes = 0
  await page.route('**/sage/api/v1/auth/refresh', async route => {
    refreshes++
    await new Promise(resolve => setTimeout(resolve, 100))
    await route.fulfill(json({ access_token: 'fresh-token' }))
  })
  await page.route('**/sage/api/v1/knowledge/documents', route => route.fulfill(
    route.request().headers().authorization === 'Bearer fresh-token' ? json({ items: [] }) : { status: 401, body: '{}' },
  ))
  await page.route('**/sage/api/v1/chat/completions/stream', route => route.fulfill(
    route.request().headers().authorization === 'Bearer fresh-token'
      ? { status: 200, contentType: 'text/event-stream', body: doneStream } : { status: 401, body: '{}' },
  ))
  await page.goto('/sage/')
  const result = await page.evaluate(async () => {
    const { request } = await import('/sage/src/shared/request/index.ts')
    const { fetchSendMessageStream } = await import('/sage/src/features/chat/api.ts')
    const [first, second, stream] = await Promise.all([
      request({ url: '/knowledge/documents' }), request({ url: '/knowledge/documents' }),
      fetchSendMessageStream({ message: 'hello', sessionId: crypto.randomUUID() }),
    ])
    return { first, second, content: await new Response(stream).text(), token: localStorage.getItem('sage_access_token') }
  })
  expect(refreshes).toBe(1)
  expect(result.token).toBe('fresh-token')
  expect(result.content).toContain('[DONE]')
  expect(result.first.items).toEqual([])
})

test('late sidebar data cannot remove a newly started conversation', async ({ page }) => {
  await authenticate(page)
  let release
  const gate = new Promise(resolve => { release = resolve })
  await page.route('**/sage/api/v1/sessions', async route => { await gate; await route.fulfill(json({ sessions: [] })) })
  await page.route('**/sage/api/v1/chat/completions/stream', route => route.fulfill({ status: 200, contentType: 'text/event-stream', body: doneStream }))
  try {
    await page.goto('/sage/')
    await page.getByRole('textbox', { name: '消息' }).fill('第一条消息')
    await page.getByRole('button', { name: '发送消息' }).click()
    await expect(page.locator('.markdown')).toContainText('保留这条回复')
    const response = page.waitForResponse('**/sage/api/v1/sessions')
    release()
    await response
    await expect(page.locator('.markdown')).toContainText('保留这条回复')
    await expect(page.locator('.sidebar__session-open')).toContainText('第一条消息')
  } finally { release() }
})

test('truncated SSE reports interruption and remains deletable', async ({ page }) => {
  await authenticate(page)
  await page.route('**/sage/api/v1/chat/completions/stream', route => route.fulfill({
    status: 200, contentType: 'text/event-stream', body: 'data: {"type":"token","content":"部分回复"}\n\n',
  }))
  let deleted = false
  await page.route('**/sage/api/v1/sessions/*', route => { deleted = true; return route.fulfill(json({ deleted: 1 })) })
  await page.goto('/sage/')
  await page.getByRole('textbox', { name: '消息' }).fill('hello')
  await page.getByRole('button', { name: '发送消息' }).click()
  await expect(page.getByText('连接中断，回复可能未完成')).toBeVisible()
  await expect(page.locator('.markdown')).toContainText('部分回复')
  await page.getByLabel('会话操作').click()
  await page.getByRole('button', { name: '删除', exact: true }).click()
  await expect.poll(() => deleted).toBe(true)
})

test('search results cannot be overwritten by an older request', async ({ page }) => {
  await authenticate(page)
  let release
  const gate = new Promise(resolve => { release = resolve })
  await page.route('**/sage/api/v1/knowledge/documents**', async route => {
    const search = new URL(route.request().url()).searchParams.get('search')
    if (search === 'first') await gate
    await route.fulfill(json({ items: [document(search === 'second' ? 'second.md' : 'first.md')], total: 1 }))
  })
  try {
    await page.goto('/sage/knowledge')
    const first = page.waitForRequest(request => request.url().includes('search=first'))
    await page.getByPlaceholder('搜索文档').fill('first')
    await first
    await page.getByPlaceholder('搜索文档').fill('second')
    await expect(page.getByText('second.md', { exact: true })).toBeVisible()
    release()
    await expect(page.getByText('first.md', { exact: true })).toHaveCount(0)
  } finally { release() }
})

test('background polling retains documents and stops after leaving', async ({ page }) => {
  await authenticate(page)
  await page.clock.install()
  let calls = 0
  let release
  const gate = new Promise(resolve => { release = resolve })
  await page.route('**/sage/api/v1/knowledge/documents**', async route => {
    calls++
    if (calls > 1) await gate
    await route.fulfill(json({ items: [document('processing.md', 'embedding')], total: 1 }))
  })
  try {
    await page.goto('/sage/knowledge')
    await expect(page.getByText('processing.md', { exact: true })).toBeVisible()
    await page.clock.fastForward(3100)
    await expect.poll(() => calls).toBe(2)
    await expect(page.getByText('processing.md', { exact: true })).toBeVisible()
    await page.clock.fastForward(10000)
    expect(calls).toBe(2)
    await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '聊天', exact: true }).click()
    release()
    await page.clock.fastForward(10000)
    expect(calls).toBe(2)
  } finally { release() }
})

test('SSE handles UTF-8 splits and stops at DONE without waiting for close', async ({ page }) => {
  await authenticate(page)
  await page.goto('/sage/')
  const result = await page.evaluate(async () => {
    const { consumeEventStream } = await import('/sage/src/shared/request/stream.ts')
    const events = []
    let cancelled = false
    const bytes = new TextEncoder().encode(': heartbeat\r\n\r\ndata: {"content":\r\ndata: "中文"}\r\n\r\ndata: [DONE]\r\n\r\ndata: invalid\n\n')
    const stream = new ReadableStream({
      start(controller) { for (const byte of bytes) controller.enqueue(new Uint8Array([byte])) },
      cancel() { cancelled = true },
    })
    await consumeEventStream(stream, data => events.push(JSON.parse(data)))
    return { events, cancelled, locked: stream.locked }
  })
  expect(result).toEqual({ events: [{ content: '中文' }], cancelled: true, locked: false })
})

test('long replies follow the bottom but allow reading earlier text', async ({ page }) => {
  await authenticate(page)
  await page.addInitScript(() => {
    const original = window.fetch
    window.fetch = (url, options) => {
      if (String(url).endsWith('/chat/completions/stream')) {
        return Promise.resolve(new Response(new ReadableStream({ start(controller) { window.replyStream = controller } }), {
          headers: { 'content-type': 'text/event-stream' },
        }))
      }
      return original(url, options)
    }
  })
  await page.goto('/sage/')
  await page.getByRole('textbox', { name: '消息' }).fill('long reply')
  await page.getByRole('button', { name: '发送消息' }).click()
  await expect(page.getByRole('button', { name: '停止生成' })).toBeVisible()
  await page.evaluate(() => window.replyStream.enqueue(new TextEncoder().encode('data: '+JSON.stringify({ type: 'token', content: Array.from({length: 80}, (_, i) => `段落 ${i}`).join('\n\n') })+'\n\n')))
  const scroller = page.locator('.chat-page__messages')
  await expect.poll(() => scroller.evaluate(e => e.scrollHeight - e.clientHeight - e.scrollTop)).toBeLessThan(5)
  await scroller.evaluate(e => { e.scrollTop = 0 })
  await expect(page.getByRole('button', { name: '回到最新消息' })).toBeVisible()
  await page.evaluate(() => window.replyStream.enqueue(new TextEncoder().encode('data: {"type":"token","content":"\\n\\n新的内容"}\n\n')))
  await expect(page.locator('.markdown')).toContainText('新的内容')
  expect(await scroller.evaluate(e => e.scrollTop)).toBe(0)
  await page.getByRole('button', { name: '回到最新消息' }).click()
  await expect.poll(() => scroller.evaluate(e => e.scrollHeight - e.clientHeight - e.scrollTop)).toBeLessThan(5)
  await page.evaluate(() => window.replyStream.enqueue(new TextEncoder().encode('data: [DONE]\n\n')))
  await expect(page.getByRole('button', { name: '停止生成' })).toHaveCount(0)
})

test('rapid history selection stays on the most recently selected session', async ({ page }) => {
  const sessions = ['first', 'second'].map(session_id => ({ session_id, title: session_id, message_count: 1, last_time: user.created_at }))
  await authenticate(page, sessions)
  let release
  const gate = new Promise(resolve => { release = resolve })
  await page.route('**/sage/api/v1/sessions/*/messages', async route => {
    const first = route.request().url().includes('/first/')
    if (first) await gate
    await route.fulfill(json({ messages: [{ id: 'message', role: 'assistant', content: first ? 'first reply' : 'second reply' }] }))
  })
  try {
    await page.goto('/sage/')
    const request = page.waitForRequest('**/sage/api/v1/sessions/first/messages')
    await page.getByRole('button', { name: 'first', exact: true }).click()
    await request
    await page.getByRole('button', { name: 'second', exact: true }).click()
    await expect(page.locator('.markdown')).toContainText('second reply')
    const response = page.waitForResponse('**/sage/api/v1/sessions/first/messages')
    release()
    await response
    await expect(page).toHaveURL(/sessionId=second/)
    await expect(page.locator('.markdown')).toContainText('second reply')
  } finally { release() }
})

test('changing accounts clears cached content and rejects stale responses', async ({ page }) => {
  await authenticate(page)
  let release
  const gate = new Promise(resolve => { release = resolve })
  await page.route('**/sage/api/v1/knowledge/documents', async route => { await gate; await route.fulfill(json({ private: 'old owner data' })) })
  try {
    await page.goto('/sage/')
    const request = page.waitForRequest('**/sage/api/v1/knowledge/documents')
    await page.evaluate(async () => {
      const { request } = await import('/sage/src/shared/request/index.ts')
      window.oldRequest = request({ url: '/knowledge/documents' }).then(value => ({ value }), error => ({ error: error.name }))
    })
    await request
    const cleared = await page.evaluate(async () => {
      const { useKnowledgeStore } = await import('/sage/src/features/knowledge/store.ts')
      const { useAgentsStore } = await import('/sage/src/features/agents/store.ts')
      const { useMcpStore } = await import('/sage/src/features/mcp/store.ts')
      const { setToken } = await import('/sage/src/shared/request/shared.ts')
      const knowledge = useKnowledgeStore(); const agents = useAgentsStore(); const mcp = useMcpStore()
      knowledge.documents.push({ id: 'private-document' })
      agents.currentKeys.push({ id: 'private-key' })
      mcp.isAuthorized = true
      setToken('another-account-token')
      return { documents: knowledge.documents.length, keys: agents.currentKeys.length, mcpAuthorized: mcp.isAuthorized }
    })
    expect(cleared).toEqual({ documents: 0, keys: 0, mcpAuthorized: false })
    release()
    expect(await page.evaluate(() => window.oldRequest)).toEqual({ error: 'AbortError' })
  } finally { release() }
})

test('profile lookup failure is not reported as a successful login', async ({ page }) => {
  await page.route('**/sage/api/v1/auth/login', route => route.fulfill(json({ access_token: 'new-token' })))
  await page.route('**/sage/api/v1/auth/me', route => route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"暂时不可用"}' }))
  await page.goto('/sage/login')
  await page.getByLabel('用户名').fill('tester')
  await page.getByLabel('密码').fill('password')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByText('暂时不可用', { exact: true })).toBeVisible()
  await expect(page).toHaveURL(/\/login$/)
})
