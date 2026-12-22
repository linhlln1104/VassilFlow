import { afterEach, expect, test } from "@rstest/core";
import { cleanup, render, screen, within } from "@testing-library/react";

import { ModelOutcomes } from "@/components/workspace/usage/model-outcomes";
import { enUS } from "@/core/i18n/locales/en-US";
import type { ModelOutcome } from "@/core/usage/types";

afterEach(cleanup);

const cells = (name: string) => {
  const row = screen.getByRole("rowheader", { name }).closest("tr")!;
  return within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
};

test("shows each rate with its counts and keeps unchecked runs out of it", () => {
  const outcomes: ModelOutcome[] = [
    {
      model: "model-a",
      runs: 10,
      verdicts: {
        success: 2,
        failed: 1,
        partial: 1,
        unverified: 4,
        interrupted: 1,
      },
      pass_rate: 0.5,
      reviews: 3,
      approved: 2,
      approval_rate: 0.6667,
    },
    {
      model: null,
      runs: 1,
      verdicts: {},
      pass_rate: null,
      reviews: 0,
      approved: 0,
      approval_rate: null,
    },
  ];
  render(
    <ModelOutcomes outcomes={outcomes} locale="en-US" text={enUS.usage} />,
  );
  expect(cells("model-a")).toEqual([
    "50% (2/4)",
    "2",
    "1",
    "1",
    "6",
    "10",
    "67% (2/3)",
  ]);
  expect(cells(enUS.usage.unknown)).toEqual([
    "—",
    "0",
    "0",
    "0",
    "1",
    "1",
    "—",
  ]);
});

test("says so when no run has finished", () => {
  render(<ModelOutcomes outcomes={[]} locale="en-US" text={enUS.usage} />);
  expect(screen.getByText(enUS.usage.noOutcomes)).toBeTruthy();
  expect(screen.queryByRole("table")).toBeNull();
});
