import { expect, test } from "@playwright/test";

import { handleRunStream, mockLangGraphAPI } from "./utils/mock-api";

test("completed live reasoning collapses and keeps its label without changing control mode", async ({
  page,
}) => {
  const responseMessage = {
    id: "ai-reasoning",
    type: "ai",
    content: "A complete reply.",
    additional_kwargs: { reasoning_content: "I considered the question." },
  };
  mockLangGraphAPI(page, {
    // The finished run reloads its stored messages.
    createdThreadMessages: [
      { id: "human-reasoning", type: "human", content: "Explain briefly" },
      responseMessage,
    ],
  });
  const warnings: string[] = [];
  page.on("console", (message) => {
    if (/changing from (uncontrolled|controlled) to/.test(message.text())) {
      warnings.push(message.text());
    }
  });
  await page.route("**/runs/stream", async (route) => {
    // Keep the turn open for a moment before delivering a complete reply.
    await new Promise((resolve) => setTimeout(resolve, 1200));
    return handleRunStream(route, {}, undefined, {
      responseMessage,
    });
  });

  await page.goto("/workspace/chats/new");
  const textarea = page.getByPlaceholder(/describe what you need/i);
  await expect(textarea).toBeVisible();
  await textarea.fill("Explain briefly");
  await textarea.press("Enter");

  await expect(page.getByText("A complete reply.")).toBeVisible();
  // The measured time comes from the server; reasoning-duration.spec.ts has it.
  const reasoning = page.getByRole("button", { name: /Reasoning$/ });
  await expect(reasoning).toBeVisible();
  const label = await reasoning.textContent();
  await expect(reasoning).toHaveAttribute("aria-expanded", "false");
  await reasoning.click();
  await expect(reasoning).toHaveAttribute("aria-expanded", "true");
  await expect(reasoning).toHaveText(label!);
  expect(warnings).toEqual([]);
});
