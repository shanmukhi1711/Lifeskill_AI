import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function resolveExecutablePath(): string | undefined {
  if (process.env.PLAYWRIGHT_EXECUTABLE_PATH) {
    return process.env.PLAYWRIGHT_EXECUTABLE_PATH;
  }
  const candidates = [
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  ];
  return candidates.find((p) => fs.existsSync(p));
}

const backendDir = path.resolve(__dirname, "..", "backend");
const backendPython =
  process.platform === "win32"
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : "python3";

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: {
    timeout: 15_000,
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:5174",
    headless: true,
    acceptDownloads: true,
    launchOptions: {
      executablePath: resolveExecutablePath(),
    },
  },
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : [
        {
          command: `"${backendPython}" -m uvicorn app.main:app --host 127.0.0.1 --port 8010`,
          cwd: backendDir,
          url: "http://127.0.0.1:8010/api/v1/health",
          reuseExistingServer: false,
          timeout: 60_000,
          env: {
            DATABASE_URL: "sqlite+aiosqlite:///./lifeskill_e2e.db",
            JWT_SECRET_KEY: "e2e-test-secret-key-at-least-32-chars",
            CORS_ORIGINS: '["http://127.0.0.1:5174","http://localhost:5174"]',
          },
        },
        {
          command: "npm run dev -- --host 127.0.0.1 --port 5174",
          url: "http://127.0.0.1:5174",
          reuseExistingServer: false,
          timeout: 60_000,
          env: {
            VITE_API_PROXY: "http://127.0.0.1:8010",
          },
        },
      ],
});
