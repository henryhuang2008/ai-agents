import { expect, test } from '@playwright/test'
import { spawn } from 'node:child_process'
import { resolve } from 'node:path'

test('watch a draft arrive through SSE and reopen its validated approval', async ({ page }) => {
  test.skip(!process.env.E2E_WORKFLOW_FIXTURES, 'Opt in with local deterministic workflow fixtures')
  test.setTimeout(60000)
  const cwd = resolve('../backend')
  const python = resolve(cwd, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
  const worker = spawn(python, ['-m', 'tests.support.browser_fixture', '--wait'], { cwd, stdio: ['pipe', 'pipe', 'pipe'] })
  const done = new Promise<number | null>((resolve, reject) => { worker.on('exit', resolve); worker.on('error', reject) })
  const identifier = new Promise<string>((resolve, reject) => {
    let buffer = ''
    worker.stdout.on('data', chunk => {
      buffer += String(chunk)
      if (buffer.includes('\n')) {
        try { resolve((JSON.parse(buffer.split('\n')[0]) as { id: string }).id) } catch { reject(new Error('Invalid fixture response')) }
      }
    })
    worker.on('error', reject)
    worker.on('exit', code => { if (code) reject(new Error('Streaming fixture failed')) })
  })
  try {
    const id = await identifier
    await page.goto('/')
    await page.getByLabel('Email', { exact: true }).fill(process.env.DEMO_EMAIL || 'demo@example.com')
    await page.getByLabel('Password', { exact: true }).fill(process.env.DEMO_PASSWORD || 'local-demo-only')
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'What should we investigate?' })).toBeVisible()
    await page.goto(`/?investigation=${id}`)
    await expect(page.getByText('Live updates · progress is saved')).toBeVisible()
    worker.stdin.end('run\n')
    await expect(page.getByText('Draft · validating evidence', { exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Conversation' })).toContainText('The retrieved logs and metric windows')
    await expect(page.getByRole('button', { name: 'Approve simulation', exact: true })).toBeVisible()
    expect(await done).toBe(0)
    const events = await (await page.request.get(`/api/investigations/${id}/events`)).json() as Array<{ type: string }>
    expect(events.filter(event => event.type === 'message.delta').length).toBeGreaterThan(1)
    await page.reload()
    await expect(page.getByRole('button', { name: 'Approve simulation', exact: true })).toBeVisible()
    await expect(page.getByText('Draft · validating evidence', { exact: true })).toHaveCount(0)
    await page.getByRole('button', { name: 'Cancel investigation', exact: true }).click()
    await expect(page.getByText('cancelled', { exact: true })).toBeVisible()
  } finally {
    worker.kill()
  }
})
