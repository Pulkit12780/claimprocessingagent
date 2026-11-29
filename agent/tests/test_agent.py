from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import __main__ as cli
from agent import main
from backend.main import app


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    def bind_tools(self, tools, **kwargs):
        return self


def tool_call(name: str, args: dict | None = None) -> AIMessage:
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args or {}, "id": name}]
    )


def decision(payout: float) -> AIMessage:
    return tool_call(
        "decide_claim",
        {
            "decision": "approve",
            "payout": payout,
            "reason": "Covered delay. Receipts attached.",
            "policy_section": "Section 3, Trip Delay",
        },
    )


def stub(*replies: AIMessage) -> StubModel:
    return StubModel(messages=iter(replies))


def use_test_backend(monkeypatch):
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(cli, "backend", lambda: TestClient(app))


def get(path: str):
    return TestClient(app).get(path).json()


def test_run_decides_and_pays(monkeypatch):
    use_test_backend(monkeypatch)
    llm = stub(
        tool_call("get_claim"),
        tool_call("get_policy", {"policy_id": "POL-2001"}),
        tool_call("get_claim_history", {"customer_id": "CUS-3001"}),
        tool_call("get_policy_wording"),
        decision(420.0),
        tool_call("pay_claim", {"amount": 420.0}),
        AIMessage(content="Approved, $420.00."),
    )
    assert main.run("CLM-1001", "thread-1", llm) == "Approved, $420.00."
    claim = get("/api/claims/CLM-1001")
    assert claim["status"] == "decided"
    assert claim["decision"]["thread_id"] == "thread-1"
    assert claim["payment"]["amount"] == 420.0
    steps = get("/api/claims/CLM-1001/steps")
    kinds = [s["kind"] for s in steps]
    assert kinds == ["tool_call", "tool_result"] * 6 + ["message"]
    assert steps[2]["content"] == 'get_policy {"policy_id": "POL-2001"}'
    assert steps[3]["content"].startswith('get_policy: {"policy_id":"POL-2001"')
    assert steps[-1]["content"] == "Approved, $420.00."


def test_payment_over_limit_is_held(monkeypatch):
    use_test_backend(monkeypatch)
    llm = stub(
        decision(1250.0),
        tool_call("pay_claim", {"amount": 1250.0}),
        AIMessage(content="Approved, $1,250.00, waiting for sign-off."),
    )
    main.run("CLM-1001", "thread-1", llm)
    claim = get("/api/claims/CLM-1001")
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None
    result = get("/api/claims/CLM-1001/steps")[3]["content"]
    assert result.startswith("pay_claim: Error 403")
    assert "sign-off" in result


def test_run_uses_instructions_from_the_api(monkeypatch):
    use_test_backend(monkeypatch)
    seen = {}
    real_create_agent = main.create_agent

    def fake_create_agent(llm, tools, system_prompt):
        seen["prompt"] = system_prompt
        return real_create_agent(llm, tools=tools, system_prompt=system_prompt)

    monkeypatch.setattr(main, "create_agent", fake_create_agent)
    main.run("CLM-1001", "thread-1", stub(AIMessage(content="Done.")))
    assert seen["prompt"] == get("/api/instructions")["instructions"]


def test_cli_works_waiting_claims_in_order(monkeypatch, capsys):
    use_test_backend(monkeypatch)
    worked = []
    monkeypatch.setattr(
        cli, "run", lambda claim_id, thread_id: worked.append(claim_id) or "done"
    )
    TestClient(app).post("/api/claims/CLM-1002/start")
    cli.main([])
    assert worked == [f"CLM-{n}" for n in range(1001, 1026) if n != 1002]
    assert "CLM-1001: done" in capsys.readouterr().out


def test_cli_works_one_claim(monkeypatch, capsys):
    use_test_backend(monkeypatch)
    worked = []
    monkeypatch.setattr(
        cli, "run", lambda claim_id, thread_id: worked.append(thread_id) or "done"
    )
    cli.main(["CLM-1003", "CLM-9999"])
    assert len(worked) == 1
    assert worked[0].startswith("CLM-1003-")
    assert "CLM-9999: skipped, not found" in capsys.readouterr().out


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert main.model().model_name == "openai/gpt-6-luna"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert main.model().model_name == "openrouter/free"
