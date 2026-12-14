import { expect, test } from '@playwright/test'

test('AI investigation is the default and diagnostics are absent from the home page', async ({ page }, testInfo) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  let releaseOptions!: () => void
  const optionsReady = new Promise<void>(resolve => { releaseOptions = resolve })
  await page.route('**/api/agent/options', async route => { await optionsReady; await route.continue() })
  await page.goto('/')
  await page.getByLabel('Email', { exact: true }).fill(process.env.DEMO_EMAIL || 'demo@example.com')
  await page.getByLabel('Password', { exact: true }).fill(process.env.DEMO_PASSWORD || 'local-demo-only')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'What should we investigate?' })).toBeVisible()
  const scope = page.getByRole('region', { name: 'Investigation scope' })
  try {
    await expect(scope.getByRole('status')).toHaveText('Loading services, environments, and incidents…')
    await expect(scope).toHaveAttribute('aria-busy', 'true')
    await expect(page.getByRole('button', { name: 'Start investigation', exact: true })).toBeDisabled()
    await expect(scope.locator('.loading-dot').first()).toHaveCSS('animation-name', 'loading-dot')
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await expect(scope.locator('.loading-dot').first()).toHaveCSS('animation-name', 'none')
    await page.screenshot({ path: `../.local/loading-${testInfo.project.name}.png`, fullPage: true, scale: 'css' })
  } finally { releaseOptions() }
  await expect(scope).toHaveAttribute('aria-busy', 'false')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  await page.screenshot({ path: `../.local/home-${testInfo.project.name}.png`, fullPage: true, scale: 'css' })
  await expect(page.getByRole('button', { name: 'Foundation check', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'AI investigation', exact: true })).toHaveCount(0)
  await expect(page.getByLabel('Service', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Environment', { exact: true })).toBeVisible()
  await page.getByLabel('Service', { exact: true }).selectOption('checkout-api')
  await page.getByLabel('Environment', { exact: true }).selectOption('production')
  await page.getByRole('radio', { name: 'Checkout error spike', exact: true }).check()
  await page.getByRole('button', { name: 'After a deployment', exact: true }).click()
  await expect(page.getByLabel('Describe your incident')).toHaveValue(/Errors increased/)
  // Capture the browser contract without creating a provider-backed job.
  await page.route('**/api/investigations', route => route.request().method() === 'POST'
    ? route.fulfill({ status: 503, json: { error: { message: 'Submission captured for the browser check.' } } })
    : route.continue())
  const options = await page.request.get('/api/agent/options')
  const configuration = await options.json() as { available: boolean; datasets: Array<{ services: unknown[] }> }
  if (!configuration.available) {
    await expect(page.getByRole('button', { name: 'Start investigation', exact: true })).toBeDisabled()
    // Enable only the page fixture to verify the submission contract without provider credentials.
    await page.route('**/api/agent/options', async route => {
      const response = await route.fetch()
      const body = await response.json() as Record<string, unknown>
      await route.fulfill({ response, json: { ...body, available: true } })
    })
    await page.reload()
    await page.getByLabel('Service', { exact: true }).selectOption('checkout-api')
    await page.getByLabel('Environment', { exact: true }).selectOption('production')
    await page.getByRole('radio', { name: 'Checkout error spike', exact: true }).check()
    await page.getByRole('button', { name: 'After a deployment', exact: true }).click()
  }
  if (configuration.datasets.some(dataset => dataset.services.length)) {
    const submitted = page.waitForRequest(request => request.url().endsWith('/api/investigations') && request.method() === 'POST')
    await page.getByRole('button', { name: 'Start investigation', exact: true }).click()
    const input = (await submitted).postDataJSON() as { mode: string; scope: { dataset_id: string } }
    expect(input.mode).toBe('agent')
    expect(input.scope.dataset_id).toBeTruthy()
    await expect(page.getByRole('alert')).toHaveText('Submission captured for the browser check.')
  } else {
    await expect(page.getByRole('button', { name: 'Start investigation', exact: true })).toBeDisabled()
  }
  await page.reload()
  await expect(page.getByLabel('Service', { exact: true })).toBeVisible()
  if (testInfo.project.name === 'mobile') await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('link', { name: 'Investigations', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Investigations', exact: true })).toBeVisible()
  if (testInfo.project.name === 'mobile') await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('button', { name: 'Sign out', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()
  expect(errors).toEqual([])
})
