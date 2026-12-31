import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'tests/e2e',
  outputDir: '.verification/test-results',
  fullyParallel: true,
  workers: 4,
  reporter: 'list',
  timeout: 30_000,
  use: {
    baseURL: 'http://127.0.0.1:4175',
    screenshot: 'only-on-failure',
  },
  projects: [
    // Uses the installed Chrome, so no separate browser download is needed.
    { name: 'chrome', use: { browserName: 'chromium', channel: 'chrome' } },
    {
      name: 'firefox',
      // Several copies of Firefox slow each other down enough to exceed the time limit.
      workers: 1,
      use: {
        browserName: 'firefox',
        // Deny location access by default, as the other browsers do in tests.
        launchOptions: { firefoxUserPrefs: { 'permissions.default.geo': 2 } },
      },
    },
    { name: 'webkit', use: { browserName: 'webkit' } },
  ],
  // Tests the production build. API responses are simulated by the tests.
  webServer: {
    command: 'npx vite build --logLevel warn && npx vite preview',
    url: 'http://127.0.0.1:4175',
    env: { VITE_API_BASE_URL: 'http://127.0.0.1:8010' },
    reuseExistingServer: false,
  },
})
