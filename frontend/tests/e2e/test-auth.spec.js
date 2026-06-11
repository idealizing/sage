import { test, expect } from '@playwright/test'

test('authenticated user can enter the Sage application', async ({ page }) => {
  await page.route('**/sage/api/v1/auth/login', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ access_token: 'test-token', token_type: 'bearer' })
  }))
  await page.route('**/sage/api/v1/auth/me', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      id: 'user-1',
      username: 'tester',
      display_name: 'Test User',
      status: 'active',
      created_at: '2026-01-01T00:00:00Z'
    })
  }))
  await page.route('**/sage/api/v1/sessions', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ sessions: [] })
  }))

  await page.goto('/sage/login')
  await page.getByPlaceholder('请输入用户名').fill('tester')
  await page.getByPlaceholder('请输入密码').fill('secret')
  await page.getByRole('button', { name: '登录', exact: true }).click()

  await expect(page).toHaveURL(/\/sage\/$/)
  await expect(page.getByRole('button', { name: /新会话/ })).toBeVisible()
})
