import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL;
if (!baseURL) throw new Error("Set E2E_BASE_URL to the actual local or approved staging frontend URL.");
const target = new URL(baseURL);
const hostname = target.hostname.toLowerCase();
const local = ["localhost", "127.0.0.1", "::1"].includes(hostname);
if (hostname === "4c.in" || hostname.endsWith(".4c.in") || hostname.endsWith(".invalid")) {
  throw new Error("Refusing to run browser tests against production or a placeholder target.");
}
if (!((target.protocol === "https:" && process.env.E2E_TARGET_APPROVED === "staging")
  || (local && target.protocol === "http:" && process.env.E2E_ALLOW_LOCAL === "yes"))) {
  throw new Error("Use an explicitly approved HTTPS staging target, or opt in to localhost with E2E_ALLOW_LOCAL=yes.");
}
if (!process.env.E2E_API_URL) throw new Error("Set E2E_API_URL to the actual API origin.");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
});
