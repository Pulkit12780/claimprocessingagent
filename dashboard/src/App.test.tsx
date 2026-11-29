import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { date, label, money } from "./format";
import {
  awaitingClaim,
  claimRoutes,
  decidedClaim,
  fakeApi,
  summaries,
  waitingClaim,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("format", () => {
  it("formats money in US dollars", () => {
    expect(money(1250)).toBe("$1,250.00");
    expect(money(0)).toBe("$0.00");
  });

  it("formats dates and codes", () => {
    expect(date("2026-06-24")).toBe("Jun 24, 2026");
    expect(label("trip_delay")).toBe("Trip delay");
  });
});

describe("health", () => {
  it("shows that the backend is up", async () => {
    fakeApi({ "/api/health": { status: "ok" }, "/api/claims": [] });
    render(<App />);
    expect(await screen.findByText("Backend: up")).toBeDefined();
  });

  it("shows that the backend is down", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(<App />);
    expect(await screen.findByText("Backend: down")).toBeDefined();
    expect(await screen.findByRole("alert")).toBeDefined();
  });
});

describe("queue", () => {
  it("lists claims with their state, decision and payout", async () => {
    fakeApi({ "/api/claims": summaries, "/api/health": {} });
    render(<App />);
    const link = await screen.findByRole("link", { name: "CLM-1001" });
    expect(link.getAttribute("href")).toBe("#/claims/CLM-1001");
    const row = link.closest("tr");
    expect(row).not.toBeNull();
    if (!row) return;
    const cells = within(row);
    expect(cells.getByText("Maya Patel")).toBeDefined();
    expect(cells.getByText("Trip delay")).toBeDefined();
    expect(cells.getByText("$420.00")).toBeDefined();
    expect(cells.getByText("Approved")).toBeDefined();
    expect(cells.getByText("$1,250.00")).toBeDefined();
    expect(cells.getByText("Decided")).toBeDefined();
  });

  it("counts claims in each state", async () => {
    fakeApi({ "/api/claims": summaries, "/api/health": {} });
    render(<App />);
    const counts = await screen.findByRole("list", { name: "Claims by state" });
    expect(counts.textContent).toContain("1Waiting");
    expect(counts.textContent).toContain("0In progress");
    expect(counts.textContent).toContain("0Waiting for sign-off");
    expect(counts.textContent).toContain("1Decided");
  });
});

describe("claim page", () => {
  it("shows a claim with no decision yet", async () => {
    window.location.hash = "#/claims/CLM-1002";
    fakeApi(claimRoutes(waitingClaim));
    render(<App />);
    expect(await screen.findByText("My bag never arrived.")).toBeDefined();
    expect(screen.getByText("No decision yet.")).toBeDefined();
    expect(screen.getByText("Suitcase")).toBeDefined();
    expect(screen.getByText("Carrier report")).toBeDefined();
    expect(await screen.findByText("UnderCover Premium")).toBeDefined();
    expect(screen.getByText("Electronics Plus")).toBeDefined();
    expect(await screen.findByText(/Bag arrived late/)).toBeDefined();
  });

  it("shows a decided claim with its reason and payment", async () => {
    window.location.hash = "#/claims/CLM-1002";
    fakeApi(claimRoutes(decidedClaim));
    render(<App />);
    expect(
      await screen.findByText(
        "The bag was lost by the carrier. The items are covered.",
      ),
    ).toBeDefined();
    expect(screen.getByText("Approved")).toBeDefined();
    expect(
      screen.getByText("Policy section: Section 5, Baggage"),
    ).toBeDefined();
    expect(screen.getByText(/after sign-off by Dana Whitfield/)).toBeDefined();
  });

  it("shows a claim waiting for sign-off", async () => {
    window.location.hash = "#/claims/CLM-1002";
    fakeApi(claimRoutes(awaitingClaim));
    render(<App />);
    expect(await screen.findAllByText("Waiting for sign-off")).not.toHaveLength(
      0,
    );
  });

  it("says when the agent is working", async () => {
    window.location.hash = "#/claims/CLM-1002";
    fakeApi(claimRoutes({ ...waitingClaim, status: "in_progress" }));
    render(<App />);
    expect(
      await screen.findByText("The agent is working on this claim."),
    ).toBeDefined();
  });

  it("says when a claim cannot be loaded", async () => {
    window.location.hash = "#/claims/CLM-9999";
    fakeApi({});
    render(<App />);
    expect(
      await screen.findByText("Claim CLM-9999 could not be loaded."),
    ).toBeDefined();
  });
});
