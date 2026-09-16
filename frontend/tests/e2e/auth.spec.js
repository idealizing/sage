import { expect, test } from '@playwright/test'

test('registers and enters the application', async ({ page }) => {
  await page.route('**/sage/api/v1/auth/register', (route) => route.fulfill({
    status: 201,
    contentType: 'application/json',
    body: JSON.stringify({ id: 'user-1', username: 'tester', display_name: 'Tester' }),
  }))
  await page.route('**/sage/api/v1/auth/login', (route) => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ access_token: 'test-token', token_type: 'bearer' }),
  }))
  await page.route('**/sage/api/v1/auth/me', (route) => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      id: 'user-1', username: 'tester', display_name: 'Tester', status: 'active',
      created_at: '2026-01-01T00:00:00Z',
    }),
  }))
  await page.route('**/sage/api/v1/sessions', (route) => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ sessions: [] }),
  }))

  await page.goto('/sage/login')
  await page.getByRole('button', { name: '没有账号？注册' }).click()
  await page.getByLabel('用户名').fill('tester')
  await page.getByLabel('昵称').fill('Tester')
  await page.getByLabel('密码').fill('secret-password')
  await page.getByRole('button', { name: '注册', exact: true }).click()

  await expect(page).toHaveURL(/\/sage\/$/)
  await expect(page.getByRole('button', { name: '新对话' })).toBeVisible()
})
