import http from "node:http";
import { chromium } from "playwright";

const TARGET_URL = process.env.CANARY_TARGET_URL ?? "http://proxy:8080";
const INTERVAL_MS = Number(process.env.CANARY_INTERVAL_MS ?? "60000");
const METRICS_PORT = Number(process.env.CANARY_METRICS_PORT ?? "9108");
const INCIDENT_SIM_BAD_URL = process.env.CANARY_EXPECT_ORIGIN ?? TARGET_URL;

// 1x1 synthetic PNG used solely for the canary upload probe
const TINY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

let lastSuccess = 1;
let lastDurationSec = 0;
let runsTotal = 0;
let failuresTotal = 0;
let lastError = "";

async function runCanaryOnce() {
  const start = Date.now();
  runsTotal += 1;
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
    const context = await browser.newContext();
    const page = await context.newPage();

    const badClientRequests = [];
    page.on("request", (req) => {
      const url = req.url();
      if (url.includes("localhost:8000") || url.includes("127.0.0.1:8000")) {
        badClientRequests.push(url);
      }
    });

    await page.goto(TARGET_URL, { waitUntil: "networkidle", timeout: 20_000 });
    await page.getByRole("heading", { name: "Generate Video Ad" }).waitFor({ timeout: 10_000 });

    // Detect if the built client bundle or page triggers a broken localhost:8000 call
    const html = await page.content();
    const scriptCheck = await page.evaluate(async () => {
      const scripts = [...document.querySelectorAll("script[src]")].map((el) => el.getAttribute("src"));
      const hits = [];
      for (const src of scripts.slice(0, 20)) {
        if (!src) continue;
        try {
          const text = await (await fetch(src)).text();
          if (text.includes("localhost:8000")) hits.push(src);
        } catch {
          // ignore cross-origin script fetch errors
        }
      }
      return hits;
    });

    if (html.includes("localhost:8000") || scriptCheck.length > 0 || badClientRequests.length > 0) {
      throw new Error(
        `Client bundle/page attempted broken localhost:8000 API call (scripts=${scriptCheck.join(",")}, requests=${badClientRequests.join(",")})`,
      );
    }

    // If canary user token is configured, actually click Generate Video end-to-end
    const email = process.env.SYNTHETIC_USER_EMAIL ?? "";
    const password = process.env.SYNTHETIC_USER_PASSWORD ?? "";
    if (email && password && !password.startsWith("replace-")) {
      await page.goto(`${TARGET_URL}/login`, { waitUntil: "networkidle", timeout: 15_000 });
      await page.fill("#email", email);
      await page.fill("#password", password);
      await page.getByRole("button", { name: "Sign in" }).click();
      await page.waitForURL(`${TARGET_URL}/`, { timeout: 15_000 });

      await page.setInputFiles("#product-image", {
        name: "canary.png",
        mimeType: "image/png",
        buffer: TINY_PNG,
      });
      await page.fill("#product-description", "Synthetic canary health check probe");

      const [genResp] = await Promise.all([
        page.waitForResponse(
          (r) => r.url().startsWith(`${INCIDENT_SIM_BAD_URL}/api/generate`) || r.url().includes("/api/generate"),
          { timeout: 15_000 },
        ),
        page.getByRole("button", { name: "Generate Video" }).click(),
      ]);
      if (genResp.status() !== 202) {
        throw new Error(`Expected 202 from /api/generate, got ${genResp.status()}`);
      }
    }

    lastSuccess = 1;
    lastError = "";
    console.log(JSON.stringify({ ts: new Date().toISOString(), service: "canary", level: "INFO", result: "ok" }));
  } catch (err) {
    lastSuccess = 0;
    failuresTotal += 1;
    lastError = err instanceof Error ? err.message : String(err);
    console.error(
      JSON.stringify({
        ts: new Date().toISOString(),
        service: "canary",
        level: "ERROR",
        result: "fail",
        error: lastError,
      }),
    );
  } finally {
    lastDurationSec = (Date.now() - start) / 1000;
    if (browser) await browser.close();
  }
}

const server = http.createServer((req, res) => {
  if (req.url === "/metrics") {
    res.writeHead(200, { "Content-Type": "text/plain; version=0.0.4" });
    res.end(
      [
        "# HELP edxso_synthetic_generate_success 1 if last canary run succeeded, 0 if failed.",
        "# TYPE edxso_synthetic_generate_success gauge",
        `edxso_synthetic_generate_success ${lastSuccess}`,
        "# HELP edxso_synthetic_generate_duration_seconds Duration of last canary run in seconds.",
        "# TYPE edxso_synthetic_generate_duration_seconds gauge",
        `edxso_synthetic_generate_duration_seconds ${lastDurationSec.toFixed(3)}`,
        "# HELP edxso_synthetic_runs_total Total canary runs.",
        "# TYPE edxso_synthetic_runs_total counter",
        `edxso_synthetic_runs_total ${runsTotal}`,
        "# HELP edxso_synthetic_failures_total Total canary failures.",
        "# TYPE edxso_synthetic_failures_total counter",
        `edxso_synthetic_failures_total ${failuresTotal}`,
        "",
      ].join("\n"),
    );
    return;
  }
  if (req.url === "/health") {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ ok: lastSuccess === 1, last_error: lastError || null }));
    return;
  }
  res.writeHead(404);
  res.end();
});

server.listen(METRICS_PORT, "0.0.0.0", () => {
  console.log(JSON.stringify({ service: "canary", level: "INFO", message: `listening on :${METRICS_PORT}` }));
  void runCanaryOnce();
  setInterval(() => {
    void runCanaryOnce();
  }, INTERVAL_MS);
});
