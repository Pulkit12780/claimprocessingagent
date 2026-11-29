# Status

The claims pilot is being built from `docs/PLAN.md`.

## Built

- Phase 1: the backend's database and read API. SQLite seeded from `data/` (never `data/evals/` or `data/security/`), with operations to list the queue, get a claim, a policy with its plan, a customer's claim history, the policy wording, the agent's instructions (`backend/instructions.md`) and the handlers.
- Phase 2: decisions, payments and sign-off. A claim moves from waiting to in progress to decided, or to waiting for sign-off when an approval is over $1,000. `pay_claim` refuses a payment over the limit (403) until a handler signs off, and signing off records the payment.
- Phase 3: the UnderCover Agent (`agent/`). LangChain's `create_agent` on OpenRouter, with its instructions fetched from the backend and six tools that call the API: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim` and `pay_claim`. The claim tools are bound to the one claim being worked. Each step is posted to the backend as it happens.
- Phase 4: the dashboard's queue (`#/`) with counts for each state, and the claim page (`#/claims/CLM-1001`) with the decision, story, items, documents, policy and earlier claims. The look follows `docs/BRAND.md`, in light and dark mode.
- Phase 5: the agent's activity on the claim page, step by step, updated every two seconds while the claim is in progress. A sign-off control for claims waiting for sign-off. The agent's instructions, read only (`#/instructions`). The queue refreshes every five seconds.

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend (port 8000) and the dashboard (port 5173)
- `uv run -m backend.seed`: rebuild `undercover.db` from `data/`, putting the queue back to the start
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running)
- `uv run -m agent CLM-1001`: work one claim
- `npm run check`: every check

The agent uses `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME`, such as `openrouter/free`.

The database is `undercover.db` at the repo root, or the path in `DATABASE_PATH`. The backend creates it on startup if it's missing.
