import fs from "node:fs";
import path from "node:path";

const srcDir = path.resolve(process.cwd(), "src");
const staticDir = path.resolve(process.cwd(), ".next", "static");

if (!fs.existsSync(staticDir)) {
  console.error(`ERROR: Build output not found at ${staticDir}. Run 'pnpm build' first.`);
  process.exit(1);
}

// Strict zero-tolerance check on all application source files under src/
const SRC_FORBIDDEN = [
  { name: "localhost in app src", regex: /localhost/i },
  { name: "127.0.0.1 in app src", regex: /127\.0\.0\.1/ },
  { name: "service_role in app src", regex: /service_role/i },
  { name: "SUPABASE_JWT_SECRET in app src", regex: /SUPABASE_JWT_SECRET/ },
  { name: "server-only prompt in app src", regex: /INTERNAL_PROMPT_V1/ },
];

// Built client chunks may include narrow third-party library constants (documented explicitly):
// - @supabase/auth-js default option {url:"http://localhost:9999"} (overridden when env is set)
const BUNDLE_ALLOWLIST_SUBSTRINGS = ['url:"http://localhost:9999"'];

const BUNDLE_FORBIDDEN = [
  { name: "localhost URL in client bundle", regex: /https?:\/\/localhost(?::\d+)?(?:\/[A-Za-z0-9_./-]*)?/gi },
  { name: "127.0.0.1 URL in client bundle", regex: /https?:\/\/127\.0\.0\.1(?::\d+)?(?:\/[A-Za-z0-9_./-]*)?/gi },
  { name: "localhost:8000 API reference", regex: /localhost:8000/i },
  { name: "service_role key reference", regex: /service_role/i },
  { name: "SUPABASE_SERVICE_ROLE_KEY", regex: /SUPABASE_SERVICE_ROLE_KEY/ },
  { name: "SUPABASE_JWT_SECRET", regex: /SUPABASE_JWT_SECRET/ },
  { name: "server-only prompt template", regex: /INTERNAL_PROMPT_V1/ },
  { name: "sourceMappingURL comment", regex: /sourceMappingURL=/ },
];

function walk(dir) {
  const results = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) results.push(...walk(full));
    else results.push(full);
  }
  return results;
}

const findings = [];

for (const file of walk(srcDir)) {
  if (!/\.(ts|tsx|js|jsx|mjs|css)$/.test(file)) continue;
  const content = fs.readFileSync(file, "utf8");
  for (const rule of SRC_FORBIDDEN) {
    if (rule.regex.test(content)) {
      findings.push({ file: path.relative(process.cwd(), file), rule: rule.name });
    }
  }
}

const staticFiles = walk(staticDir);
for (const file of staticFiles) {
  if (file.endsWith(".map")) {
    findings.push({ file: path.relative(process.cwd(), file), rule: "source map file emitted" });
    continue;
  }
  if (!/\.(js|mjs|css|html|json)$/.test(file)) continue;
  let content = fs.readFileSync(file, "utf8");
  for (const allowed of BUNDLE_ALLOWLIST_SUBSTRINGS) {
    content = content.replaceAll(allowed, "");
  }
  for (const rule of BUNDLE_FORBIDDEN) {
    const match = content.match(rule.regex);
    if (match) {
      findings.push({
        file: path.relative(process.cwd(), file),
        rule: rule.name,
        sample: String(match[0]).slice(0, 80),
      });
    }
  }
}

console.log(`Scanned src/ and ${staticFiles.length} built static asset(s) in .next/static`);
if (findings.length > 0) {
  console.error("BUNDLE SCAN FAILED:");
  for (const f of findings) {
    const detail = f.sample ? ` (${f.sample})` : "";
    console.error(`  - [${f.rule}] ${f.file}${detail}`);
  }
  process.exit(1);
}
console.log(
  "BUNDLE SCAN PASSED: zero app-src localhost refs, zero localhost/secret/prompt leaks in .next/static, zero source maps.",
);
console.log(
  "Note: exact @supabase/auth-js fallback constant url:\"http://localhost:9999\" is explicitly allowlisted.",
);
