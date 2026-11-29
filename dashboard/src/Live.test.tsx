import {
  act,
  cleanup,
  fireEvent,
  render,
  renderHook,
  screen,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { useApi } from "./api";
import {
  awaitingClaim,
  claimRoutes,
  decidedClaim,
  fakeApi,
  steps,
  waitingClaim,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function calls(fetch: ReturnType<typeof fakeApi>, path: string): number {
  return fetch.mock.calls.filter(([p]) => p === path).length;
}

describe("useApi", () => {
  it("polls while refreshMs is above 0 and stops on unmount", async () => {
    vi.useFakeTimers();
    const fetch = fakeApi({ "/api/x": [] });
    const { unmount } = renderHook(() => useApi("/api/x", 2000));
    await act(() => vi.advanceTimersByTimeAsync(4100));
    expect(calls(fetch, "/api/x")).toBe(3);
    unmount();
    await act(() => vi.advanceTimersByTimeAsync(4000));
    expect(calls(fetch, "/api/x")).toBe(3);
  });
});

describe("agent activity", () => {
  it("shows the steps in order", async () => {
    window.location.hash = "#/claims/CLM-1002";
    fakeApi({
      ...claimRoutes(decidedClaim),
      "/api/claims/CLM-1002/steps": steps,
    });
    render(<App />);
    const list = await screen.findByRole("list", { name: "Agent steps" });
    const items = list.querySelectorAll("li");
    expect(items).toHaveLength(3);
    expect(items[0].textContent).toBe("Calls get_claim {}");
    expect(items[1].textContent).toContain("Result from get_claim");
    expect(items[1].textContent).toContain('{"claim_id":"CLM-1002"}');
    expect(items[2].textContent).toBe("Reply Approved, $1,250.00.");
  });

  it("says when the agent has not worked the claim", async () => {
    window.location.hash = "#/claims/CLM-1002";
    fakeApi(claimRoutes(waitingClaim));
    render(<App />);
    expect(
      await screen.findByText("The agent has not worked this claim yet."),
    ).toBeDefined();
  });

  it("polls while the claim is in progress", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    window.location.hash = "#/claims/CLM-1002";
    const fetch = fakeApi(
      claimRoutes({ ...waitingClaim, status: "in_progress" }),
    );
    render(<App />);
    await screen.findByText("The agent has not worked this claim yet.");
    const before = calls(fetch, "/api/claims/CLM-1002/steps");
    await act(() => vi.advanceTimersByTimeAsync(4100));
    expect(calls(fetch, "/api/claims/CLM-1002/steps")).toBe(before + 2);
    expect(calls(fetch, "/api/claims/CLM-1002")).toBeGreaterThan(2);
  });

  it("stops polling once the claim is decided", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    window.location.hash = "#/claims/CLM-1002";
    const fetch = fakeApi(claimRoutes(decidedClaim));
    render(<App />);
    await screen.findByText("The agent has not worked this claim yet.");
    const claims = calls(fetch, "/api/claims/CLM-1002");
    const stepCalls = calls(fetch, "/api/claims/CLM-1002/steps");
    await act(() => vi.advanceTimersByTimeAsync(6000));
    expect(calls(fetch, "/api/claims/CLM-1002")).toBe(claims);
    expect(calls(fetch, "/api/claims/CLM-1002/steps")).toBe(stepCalls);
  });
});

describe("sign-off", () => {
  it("signs off as a handler and shows the payment", async () => {
    window.location.hash = "#/claims/CLM-1002";
    const routes: Record<string, unknown> = {
      ...claimRoutes(awaitingClaim),
      "POST /api/claims/CLM-1002/sign-off": decidedClaim,
    };
    const fetch = fakeApi(routes);
    render(<App />);
    const button = await screen.findByRole("button", {
      name: "Sign off payment",
    });
    expect(button.hasAttribute("disabled")).toBe(true);
    fireEvent.change(screen.getByLabelText("Handler"), {
      target: { value: "HND-01" },
    });
    routes["/api/claims/CLM-1002"] = decidedClaim;
    fireEvent.click(button);
    expect(
      await screen.findByText(/after sign-off by Dana Whitfield/),
    ).toBeDefined();
    const post = fetch.mock.calls.find(([p]) => p.endsWith("/sign-off"));
    expect(post?.[1]?.body).toBe(JSON.stringify({ handler_id: "HND-01" }));
  });

  it("says when the sign-off fails", async () => {
    window.location.hash = "#/claims/CLM-1002";
    fakeApi(claimRoutes(awaitingClaim));
    render(<App />);
    fireEvent.change(await screen.findByLabelText("Handler"), {
      target: { value: "HND-01" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign off payment" }));
    expect(
      await screen.findByText("The sign-off did not go through."),
    ).toBeDefined();
  });
});

describe("instructions", () => {
  it("shows the agent's instructions, read only", async () => {
    window.location.hash = "#/instructions";
    fakeApi({
      "/api/instructions": { instructions: "# UnderCover Agent instructions" },
      "/api/health": {},
    });
    render(<App />);
    expect(
      await screen.findByText("# UnderCover Agent instructions"),
    ).toBeDefined();
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});
