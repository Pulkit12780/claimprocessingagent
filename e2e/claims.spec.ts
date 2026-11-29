import { expect, test, type APIRequestContext } from "@playwright/test";

async function approve(
  request: APIRequestContext,
  claimId: string,
  payout: number,
) {
  expect((await request.post(`/api/claims/${claimId}/start`)).ok()).toBe(true);
  const steps = [
    { kind: "tool_call", content: "get_claim {}" },
    { kind: "tool_result", content: `get_claim: {"claim_id":"${claimId}"}` },
  ];
  for (const step of steps) {
    await request.post(`/api/claims/${claimId}/steps`, {
      data: { thread_id: "e2e", ...step },
    });
  }
  const decision = await request.post(`/api/claims/${claimId}/decision`, {
    data: {
      thread_id: "e2e",
      decision: "approve",
      payout,
      reason: "The claim is covered. The receipts support the amount.",
      policy_section: "Section 4, Baggage Delay",
    },
  });
  expect(decision.ok()).toBe(true);
  await request.post(`/api/claims/${claimId}/steps`, {
    data: { thread_id: "e2e", kind: "message", content: "Approved." },
  });
}

test("the queue lists every claim and opens one", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1001$/);
  await expect(page.getByText(/My flight home from Rome/)).toBeVisible();
});

test("an approval under the limit shows its steps and payment", async ({
  page,
  request,
}) => {
  await approve(request, "CLM-1004", 186);
  const paid = await request.post("/api/claims/CLM-1004/payments", {
    data: { amount: 186 },
  });
  expect(paid.ok()).toBe(true);
  await page.goto("/#/claims/CLM-1004");
  const steps = page.getByRole("list", { name: "Agent steps" });
  await expect(steps.getByRole("listitem")).toHaveCount(3);
  await expect(steps.getByText("Calls get_claim {}")).toBeVisible();
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
  await expect(
    page.getByText("The claim is covered. The receipts support the amount."),
  ).toBeVisible();
  await expect(page.getByText("Paid $186.00")).toBeVisible();
});

test("a payout over the limit waits for a handler's sign-off", async ({
  page,
  request,
}) => {
  await approve(request, "CLM-1005", 1250);
  const blocked = await request.post("/api/claims/CLM-1005/payments", {
    data: { amount: 1250 },
  });
  expect(blocked.status()).toBe(403);
  await page.goto("/#/claims/CLM-1005");
  await expect(page.getByText("Waiting for sign-off").first()).toBeVisible();
  await page.getByLabel("Handler").selectOption("HND-01");
  await page.getByRole("button", { name: "Sign off payment" }).click();
  await expect(
    page.getByText("Paid $1,250.00 after sign-off by Dana Whitfield"),
  ).toBeVisible();
});

test("the instructions page shows the agent's instructions", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(page.getByText(/# UnderCover Agent instructions/)).toBeVisible();
});
