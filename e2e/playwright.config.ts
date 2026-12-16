// Playwright configuration of the end-to-end tests.
// The tests run against the whole stack started by scripts/e2e.sh; BASE_URL is
// the frontend (nginx), which proxies /api to the backend.
// The "setup" project logs the demo coach in once; the other projects reuse
// its session cookie (storageState). login.spec.ts starts without it.
import { defineConfig, devices } from '@playwright/test';
import { STORAGE_STATE } from './tests/coach';

export default defineConfig({
  testDir: './tests',
  timeout: 30_000,
  expect: { timeout: 10_000 },
  // a test.only left in the code fails the CI run
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: [
    ['list'],
    ['junit', { outputFile: 'reports/junit.xml' }],
    ['html', { outputFolder: 'reports/html', open: 'never' }],
  ],
  outputDir: 'reports/test-results',
  use: {
    baseURL: process.env.BASE_URL ?? 'http://localhost:8080',
    // evidence for a failed test (kept as a CI artifact)
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  // desktop and phone: the same flows on both layouts
  projects: [
    { name: 'setup', testMatch: /auth\.setup\.ts/ },
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], storageState: STORAGE_STATE },
      dependencies: ['setup'],
    },
    {
      name: 'phone',
      use: { ...devices['Pixel 7'], storageState: STORAGE_STATE },
      dependencies: ['setup'],
    },
  ],
});
