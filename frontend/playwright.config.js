import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: [['json', { outputFile: process.env.PLAYWRIGHT_REPORT_PATH || 'test-results/playwright.json' }]],
  outputDir: process.env.PLAYWRIGHT_OUTPUT_DIR || 'test-results',
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || 'http://127.0.0.1:5173',
    browserName: 'chromium',
    headless: true,
    launchOptions: { channel: 'chrome' },
    trace: 'retain-on-failure',
  },
});
