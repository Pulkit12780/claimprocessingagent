import { vi } from "vitest";
import type {
  Claim,
  ClaimHistory,
  ClaimSummary,
  Handler,
  Policy,
  Step,
} from "./types";

export const summaries: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled",
    submitted_on: "2026-06-24",
    amount_claimed: 420,
    status: "decided",
    decision: "approve",
    payout: 1250,
    paid: true,
  },
  {
    claim_id: "CLM-1002",
    customer_name: "Sam Lee",
    claim_type: "baggage",
    summary: "Bag lost",
    submitted_on: "2026-06-25",
    amount_claimed: 300,
    status: "waiting",
    decision: null,
    payout: null,
    paid: false,
  },
];

export const waitingClaim: Claim = {
  claim_id: "CLM-1002",
  policy_id: "POL-2002",
  customer_id: "CUS-3002",
  customer_name: "Sam Lee",
  claim_type: "baggage",
  submitted_on: "2026-06-25",
  incident_date: "2026-06-20",
  incident_location: "Lisbon, Portugal",
  summary: "Bag lost",
  story: "My bag never arrived.",
  items: [{ description: "Suitcase", category: "baggage", amount: 300 }],
  amount_claimed: 300,
  documents: [
    { name: "Carrier report", type: "carrier_report", content: "Bag lost." },
  ],
  status: "waiting",
  decision: null,
  payment: null,
  sign_off: null,
};

export const decidedClaim: Claim = {
  ...waitingClaim,
  status: "decided",
  decision: {
    decision: "approve",
    payout: 1250,
    reason: "The bag was lost by the carrier. The items are covered.",
    policy_section: "Section 5, Baggage",
    thread_id: "t1",
    decided_at: "2026-11-29T10:00:00+00:00",
  },
  payment: { amount: 1250, paid_at: "2026-11-29T10:01:00+00:00" },
  sign_off: {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    signed_at: "2026-11-29T10:01:00+00:00",
  },
};

export const awaitingClaim: Claim = {
  ...decidedClaim,
  status: "awaiting_sign_off",
  payment: null,
  sign_off: null,
};

export const policy: Policy = {
  policy_id: "POL-2002",
  plan: "premium",
  add_ons: ["electronics_plus"],
  purchased_on: "2026-04-22",
  sold_through: "Website",
  trip: {
    destination: "Lisbon, Portugal",
    departs_on: "2026-06-10",
    returns_on: "2026-06-21",
    trip_cost: 3100,
  },
  travelers: ["Sam Lee"],
  status: "active",
  plan_details: {
    plan: "premium",
    name: "UnderCover Premium",
    trip_cancellation_max: 5000,
    trip_delay_waiting_hours: 6,
    trip_delay_max: 800,
    baggage_delay_waiting_hours: 12,
    baggage_delay_max: 300,
    baggage_max: 1500,
    per_item_limit: 300,
    passport_max: 250,
    emergency_medical_max: 100000,
    deductible: 50,
  },
  add_on_details: [
    { add_on: "electronics_plus", name: "Electronics Plus", effect: "" },
  ],
};

export const history: ClaimHistory = {
  customer_id: "CUS-3002",
  name: "Sam Lee",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      claim_type: "baggage_delay",
      summary: "Bag arrived late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

export const steps: Step[] = [
  {
    step_id: 1,
    thread_id: "t1",
    kind: "tool_call",
    content: "get_claim {}",
    created_at: "2026-11-29T10:00:00+00:00",
  },
  {
    step_id: 2,
    thread_id: "t1",
    kind: "tool_result",
    content: 'get_claim: {"claim_id":"CLM-1002"}',
    created_at: "2026-11-29T10:00:01+00:00",
  },
  {
    step_id: 3,
    thread_id: "t1",
    kind: "message",
    content: "Approved, $1,250.00.",
    created_at: "2026-11-29T10:00:02+00:00",
  },
];

export const handlers: Handler[] = [
  { handler_id: "HND-01", name: "Dana Whitfield", role: "Senior" },
  { handler_id: "HND-02", name: "Marcus Oyelaran", role: "Handler" },
];

type Routes = Record<string, unknown>;

/** Stub fetch with a JSON reply for each "METHOD path"; GET is the default. */
export function fakeApi(routes: Routes) {
  const fetch = vi.fn((path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    const body = key in routes ? routes[key] : routes[path];
    if (body === undefined) {
      return Promise.resolve(new Response("{}", { status: 404 }));
    }
    return Promise.resolve(new Response(JSON.stringify(body)));
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

export function claimRoutes(claim: Claim): Routes {
  return {
    [`/api/claims/${claim.claim_id}`]: claim,
    [`/api/claims/${claim.claim_id}/steps`]: [],
    "/api/policies/POL-2002": policy,
    "/api/customers/CUS-3002/claim-history": history,
    "/api/handlers": handlers,
    "/api/health": { status: "ok" },
  };
}
