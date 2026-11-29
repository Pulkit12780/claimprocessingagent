# Status

The claims pilot from `docs/PLAN.md` is built: all six phases.

## What's built

- **Backend** (`backend/`): FastAPI on SQLite, seeded from `data/` (never `data/evals/` or `data/security/`). It holds the queue, policies, claim histories, the policy wording and the agent's instructions (`backend/instructions.md`). A claim moves from waiting to in progress, then to decided, or to waiting for sign-off when an approval is over $1,000. `pay_claim` refuses a payout over the limit (403) until a handler signs off, and signing off records the payment. Customer contact details never leave the backend.
- **Agent** (`agent/`): LangChain's `create_agent` on OpenRouter. It fetches its instructions from the backend and works one claim through six tools that call the API: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `decide_claim` and `pay_claim`. The claim tools are bound to the claim being worked. Each step is posted to the backend as it happens.
- **Dashboard** (`dashboard/`): the queue with counts for each state (`#/`, refreshed every five seconds). The claim page (`#/claims/CLM-1001`) shows the decision and reasons, the agent's activity step by step (live while the claim is in progress), the sign-off control, the story, items, documents, policy and earlier claims. Also the agent's instructions, read only (`#/instructions`). The look follows `docs/BRAND.md`, in light and dark mode.
- **End-to-end tests** (`e2e/`): Playwright, on their own backend (port 8001, `e2e/test.db`, rebuilt each run) and dashboard (port 5174).

## Commands

- `uv sync` and `npm install`: install everything
- `npm run dev`: start the backend (port 8000) and the dashboard (http://localhost:5173)
- `uv run -m agent`: work every waiting claim in queue order (the backend must be running)
- `uv run -m agent CLM-1001`: work one claim
- `uv run -m backend.seed`: rebuild `undercover.db` from `data/`, putting the queue back to the start
- `npm run check`: every check, including the end-to-end tests

The agent uses `openai/gpt-6-luna` with low reasoning effort, or the model in `MODEL_NAME`, such as `openrouter/free`. The database is `undercover.db` at the repo root, or the path in `DATABASE_PATH`. The backend creates it on startup if it's missing.

## Not built

As the spec says: the claims manual, sign-in, real payments and messages to customers. The agent hasn't been scored against `data/evals/` yet.
