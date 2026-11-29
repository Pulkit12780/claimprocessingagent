"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException

from backend import db

INSTRUCTIONS = Path(__file__).parent / "instructions.md"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.ensure()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def database() -> Iterator[sqlite3.Connection]:
    with db.connect() as connection:
        yield connection


Db = Annotated[sqlite3.Connection, Depends(database)]


def find(connection: sqlite3.Connection, sql: str, key: str, what: str) -> sqlite3.Row:
    row = connection.execute(sql, (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"{what} {key} not found")
    return row


def setting(connection: sqlite3.Connection, key: str) -> Any:
    return json.loads(
        find(connection, "SELECT data FROM settings WHERE key = ?", key, "Setting")[
            "data"
        ]
    )


def claim_view(connection: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    row = find(
        connection,
        "SELECT claims.status, claims.data, customers.name FROM claims "
        "JOIN customers USING (customer_id) WHERE claim_id = ?",
        claim_id,
        "Claim",
    )
    decision = connection.execute(
        "SELECT decision, payout, reason, policy_section, thread_id, decided_at "
        "FROM decisions WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    payment = connection.execute(
        "SELECT amount, paid_at FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    sign_off = connection.execute(
        "SELECT handler_id, handlers.name, signed_at FROM sign_offs "
        "JOIN handlers USING (handler_id) WHERE claim_id = ?",
        (claim_id,),
    ).fetchone()
    return {
        **json.loads(row["data"]),
        "customer_name": row["name"],
        "status": row["status"],
        "decision": dict(decision) if decision else None,
        "payment": dict(payment) if payment else None,
        "sign_off": dict(sign_off) if sign_off else None,
    }


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims(connection: Db) -> list[dict[str, Any]]:
    """List the claims queue in order, with each claim's state and decision."""
    rows = connection.execute(
        "SELECT claims.claim_id, claims.status, claims.data, customers.name, "
        "decisions.decision, decisions.payout, payments.amount AS paid "
        "FROM claims JOIN customers USING (customer_id) "
        "LEFT JOIN decisions USING (claim_id) LEFT JOIN payments USING (claim_id) "
        "ORDER BY claims.position"
    ).fetchall()
    claims = []
    for row in rows:
        data = json.loads(row["data"])
        claims.append(
            {
                "claim_id": row["claim_id"],
                "customer_name": row["name"],
                "claim_type": data["claim_type"],
                "summary": data["summary"],
                "submitted_on": data["submitted_on"],
                "amount_claimed": data["amount_claimed"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": row["payout"],
                "paid": row["paid"] is not None,
            }
        )
    return claims


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str, connection: Db) -> dict[str, Any]:
    """Get one claim in full, with its decision, payment and sign-off."""
    return claim_view(connection, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, connection: Db) -> dict[str, Any]:
    """Get a policy with its plan's limits and its add-ons."""
    row = find(
        connection, "SELECT data FROM policies WHERE policy_id = ?", policy_id, "Policy"
    )
    policy = json.loads(row["data"])
    plans = setting(connection, "plans")
    return {
        **policy,
        "plan_details": next(p for p in plans["plans"] if p["plan"] == policy["plan"]),
        "add_on_details": [
            a for a in plans["add_ons"] if a["add_on"] in policy["add_ons"]
        ],
        "deductible_applies_to": plans["deductible_applies_to"],
    }


@app.get("/api/customers/{customer_id}/claim-history", operation_id="get_claim_history")
def get_claim_history(customer_id: str, connection: Db) -> dict[str, Any]:
    """Get a customer's name and earlier claims, without contact details."""
    row = find(
        connection,
        "SELECT data FROM customers WHERE customer_id = ?",
        customer_id,
        "Customer",
    )
    customer = json.loads(row["data"])
    return {
        "customer_id": customer["customer_id"],
        "name": customer["name"],
        "customer_since": customer["customer_since"],
        "previous_claims": customer["previous_claims"],
    }


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Get the policy wording, the contract with the customer."""
    return {"wording": (db.DATA / "policy_wording.md").read_text(encoding="utf-8")}


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the UnderCover Agent's instructions."""
    return {"instructions": INSTRUCTIONS.read_text(encoding="utf-8")}


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers(connection: Db) -> list[dict[str, Any]]:
    """List the claims handlers."""
    rows = connection.execute(
        "SELECT data FROM handlers ORDER BY handler_id"
    ).fetchall()
    return [json.loads(row["data"]) for row in rows]
