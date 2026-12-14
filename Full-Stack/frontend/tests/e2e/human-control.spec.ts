import { expect, test, type Page } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { resolve } from 'node:path'

test.skip(!process.env.E2E_WORKFLOW_FIXTURES, 'Opt in with E2E_WORKFLOW_FIXTURES=1 and a host backend venv')

function fixture(outcome = 'rollback') {
  const cwd = resolve('../backend')
  const python = resolve(cwd, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
  const output = execFileSync(python, ['-m', 'tests.support.browser_fixture', '--outcome', outcome], { cwd, encoding: 'utf8', timeout: 30000, stdio: ['ignore', 'pipe', 'pipe'] })
  return (JSON.parse(output.trim().split('\n').at(-1)!) as { id: string }).id
}

async function signIn(page: Page) {
  await page.goto('/')
  await page.getByLabel('Email', { exact: true }).fill(process.env.DEMO_EMAIL || 'demo@example.com')
  await page.getByLabel('Password', { exact: true }).fill(process.env.DEMO_PASSWORD || 'local-demo-only')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'What should we investigate?' })).toBeVisible()
}

test('inspect evidence, reopen approval, approve once, and verify simulated recovery', async ({ page, context }, testInfo) => {
  test.setTimeout(90000)
  const id = fixture()
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await signIn(page)
  let connections = 0
  await page.route('**/api/investigations/*/stream?*', route => {
    connections += 1
    return connections === 1 ? route.abort('failed') : route.continue()
  })
  await page.goto(`/?investigation=${id}`)
  await expect(page.getByText('Connection interrupted.', { exact: false })).toBeVisible()
  await expect.poll(() => connections).toBeGreaterThanOrEqual(2)
  await expect(page.getByText('Live updates · progress is saved')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Approve simulation', exact: true })).toBeVisible()
  const citation = page.getByRole('button', { name: /View evidence/ }).first()
  await citation.focus()
  await citation.press('Enter')
  await expect(page.getByRole('dialog', { name: 'Evidence source' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog', { name: 'Evidence source' })).not.toBeVisible()
  await expect(citation).toBeFocused()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Approve simulation', exact: true })).toBeVisible()
  await context.setOffline(true)
  await page.waitForTimeout(700)
  await context.setOffline(false)
  await page.getByLabel('Decision note', { exact: false }).fill('Reviewed the exact demo version and evidence.')
  await page.screenshot({ path: `../.local/approval-${testInfo.project.name}.png`, fullPage: true, scale: 'css' })
  await page.getByRole('button', { name: 'Approve simulation', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Simulation result' })).toContainText('Simulated recovery checks passed', { timeout: 35000 })
  await expect(page.getByText('completed', { exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('region', { name: 'Simulation result' })).toHaveCount(1)
  if (testInfo.project.name === 'mobile') await page.getByRole('button', { name: /^activity$/i }).click()
  await expect(page.getByRole('region', { name: 'Activity timeline' })).toContainText('Simulated recovery verified.')
  const sequences = await page.locator('[data-event-sequence]').evaluateAll(nodes => nodes.map(node => node.getAttribute('data-event-sequence')))
  expect(new Set(sequences).size).toBe(sequences.length)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  if (testInfo.project.name === 'mobile') await page.getByRole('button', { name: /^report$/i }).click()
  await page.screenshot({ path: `../.local/recovery-${testInfo.project.name}.png`, fullPage: true, scale: 'css' })
  expect(errors).toEqual([])
})

test('reject a proposal and save an escalation without recovery', async ({ page }) => {
  test.setTimeout(60000)
  const id = fixture()
  await signIn(page)
  await page.goto(`/?investigation=${id}`)
  await page.getByLabel('Decision note', { exact: false }).fill('The database owner should review this first.')
  await page.getByRole('button', { name: 'Reject proposal' }).click()
  await expect(page.getByRole('region', { name: 'Escalation summary' })).toContainText('database owner', { timeout: 35000 })
  await expect(page.getByRole('region', { name: 'Simulation result' })).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('region', { name: 'Escalation summary' })).toContainText('No external notification was sent.')
})

test('cancel pending approval and display insufficient evidence and safe failure', async ({ page }) => {
  test.setTimeout(90000)
  const pending = fixture()
  const insufficient = fixture('insufficient')
  const failed = fixture('failed')
  await signIn(page)
  await page.goto(`/?investigation=${pending}`)
  await page.getByRole('button', { name: 'Cancel investigation', exact: true }).click()
  await expect(page.getByText('cancelled', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Approve simulation', exact: true })).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Simulation result' })).toHaveCount(0)
  await page.goto(`/?investigation=${insufficient}`)
  await expect(page.getByRole('region', { name: 'Escalation summary' })).toBeVisible()
  await expect(page.getByText('Confidence:', { exact: false })).toContainText('low')
  await page.goto(`/?investigation=${failed}`)
  await expect(page.getByRole('button', { name: 'Retry as new investigation' })).toBeVisible()
  await expect(page.getByText('Interrupted draft · not validated')).toBeVisible()
})
