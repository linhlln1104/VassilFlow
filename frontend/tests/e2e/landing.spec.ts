import { expect, test } from "@playwright/test";

import { mockLangGraphAPI } from "./utils/mock-api";

test.describe("Landing page", () => {
  test("renders the header, hero, and every section anchor the menu links to", async ({
    page,
  }) => {
    await page.goto("/");

    await expect(
      page.locator("header").first().getByText("VassilFlow", { exact: true }),
    ).toBeVisible();
    await expect(page.locator("h1")).toHaveCount(1);
    await expect(
      page.locator("main").getByRole("link", { name: /get started/i }),
    ).toBeVisible();
    for (const id of [
      "case-studies",
      "skills",
      "sandbox",
      "whats-new",
      "community",
    ]) {
      await expect(page.locator(`#${id}`)).toHaveCount(1);
    }
  });

  test("opens a bundled demo without a session", async ({ page }) => {
    await page.goto("/");
    await page
      .locator("footer")
      .getByRole("link", { name: "Demo", exact: true })
      .click();

    await expect(page).toHaveURL(/\/showcase\/vf-demo-orchestrator-run$/);
    await expect(
      page.getByText("I will run this as a four-lane harness workflow"),
    ).toBeVisible({ timeout: 15_000 });
  });

  test("mobile navigation exposes landing links", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/");
    await page.getByRole("button", { name: "Open menu" }).click();

    const menu = page.getByRole("dialog");
    await expect(menu.getByRole("link", { name: "Live Demo" })).toBeVisible();
    await expect(menu.getByRole("link", { name: "Get Started" })).toBeVisible();
    await expect(
      menu.getByRole("link", { name: "GitHub", exact: true }).first(),
    ).toBeVisible();
  });

  for (const width of [320, 375, 390]) {
    test(`does not overflow at ${width}px width`, async ({ page }) => {
      await page.setViewportSize({ width, height: 812 });
      await page.goto("/");

      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
        .toBeLessThanOrEqual(width);
      await expect(page.locator("main").first()).toBeInViewport();
    });
  }

  test("Get Started link navigates to workspace", async ({ page }) => {
    mockLangGraphAPI(page);

    await page.goto("/");

    const getStarted = page
      .locator("main")
      .getByRole("link", { name: /get started/i });
    await getStarted.click();

    // Should redirect to /workspace/chats/new
    await page.waitForURL("**/workspace/chats/new");
    await expect(page).toHaveURL(/\/workspace\/chats\/new/);
  });
});
