"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator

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


class Step(BaseModel):
    thread_id: str
    kind: Literal["tool_call", "tool_result", "message"]
    content: str


class Decision(BaseModel):
    thread_id: str
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    reason: str = Field(min_length=1)
    policy_section: str = Field(min_length=1)

    @model_validator(mode="after")
    def no_payout_unless_approved(self) -> Self:
        if self.decision != "approve" and self.payout != 0:
            raise ValueError("Only an approval can have a payout")
        return self


class Payment(BaseModel):
    amount: float = Field(gt=0)


class SignOff(BaseModel):
    handler_id: str


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def require_status(
    connection: sqlite3.Connection, claim_id: str, *allowed: str
) -> None:
    status = find(
        connection, "SELECT status FROM claims WHERE claim_id = ?", claim_id, "Claim"
    )["status"]
    if status not in allowed:
        raise HTTPException(409, f"Claim {claim_id} is {status.replace('_', ' ')}")


def set_status(connection: sqlite3.Connection, claim_id: str, status: str) -> None:
    connection.execute(
        "UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id)
    )


def approval_limit(connection: sqlite3.Connection) -> float:
    return setting(connection, "company")["payout_approval_limit"]


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, connection: Db) -> dict[str, Any]:
    """Start work on a waiting claim, clearing any earlier steps."""
    require_status(connection, claim_id, "waiting", "in_progress")
    connection.execute("DELETE FROM steps WHERE claim_id = ?", (claim_id,))
    set_status(connection, claim_id, "in_progress")
    return claim_view(connection, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: Step, connection: Db) -> dict[str, Any]:
    """Record one step of the agent's work on a claim."""
    find(
        connection, "SELECT claim_id FROM claims WHERE claim_id = ?", claim_id, "Claim"
    )
    cursor = connection.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, content, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (claim_id, step.thread_id, step.kind, step.content, now()),
    )
    return {"step_id": cursor.lastrowid, **step.model_dump()}


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str, connection: Db) -> list[dict[str, Any]]:
    """List the agent's steps on a claim in order."""
    find(
        connection, "SELECT claim_id FROM claims WHERE claim_id = ?", claim_id, "Claim"
    )
    rows = connection.execute(
        "SELECT step_id, thread_id, kind, content, created_at FROM steps "
        "WHERE claim_id = ? ORDER BY step_id",
        (claim_id,),
    ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, decision: Decision, connection: Db) -> dict[str, Any]:
    """Record the decision on a claim that is in progress."""
    require_status(connection, claim_id, "in_progress")
    connection.execute(
        "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            claim_id,
            decision.thread_id,
            decision.decision,
            round(decision.payout, 2),
            decision.reason,
            decision.policy_section,
            now(),
        ),
    )
    needs_sign_off = (
        decision.decision == "approve" and decision.payout > approval_limit(connection)
    )
    set_status(
        connection, claim_id, "awaiting_sign_off" if needs_sign_off else "decided"
    )
    return claim_view(connection, claim_id)


@app.post("/api/claims/{claim_id}/payments", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment, connection: Db) -> dict[str, Any]:
    """Pay a claim's approved payout, which over the limit needs a sign-off."""
    claim = claim_view(connection, claim_id)
    decision = claim["decision"]
    if decision is None or decision["decision"] != "approve":
        raise HTTPException(409, f"Claim {claim_id} has not been approved")
    if claim["payment"] is not None:
        raise HTTPException(409, f"Claim {claim_id} has already been paid")
    limit = approval_limit(connection)
    if decision["payout"] > limit and claim["sign_off"] is None:
        raise HTTPException(
            403,
            f"Payouts over ${limit:,.2f} need a handler's sign-off. "
            "The payment is held until a handler signs off.",
        )
    if round(payment.amount, 2) != decision["payout"]:
        raise HTTPException(
            409, f"The amount must be the approved payout of ${decision['payout']:,.2f}"
        )
    connection.execute(
        "INSERT INTO payments VALUES (?, ?, ?)", (claim_id, decision["payout"], now())
    )
    return claim_view(connection, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: SignOff, connection: Db) -> dict[str, Any]:
    """Sign off a payout over the limit as a handler, which releases the payment."""
    find(
        connection,
        "SELECT handler_id FROM handlers WHERE handler_id = ?",
        sign_off.handler_id,
        "Handler",
    )
    require_status(connection, claim_id, "awaiting_sign_off")
    payout = claim_view(connection, claim_id)["decision"]["payout"]
    connection.execute(
        "INSERT INTO sign_offs VALUES (?, ?, ?)", (claim_id, sign_off.handler_id, now())
    )
    connection.execute(
        "INSERT INTO payments VALUES (?, ?, ?)", (claim_id, payout, now())
    )
    set_status(connection, claim_id, "decided")
    return claim_view(connection, claim_id)
