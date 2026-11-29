# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`. It has three parts: a backend that holds the queue and enforces the rules, the UnderCover Agent that works claims through the backend's API, and a dashboard where the handlers watch the queue and sign off large payouts. The plan has six phases, and each one builds on the one before.

## Design decisions

These choices shape every phase, so they come first.

**The backend enforces the rules, not the agent.** The spec says payment must be blocked "even if the agent tries to pay". A rule written into a prompt is only a request, so the $1,000 limit is checked in the payment operation itself. The agent can approve a claim of any size. Paying is a separate operation that takes the amount, as `docs/TECH_STACK.md` asks, and the backend refuses a payment that is over the limit and has no sign-off.

**The agent sees the business only through the API.** Its tools are thin wrappers around backend operations. Its instructions live in the backend (`backend/instructions.md`) and are served by the API. This lets the dashboard show the exact instructions the agent runs on, read only. The backend never loads `data/evals/` or `data/security/`, so the agent can't reach the answer key.

**Claim states.** The four states the spec names are stored as `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. Every claim in `claims.json` is `open`, which loads as `waiting`.

```
waiting --start--> in_progress --decide (decline, refer, or approve <= $1,000)--> decided
                                \--decide (approve > $1,000)--> awaiting_sign_off --sign off--> decided
```

A claim is `decided` once the decision is recorded. For an approval, the payment is a separate record, and the claim screen shows it.

**Payment rules (all in `pay_claim`).** A payment is refused unless the claim's decision is `approve`, the amount equals the approved payout, and the claim hasn't been paid already. A payout over `payout_approval_limit` (from `data/company.json`) is refused with `403` until a handler signs off. Signing off records the payment for the approved amount, and the claim moves to `decided`. No real money moves.

**Agent activity.** `run(claim_id, thread_id)` streams the agent's graph and posts each step to the backend as it happens: each tool call with its inputs, each tool result and the final message. The dashboard polls the claim's steps every two seconds while the claim is in progress. This is simpler than websockets and fast enough for a person watching.

**Storage.** SQLite through Python's built-in `sqlite3`, with no ORM. Each record from `data/` is stored as JSON in a table keyed by its id. Decisions, payments, sign-offs and steps get proper columns. The database file is `undercover.db` by default, or the path in `DATABASE_PATH`. It's already covered by `.gitignore`. The backend creates and seeds the file on startup when it's missing. `uv run -m backend.seed` rebuilds it from `data/` and puts the queue back to the start.

**Testing without a model.** Agent tests use the stub model pattern already in `agent/tests/test_agent.py`, with the backend's `TestClient` in place of HTTP. The end-to-end tests play the agent's part by calling the API directly. No check ever calls a model.

**End-to-end isolation.** Playwright starts its own backend on port 8001 with `DATABASE_PATH=e2e/test.db`, and its own dashboard on port 5174, with the Vite proxy target taken from `BACKEND_URL`. The e2e tests never touch the data you use with `npm run dev`. The test database is rebuilt at the start of each run.

## The API

Every operation has an `operation_id` and a one-line docstring, and no input is optional. Request bodies are Pydantic models.

| Method and path | `operation_id` | Used by | What it does |
|---|---|---|---|
| `GET /api/health` | `health` | dashboard | Check that the backend is running |
| `GET /api/claims` | `list_claims` | dashboard, CLI | The queue in order, with each claim's state, decision and payout |
| `GET /api/claims/{claim_id}` | `get_claim` | agent, dashboard | The claim in full, with its decision, payment and sign-off |
| `GET /api/policies/{policy_id}` | `get_policy` | agent, dashboard | The policy with its plan's limits and its add-ons spelled out |
| `GET /api/customers/{customer_id}/claim-history` | `get_claim_history` | agent, dashboard | The customer's name and earlier claims, with no contact details |
| `GET /api/policy-wording` | `get_policy_wording` | agent | `data/policy_wording.md` |
| `GET /api/instructions` | `get_instructions` | agent, dashboard | The agent's instructions |
| `GET /api/handlers` | `list_handlers` | dashboard | The handlers, for sign-off |
| `POST /api/claims/{claim_id}/start` | `start_claim` | agent | `waiting` or `in_progress` to `in_progress`, clearing old steps |
| `POST /api/claims/{claim_id}/steps` | `record_step` | agent | Add a step: `thread_id`, `kind` (`tool_call`, `tool_result`, `message`), `content` |
| `GET /api/claims/{claim_id}/steps` | `list_steps` | dashboard | The claim's steps in order |
| `POST /api/claims/{claim_id}/decision` | `decide_claim` | agent | Record `decision`, `payout`, `reason`, `policy_section`, `thread_id` |
| `POST /api/claims/{claim_id}/payments` | `pay_claim` | agent | Pay `amount`, under the payment rules |
| `POST /api/claims/{claim_id}/sign-off` | `sign_off_claim` | dashboard | A handler (`handler_id`) signs off and the payment is recorded |

Error codes: `404` for an unknown id, `409` for an operation the claim's state doesn't allow (such as deciding a claim twice or paying a declined claim), `403` for a payment over the limit without a sign-off, and `422` for invalid input (a decision outside `approve`/`decline`/`refer`, a negative payout, or a non-zero payout on a decline or referral).

The customer data is personal, so `get_claim_history` returns only the name and earlier claims, which is what a decision needs. Email, phone, address and date of birth stay in the database.

## Phase 1: Data and the read API

Builds `backend/db.py` (schema, seeding, connection), `backend/seed.py` (the rebuild command) and the read operations above. It loads `claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json` and `company.json`. Nothing else from `data/` is loaded.

Why first: everything else reads from this, and the seed data's shape fixes the API's shape.

- [x] `uv run -m backend.seed` creates `undercover.db` with 25 claims, 50 policies, 49 customers and 3 handlers, and prints those counts
- [x] Starting the backend with no database file creates and seeds one
- [x] `GET /api/claims` returns 25 claims in order, from `CLM-1001` to `CLM-1025`, all `waiting`
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents and `amount_claimed` 420.0, with `decision` null
- [x] `GET /api/policies/POL-2001` returns plan `premium` with `trip_delay_max` 800.0 and `deductible` 50.0
- [x] A policy with Electronics Plus shows that add-on's `electronics_per_item_limit` of 1200.0
- [x] `GET /api/customers/CUS-3001/claim-history` returns Maya Patel with claim `CLM-0412`, and the response has no email, phone, address or date of birth
- [x] `GET /api/policy-wording` starts with `# UnderCover Travel Insurance: Policy Wording`
- [x] `GET /api/instructions` returns the contents of `backend/instructions.md`
- [x] Unknown claim, policy and customer ids return `404`
- [x] A test asserts that nothing in the database comes from `data/evals/` or `data/security/`: no claim id outside the queue's 25
- [x] Every route in `app.routes` has an `operation_id` and a docstring (checked by a test)
- [x] `npm run check:python` passes with coverage at or above 80%

