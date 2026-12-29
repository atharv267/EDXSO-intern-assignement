import { expect, test } from "@playwright/test";

test("studio landing page renders without layout overflow or leaked secrets", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Generate Video Ad" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Generate Video" })).toBeVisible();

  // Confirm no horizontal overflow on desktop or mobile viewports
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);

  const html = await page.content();
  expect(html).not.toContain("INTERNAL_PROMPT_V1");
  expect(html).not.toContain("service_role");
});

test("login and demo catalog pages are reachable and responsive", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  await page.goto("/demo");
  await expect(page.getByRole("heading", { name: "Demo Catalog (Fictional)" })).toBeVisible();
});
