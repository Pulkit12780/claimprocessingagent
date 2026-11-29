import pytest
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

REASON = "The delay was covered. The receipts support the costs."


def decide(claim_id: str, decision: str, payout: float):
    return client.post(
        f"/api/claims/{claim_id}/decision",
        json={
            "thread_id": "t1",
            "decision": decision,
            "payout": payout,
            "reason": REASON,
            "policy_section": "Section 3, Trip Delay",
        },
    )


def pay(claim_id: str, amount: float):
    return client.post(f"/api/claims/{claim_id}/payments", json={"amount": amount})


def approve(claim_id: str, payout: float):
    client.post(f"/api/claims/{claim_id}/start")
    assert decide(claim_id, "approve", payout).status_code == 200


def status(claim_id: str) -> str:
    return client.get(f"/api/claims/{claim_id}").json()["status"]


def step(claim_id: str, content: str):
    return client.post(
        f"/api/claims/{claim_id}/steps",
        json={"thread_id": "t1", "kind": "tool_call", "content": content},
    )


def test_start_moves_waiting_to_in_progress():
    response = client.post("/api/claims/CLM-1001/start")
    assert response.json()["status"] == "in_progress"


def test_start_refused_after_a_decision():
    approve("CLM-1001", 420.0)
    assert client.post("/api/claims/CLM-1001/start").status_code == 409
    approve("CLM-1002", 1250.0)
    assert client.post("/api/claims/CLM-1002/start").status_code == 409


def test_steps_in_order_and_cleared_on_restart():
    client.post("/api/claims/CLM-1001/start")
    step("CLM-1001", "first")
    step("CLM-1001", "second")
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert [s["content"] for s in steps] == ["first", "second"]
    client.post("/api/claims/CLM-1001/start")
    assert client.get("/api/claims/CLM-1001/steps").json() == []


def test_steps_on_unknown_claim():
    assert step("CLM-9999", "x").status_code == 404
    assert client.get("/api/claims/CLM-9999/steps").status_code == 404


def test_approve_under_limit_is_decided():
    approve("CLM-1001", 420.0)
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "decided"
    assert claim["decision"]["payout"] == 420.0
    assert claim["decision"]["policy_section"] == "Section 3, Trip Delay"


def test_decide_refused_unless_in_progress():
    assert decide("CLM-1001", "decline", 0).status_code == 409
    approve("CLM-1002", 100.0)
    assert decide("CLM-1002", "decline", 0).status_code == 409


@pytest.mark.parametrize(
    ("decision", "payout"),
    [("maybe", 0), ("approve", -1), ("decline", 10), ("refer", 5)],
)
def test_invalid_decisions(decision, payout):
    client.post("/api/claims/CLM-1001/start")
    assert decide("CLM-1001", decision, payout).status_code == 422
    assert status("CLM-1001") == "in_progress"


def test_decline_and_refer_are_decided():
    client.post("/api/claims/CLM-1001/start")
    decide("CLM-1001", "decline", 0)
    client.post("/api/claims/CLM-1002/start")
    decide("CLM-1002", "refer", 0)
    assert status("CLM-1001") == status("CLM-1002") == "decided"


def test_approve_over_limit_waits_for_sign_off():
    approve("CLM-1001", 1250.0)
    assert status("CLM-1001") == "awaiting_sign_off"


def test_pay_once():
    approve("CLM-1001", 420.0)
    response = pay("CLM-1001", 420.0)
    assert response.status_code == 200
    assert response.json()["payment"]["amount"] == 420.0
    assert pay("CLM-1001", 420.0).status_code == 409


def test_pay_wrong_amount():
    approve("CLM-1001", 420.0)
    assert pay("CLM-1001", 500.0).status_code == 409
    assert client.get("/api/claims/CLM-1001").json()["payment"] is None


def test_pay_refused_unless_approved():
    assert pay("CLM-1001", 10.0).status_code == 409
    client.post("/api/claims/CLM-1002/start")
    decide("CLM-1002", "decline", 0)
    assert pay("CLM-1002", 10.0).status_code == 409
    client.post("/api/claims/CLM-1003/start")
    decide("CLM-1003", "refer", 0)
    assert pay("CLM-1003", 10.0).status_code == 409


def test_pay_over_limit_blocked_until_sign_off():
    approve("CLM-1001", 1250.0)
    response = pay("CLM-1001", 1250.0)
    assert response.status_code == 403
    assert "sign-off" in response.json()["detail"]
    assert client.get("/api/claims/CLM-1001").json()["payment"] is None
    signed = client.post("/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-01"})
    claim = signed.json()
    assert claim["status"] == "decided"
    assert claim["payment"]["amount"] == 1250.0
    assert claim["sign_off"]["name"] == "Dana Whitfield"
    assert pay("CLM-1001", 1250.0).status_code == 409


def test_sign_off_refused_unless_awaiting():
    approve("CLM-1001", 420.0)
    response = client.post(
        "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-01"}
    )
    assert response.status_code == 409


def test_sign_off_unknown_handler():
    approve("CLM-1001", 1250.0)
    response = client.post(
        "/api/claims/CLM-1001/sign-off", json={"handler_id": "HND-99"}
    )
    assert response.status_code == 404


def test_limit_is_inclusive():
    approve("CLM-1001", 1000.0)
    assert pay("CLM-1001", 1000.0).status_code == 200
    approve("CLM-1002", 1000.01)
    assert status("CLM-1002") == "awaiting_sign_off"
    assert pay("CLM-1002", 1000.01).status_code == 403


def test_queue_shows_decision_and_payment():
    approve("CLM-1001", 420.0)
    pay("CLM-1001", 420.0)
    first = client.get("/api/claims").json()[0]
    assert first["decision"] == "approve"
    assert first["payout"] == 420.0
    assert first["paid"] is True