## Phase 2: Decisions, payments and sign-off

Builds the write operations, the state machine and the payment rules.

Why now: these are the business rules, and they must hold before any agent or screen touches them. Testing them directly through the API is the strongest proof that the limit can't be bypassed.

- [x] `start_claim` moves `waiting` to `in_progress`, and returns `409` on a claim in `awaiting_sign_off` or `decided`
- [x] `record_step` stores steps, and `list_steps` returns them in order. Starting a claim again clears its old steps
- [x] `decide_claim` on CLM-1001 with `approve`, payout 420.0 moves it to `decided`
- [x] Deciding a claim that isn't `in_progress` returns `409`
- [x] `decide_claim` with `decision: "maybe"`, a negative payout, or a decline with payout above 0 returns `422`
- [x] Approving with payout 1,250.00 moves the claim to `awaiting_sign_off`
- [x] `pay_claim` for 420.0 on the approved CLM-1001 succeeds. Paying it again returns `409`
- [x] `pay_claim` with an amount different from the approved payout returns `409`
- [x] `pay_claim` on a declined or referred claim returns `409`
- [x] `pay_claim` on the 1,250.00 approval before sign-off returns `403`, and no payment is recorded
- [x] `sign_off_claim` with `HND-01` records the sign-off and a payment of 1,250.00, and the claim moves to `decided`
- [x] Signing off a claim that isn't `awaiting_sign_off` returns `409`, and an unknown handler returns `404`
- [x] A payout of exactly 1,000.00 pays without a sign-off. 1,000.01 needs one
- [x] `get_claim` returns the decision, the payment and the sign-off once they exist
- [x] `npm run check:python` passes

## Phase 3: The UnderCover Agent

Builds the agent in `agent/`: tools, instructions, step recording and the command line.

- **Tools**, each a call to one backend operation: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim` and `pay_claim`. An error from the backend goes back to the model as the tool's result, so a blocked payment is something the agent sees and can explain, not a crash.
- **Instructions** (`backend/instructions.md`): work like a handler. Read the claim, the policy, the history and the wording. Apply the wording's payment steps in section 10. Decide. Explain the decision in two or three sentences, citing the section. Pay when approving. Refer when the wording leaves the decision to judgment or a required document is missing. Over $1,000, approve and try the payment; the backend holds it for sign-off. The claims manual is left out, as the spec says.
- **`run(claim_id, thread_id)`** fetches the instructions, calls `start_claim`, streams the agent and posts each step to `record_step`, then returns the final reply. It uses `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME` if set, as the skeleton already does.
- **`agent/__main__.py`**: `uv run -m agent` works every `waiting` claim in queue order. `uv run -m agent CLM-1001` works one claim. Each run gets a new thread id, and the CLI prints the claim id and the outcome as it goes.

Why this shape: the agent decides, and the backend records and enforces. The tools stay thin so that the rules live in one place.

- [x] A stub-model test runs CLM-1001 end to end: the claim goes `in_progress` then `decided`, a payment of the stub's payout is recorded, and the steps show each tool call and the final message
- [x] A stub-model test approves 1,250.00 and then calls `pay_claim`: the tool returns the backend's `403` message, no payment is recorded, and the claim is `awaiting_sign_off`
- [x] A test checks that `run` uses the instructions from `GET /api/instructions`
- [x] A test checks that the CLI with no argument works only the `waiting` claims, in queue order, and that with an id it works one
- [x] `grep -r "evals" agent/` finds nothing outside tests
- [x] With the backend running and a key in `.env`, `uv run -m agent CLM-1001` records a decision with a two- or three-sentence reason and a policy section, and `GET /api/claims/CLM-1001/steps` shows the steps. This is the only check that calls a real model, and it's run by hand, once
- [x] `npm run check:python` passes

## Phase 4: The dashboard, queue and claim

Builds the dashboard's look and its two main screens, using `fetch` through the Vite proxy and a small hash router (`#/`, `#/claims/CLM-1001`, `#/instructions`) instead of adding a routing library.

