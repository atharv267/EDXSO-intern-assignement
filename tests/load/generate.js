import http from "k6/http";
import { check, sleep } from "k6";
import { Counter } from "k6/metrics";
import { b64decode } from "k6/encoding";

// Targets LOCAL ORIGIN ONLY (never Cloudflare or any third-party host).
const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8080";
const TOKENS = (__ENV.TEST_TOKENS || __ENV.TEST_TOKEN || "")
  .split(",")
  .map((t) => t.trim())
  .filter(Boolean);

// Synthetic 1x1 PNG binary
const PNG_BYTES = b64decode(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "std",
  "s",
);

const acceptedJobs = new Counter("edxso_load_jobs_202");
const rateLimited = new Counter("edxso_load_jobs_429");
const outOfCredits = new Counter("edxso_load_jobs_402");
const serverErrors = new Counter("edxso_load_jobs_5xx");

export const options = {
  scenarios: {
    concurrent_creators: {
      executor: "constant-vus",
      vus: 50,
      duration: __ENV.LOAD_DURATION || "60s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<2000"],
  },
};

export default function () {
  if (TOKENS.length === 0) {
    // Fallback read-only check when no synthetic JWTs are supplied
    const res = http.get(`${BASE_URL}/api/demo/catalog?limit=12`);
    check(res, { "catalog status is 200 or 429": (r) => r.status === 200 || r.status === 429 });
    sleep(0.5);
    return;
  }

  const token = TOKENS[(__VU - 1) % TOKENS.length];
  const idemKey = `k6-vu${__VU}-iter${__ITER}-${Date.now()}`;
  const reqId = `k6-${__VU}-${__ITER}-${Date.now()}`;

  const payload = {
    description: `Fictional load-test product vu=${__VU} iter=${__ITER}`,
    image: http.file(PNG_BYTES, "product.png", "image/png"),
  };

  const res = http.post(`${BASE_URL}/api/generate`, payload, {
    headers: {
      Authorization: `Bearer ${token}`,
      "Idempotency-Key": idemKey,
      "X-Request-ID": reqId,
    },
    tags: { endpoint: "POST /api/generate" },
  });

  if (res.status === 202) acceptedJobs.add(1);
  else if (res.status === 429) rateLimited.add(1);
  else if (res.status === 402) outOfCredits.add(1);
  else if (res.status >= 500) serverErrors.add(1);

  check(res, {
    "status is 202/402/429 (no 5xx)": (r) => r.status === 202 || r.status === 402 || r.status === 429,
  });

  sleep(0.5);
}
