// Browser smoke test against the production build (`vite preview`).
// Covers: artifact loading, navigation, run/fold selectors, filters that change data, future-reveal
// state, the rescale experiment, keyboard access and a mobile layout check.
import { chromium } from 'playwright';
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import assert from 'node:assert/strict';

const PORT = 5192;
const BASE = `http://localhost:${PORT}/`;
const shots = process.env.CLV_SHOTS_DIR;
if (shots) mkdirSync(shots, { recursive: true });

const server = spawn('npx', ['vite', 'preview', '--port', String(PORT), '--strictPort'], { stdio: 'pipe' });
const waitForServer = async () => {
  for (let i = 0; i < 60; i++) {
    try { if ((await fetch(BASE)).ok) return; } catch { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error('preview server did not start; run `npm run build` first');
};

let failed = false;
const browser = await chromium.launch();
try {
  await waitForServer();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(String(e)));
  const shot = async (name) => { if (shots) await page.screenshot({ path: `${shots}/${name}.png`, fullPage: true }); };
  const step = (name) => console.log(`  ok  ${name}`);

  // Overview renders real artifact data.
  await page.goto(BASE);
  await page.waitForSelector('[data-testid="headline-metrics"] tbody tr');
  assert.equal(await page.locator('[data-testid="headline-metrics"] tbody tr').count(), 3);
  assert.match(await page.locator('[data-testid="production-experience"]').innerText(), /500 million/);
  assert.match(await page.locator('[data-testid="demo-scale"]').innerText(), /measured/i);
  await shot('overview');
  step('overview shows three scored models and separated scale sections');

  // Keyboard: first Tab lands on the skip link.
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement?.textContent), 'Skip to content');
  step('skip link is first in tab order');

  // Run selector changes the run.
  const runBefore = await page.locator('[data-testid="run-id"]').innerText();
  const runOptions = await page.locator('[data-testid="run-select"] option').evaluateAll((o) => o.map((x) => x.value));
  assert.ok(runOptions.length >= 2, 'expected at least two exported runs');
  const metricsBefore = await page.locator('[data-testid="headline-metrics"]').innerText();
  await page.selectOption('[data-testid="run-select"]', runOptions[1]);
  await page.waitForFunction((b) => document.querySelector('[data-testid="run-id"]')?.textContent !== b, runBefore);
  await page.waitForSelector('[data-testid="headline-metrics"] tbody tr');
  assert.notEqual(await page.locator('[data-testid="headline-metrics"]').innerText(), metricsBefore);
  await page.selectOption('[data-testid="run-select"]', runOptions[0]);
  await page.waitForSelector('[data-testid="headline-metrics"] tbody tr');
  step('run selector swaps to a different run and different metrics');

  // Navigation + fold selector: changing the prediction date changes the model's fit_at.
  await page.click('nav.tabs a:has-text("Methodology")');
  await page.waitForSelector('[data-testid="fit-at"]');
  assert.equal(await page.locator('h1').innerText(), 'Methodology & Data Audit');
  const fitBefore = await page.locator('[data-testid="fit-at"]').innerText();
  const folds = await page.locator('[data-testid="fold-select"] option').evaluateAll((o) => o.map((x) => x.value));
  const currentFold = await page.locator('[data-testid="fold-select"]').inputValue();
  await page.selectOption('[data-testid="fold-select"]', folds.find((f) => f !== currentFold));
  await page.waitForFunction((b) => document.querySelector('[data-testid="fit-at"]')?.textContent !== b, fitBefore);
  await shot('methodology');
  await page.selectOption('[data-testid="fold-select"]', currentFold);
  step('fold selector changes fit_at (the model is re-selected with the date)');

  // Customer Explorer: future hidden by default, revealed on demand, reset on customer change.
  await page.click('nav.tabs a:has-text("Customer Explorer")');
  await page.waitForSelector('[data-testid="reveal"]');
  assert.equal(await page.locator('[data-testid="observed-value"]').count(), 0);
  assert.equal(await page.locator('[data-testid="reveal"]').getAttribute('aria-pressed'), 'false');
  await shot('explorer-hidden');
  await page.locator('[data-testid="reveal"]').focus();
  await page.keyboard.press('Enter');
  await page.waitForSelector('[data-testid="observed-value"]');
  assert.equal(await page.locator('[data-testid="reveal"]').getAttribute('aria-pressed'), 'true');
  assert.match(await page.locator('[data-testid="reveal-status"]').innerText(), /Label matured/);
  await shot('explorer-revealed');
  await page.locator('.cust-list button').nth(4).click();
  assert.equal(await page.locator('[data-testid="observed-value"]').count(), 0);
  step('reveal-future state: hidden -> revealed via keyboard -> reset when the customer changes');

  // Model Lab: filters genuinely change the displayed data.
  await page.click('nav.tabs a:has-text("Model Lab")');
  await page.waitForSelector('[data-testid="lab-metrics"] tbody tr');
  await page.waitForSelector('.recharts-surface');
  const countAll = await page.locator('[data-testid="row-count"]').innerText();
  const labAll = await page.locator('[data-testid="lab-metrics"]').innerText();
  await shot('model-lab');
  await page.selectOption('[data-testid="dim-select"]', 'cohort');
  await page.waitForFunction((b) => document.querySelector('[data-testid="row-count"]')?.textContent !== b, countAll);
  assert.notEqual(await page.locator('[data-testid="lab-metrics"]').innerText(), labAll);
  const seg1 = await page.locator('[data-testid="lab-metrics"]').innerText();
  const segs = await page.locator('[data-testid="segment-select"] option').evaluateAll((o) => o.map((x) => x.value));
  await page.selectOption('[data-testid="segment-select"]', segs[1]);
  assert.notEqual(await page.locator('[data-testid="lab-metrics"]').innerText(), seg1);
  await page.selectOption('[data-testid="dim-select"]', 'all');
  assert.equal(await page.locator('[data-testid="lab-metrics"]').innerText(), labAll);
  step('slice filters change row counts and metrics, and reset restores them');

  // Rescale experiment: ranking unchanged, calibration changed.
  const gini = await page.locator('[data-testid="scaled-normalized_gini"]').innerText();
  const bias = await page.locator('[data-testid="scaled-aggregate_bias"]').innerText();
  await page.locator('[data-testid="rescale"] input[type="range"]').focus();
  for (let i = 0; i < 6; i++) await page.keyboard.press('ArrowRight');
  assert.equal(await page.locator('[data-testid="factor"]').innerText(), '2.30×');
  assert.equal(await page.locator('[data-testid="scaled-normalized_gini"]').innerText(), gini);
  assert.notEqual(await page.locator('[data-testid="scaled-aggregate_bias"]').innerText(), bias);
  step('rescale slider: ranking metric unchanged, bias changed');

  // Mobile layout: no horizontal overflow on any view.
  const mobile = await browser.newPage({ viewport: { width: 390, height: 800 } });
  for (const view of ['overview', 'explorer', 'model-lab', 'methodology']) {
    await mobile.goto(`${BASE}#/${view}`);
    await mobile.waitForSelector('main h1');
    await mobile.waitForTimeout(300);
    const overflow = await mobile.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert.ok(overflow <= 1, `${view}: horizontal overflow of ${overflow}px at 390px`);
    if (shots) await mobile.screenshot({ path: `${shots}/mobile-${view}.png`, fullPage: true });
  }
  step('mobile (390px): no horizontal overflow on four views');

  assert.deepEqual(errors, [], `console errors: ${errors.join(' | ')}`);
  step('no console errors');
  console.log('browser smoke test passed');
} catch (e) {
  failed = true;
  console.error('browser smoke test FAILED\n', e);
} finally {
  await browser.close();
  server.kill();
}
process.exit(failed ? 1 : 0);
