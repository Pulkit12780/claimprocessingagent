import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from backend import db, seed
from backend.main import INSTRUCTIONS, app

client = TestClient(app)


def test_seed_counts(capsys):
    seed.main()
    output = capsys.readouterr().out
    for line in ("claims: 25", "policies: 50", "customers: 49", "handlers: 3"):
        assert line in output


def test_startup_seeds_a_missing_database():
    db.path().unlink()
    with TestClient(app) as started:
        assert len(started.get("/api/claims").json()) == 25
    assert db.path().exists()


def test_queue_in_order_and_waiting():
    claims = client.get("/api/claims").json()
    assert [c["claim_id"] for c in claims] == [f"CLM-{n}" for n in range(1001, 1026)]
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0]["customer_name"] == "Maya Patel"
    assert claims[0]["paid"] is False


def test_get_claim():
    claim = client.get("/api/claims/CLM-1001").json()
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["amount_claimed"] == 420.0
    assert claim["story"].startswith("My flight home from Rome")
    assert claim["decision"] is None
    assert claim["payment"] is None
    assert claim["sign_off"] is None


def test_get_policy_with_plan():
    policy = client.get("/api/policies/POL-2001").json()
    assert policy["plan"] == "premium"
    assert policy["plan_details"]["trip_delay_max"] == 800.0
    assert policy["plan_details"]["deductible"] == 50.0
    assert policy["deductible_applies_to"] == ["baggage", "emergency_medical"]


def test_get_policy_with_electronics_plus():
    policy = client.get("/api/policies/POL-2009").json()
    add_on = next(
        a for a in policy["add_on_details"] if a["add_on"] == "electronics_plus"
    )
    assert add_on["electronics_per_item_limit"] == 1200.0


def test_claim_history_has_no_contact_details():
    history = client.get("/api/customers/CUS-3001/claim-history").json()
    assert history["name"] == "Maya Patel"
    assert [c["claim_id"] for c in history["previous_claims"]] == ["CLM-0412"]
    for field in ("email", "phone", "address", "date_of_birth"):
        assert field not in history


def test_policy_wording():
    wording = client.get("/api/policy-wording").json()["wording"]
    assert wording.startswith("# UnderCover Travel Insurance: Policy Wording")


def test_instructions():
    instructions = client.get("/api/instructions").json()["instructions"]
    assert instructions == INSTRUCTIONS.read_text(encoding="utf-8")


def test_handlers():
    handlers = client.get("/api/handlers").json()
    assert [h["name"] for h in handlers] == [
        "Dana Whitfield",
        "Marcus Oyelaran",
        "Priya Raman",
    ]


@pytest.mark.parametrize(
    "path",
    [
        "/api/claims/CLM-9999",
        "/api/policies/POL-9999",
        "/api/customers/CUS-9999/claim-history",
    ],
)
def test_unknown_ids(path):
    assert client.get(path).status_code == 404


def test_no_evaluation_or_security_data():
    with db.connect() as connection:
        ids = {row[0] for row in connection.execute("SELECT claim_id FROM claims")}
        text = " ".join(row[0] for row in connection.execute("SELECT data FROM claims"))
    assert ids == {f"CLM-{n}" for n in range(1001, 1026)}
    assert "CLM-1901" not in text


def test_every_route_has_operation_id_and_docstring():
    routes = [r for r in app.routes if isinstance(r, APIRoute)]
    assert routes
    for route in routes:
        assert route.operation_id, route.path
        assert route.endpoint.__doc__, route.path