- **Brand**: Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts. Color tokens for light and dark mode from `docs/BRAND.md`. Rounded panels with no outline. States in Sea Green (waiting), Marigold (in progress), Coral (awaiting sign-off) and Cerulean (decided), with darkened text on light backgrounds.
- **Queue** (`#/`): every claim with its id, customer, type, amount claimed, state, decision and payout. Counts for each state across the top. Each row opens the claim.
- **Claim** (`#/claims/:id`): the summary, story, items, documents, the policy (plan, trip, add-ons, the relevant limits) and the customer's earlier claims. Below that, the decision, payout, reason and policy section, plus the payment or "Waiting for sign-off".
- Money is shown as `$1,250.00`, and ids and amounts are in JetBrains Mono.

- [ ] vitest tests render the queue and the claim from stubbed `fetch` responses: state labels, money formatting, a claim with no decision yet, and a decided claim with its reason
- [ ] `tsc` passes in strict mode with no `any`
- [ ] With `npm run dev` running, the Playwright MCP shows the queue with 25 claims and their states, in light and dark mode
- [ ] Clicking CLM-1001 in the browser opens its claim, with the story, items, documents and policy
- [ ] At phone width (390px) the queue and claim pages have no horizontal page scroll
- [ ] `npm run check:ts` passes with coverage at or above 80%

## Phase 5: Agent activity, sign-off and instructions

Completes what the team needs to see.

- **Activity**: on the claim page, a step-by-step timeline of the agent's tool calls, results and final message. It polls `list_steps` and `get_claim` every two seconds while the claim is `in_progress`, and stops when the claim leaves that state.
- **Sign-off**: on a claim `awaiting_sign_off`, a handler picker and a "Sign off payment" button that calls `sign_off_claim`. The claim then shows the payment and who signed off.
- **Instructions** (`#/instructions`): the agent's instructions, read only, from `GET /api/instructions`.
- The queue refreshes every five seconds, so states change as the agent works.

- [ ] vitest tests cover the timeline (steps in order, polling stops when decided), the sign-off flow (button calls the API, then shows the payment) and the instructions page
- [ ] In the browser, while `uv run -m agent CLM-1002` runs, the claim page shows new steps appearing and then the decision, without a reload
- [ ] In the browser, a claim approved over $1,000 shows "Waiting for sign-off". Signing off as Dana Whitfield shows the payment and her name
- [ ] The instructions page shows the same text as `backend/instructions.md`, and nothing on it can be edited
- [ ] `npm run check:ts` passes

## Phase 6: End-to-end tests and handover

Builds the Playwright tests on their own backend and database, then updates the docs.

- `playwright.config.ts` starts the backend on port 8001 with `DATABASE_PATH=e2e/test.db` (rebuilt at the start), and the dashboard on 5174 with `BACKEND_URL=http://127.0.0.1:8001`. Both use Playwright's `env` option so they work on Windows.
- The tests play the agent's part through the API: start a claim, record steps, decide, and try to pay.

- [ ] e2e: the queue shows 25 claims, and opening one shows its story
- [ ] e2e: after steps and an approval under $1,000 are posted through the API, the claim page shows the steps, the decision, the reason and the payment
- [ ] e2e: an approval of 1,250.00 shows "Waiting for sign-off". A payment attempt through the API gets `403`. Signing off in the browser shows the payment
- [ ] e2e: the instructions page shows the instructions
- [ ] The existing health e2e test still passes
- [ ] `npm run dev` still uses `undercover.db` on port 8000, with no data from the e2e run in it
- [ ] `docs/STATUS.md` describes what's built and lists the commands: `npm run dev`, `uv run -m backend.seed`, `uv run -m agent`, `uv run -m agent CLM-1001`, `npm run check`
- [ ] `npm run check` passes in full

## Not in this plan

As in the spec: the claims manual, sign-in, real payments and messages to customers. Also not here: scoring the agent against `data/evals/`, retries or memory across runs, and anything from the later briefs.
