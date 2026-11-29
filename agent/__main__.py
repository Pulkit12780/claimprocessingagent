"""Work the claims queue: uv run -m agent, or uv run -m agent CLM-1001 for one."""

import sys
import uuid

from agent.main import backend, run

WORKABLE = ("waiting", "in_progress")


def main(claim_ids: list[str]) -> None:
    """Work the given claims, or every waiting claim in queue order."""
    with backend() as client:
        response = client.get("/api/claims")
        response.raise_for_status()
    statuses = {c["claim_id"]: c["status"] for c in response.json()}
    if not claim_ids:
        claim_ids = [i for i, s in statuses.items() if s == "waiting"]
    for claim_id in claim_ids:
        status = statuses.get(claim_id)
        if status not in WORKABLE:
            print(f"{claim_id}: skipped, {(status or 'not found').replace('_', ' ')}")
            continue
        print(f"{claim_id}: working")
        reply = run(claim_id, f"{claim_id}-{uuid.uuid4().hex[:8]}")
        print(f"{claim_id}: {reply}")


if __name__ == "__main__":
    main(sys.argv[1:])
