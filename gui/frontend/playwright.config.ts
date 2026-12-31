import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: {
    browserName: "chromium",
    headless: true,
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE }
      : {},
    baseURL: "http://127.0.0.1:18502",
  },
  webServer: [
    {
      command: "uv run --locked --project .. python ../tests/browser_server.py live-ready",
      url: "http://127.0.0.1:18504",
      reuseExistingServer: false,
    },
    {
      command:
        "uv run --locked --project .. python ../tests/browser_server.py normal",
      url: "http://127.0.0.1:18502",
      reuseExistingServer: false,
    },
    {
      command:
        "uv run --locked --project .. python ../tests/browser_server.py stale",
      url: "http://127.0.0.1:18503",
      reuseExistingServer: false,
    },
  ],
});
