import { expect, type Locator, type Page } from "@playwright/test";

/** Opens the form that edits an agent, with every folded section open. */
export async function openAgentForm(
  page: Page,
  name: string,
): Promise<Locator> {
  await page.goto(`/workspace/agents/${name}/edit`, {
    waitUntil: "domcontentloaded",
  });
  const form = page.getByRole("form", { name: "Edit agent", exact: true });
  await expect(form).toBeVisible({ timeout: 15_000 });
  for (const title of [
    "Tools, skills, knowledge and subagents",
    "Thinking and output",
  ])
    await form.locator("summary").filter({ hasText: title }).click();
  return form;
}

/** Opens the menu of one agent in the agents table. */
export async function openAgentMenu(
  page: Page,
  name: string,
): Promise<Locator> {
  await page
    .getByRole("button", { name: `Actions for ${name}`, exact: true })
    .click();
  return page.getByRole("menu");
}
