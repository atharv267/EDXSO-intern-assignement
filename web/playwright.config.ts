import { defineConfig, devices } from "@playwright/test";

const chromeChannel = process.env.PW_USE_CHROME === "1" ? "chrome" : undefined;
const externalBaseUrl = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  retries: 0,
  use: {
    baseURL: externalBaseUrl ?? "http://127.0.0.1:3000",
    trace: "off",
    channel: chromeChannel,
  },
  ...(externalBaseUrl
    ? {}
    : {
        webServer: {
          command: "pnpm run start",
          url: "http://127.0.0.1:3000",
          reuseExistingServer: !process.env.CI,
          timeout: 60_000,
        },
      }),
  projects: [
    {
      name: "chromium-desktop",
      use: { ...devices["Desktop Chrome"], channel: chromeChannel },
    },
    {
      name: "chromium-mobile",
      use: { ...devices["Pixel 5"], channel: chromeChannel },
    },
  ],
});
