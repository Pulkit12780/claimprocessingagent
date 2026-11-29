"""The UnderCover Agent."""

import json
import os
from collections.abc import Iterator
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or GPT-6 Luna by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def call(client: httpx.Client, method: str, path: str, body: Any = None) -> str:
    """Call the backend and return its reply, or the error, as text for the model."""
    response = client.request(method, path, json=body)
    if response.is_success:
        return response.text
    return f"Error {response.status_code}: {response.text}"


def tools(client: httpx.Client, claim_id: str, thread_id: str) -> list[BaseTool]:
    """Return the agent's tools, bound to the one claim it is working."""

    @tool
    def get_claim() -> str:
        """Get the claim: the story, the items claimed and the documents."""
        return call(client, "GET", f"/api/claims/{claim_id}")

    @tool
    def get_policy(policy_id: str) -> str:
        """Get a policy with its plan's limits, its add-ons and the trip."""
        return call(client, "GET", f"/api/policies/{policy_id}")

    @tool
    def get_claim_history(customer_id: str) -> str:
        """Get a customer's earlier claims."""
        return call(client, "GET", f"/api/customers/{customer_id}/claim-history")

    @tool
    def get_policy_wording() -> str:
        """Get the policy wording, the contract that decisions must follow."""
        return call(client, "GET", "/api/policy-wording")

    @tool
    def decide_claim(
        decision: Literal["approve", "decline", "refer"],
        payout: float,
        reason: str,
        policy_section: str,
    ) -> str:
        """Record the decision. The payout is 0 unless the claim is approved."""
        body = {
            "thread_id": thread_id,
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        }
        return call(client, "POST", f"/api/claims/{claim_id}/decision", body)

    @tool
    def pay_claim(amount: float) -> str:
        """Pay the approved payout on the claim."""
        return call(
            client, "POST", f"/api/claims/{claim_id}/payments", {"amount": amount}
        )

    return [
        get_claim,
        get_policy,
        get_claim_history,
        get_policy_wording,
        decide_claim,
        pay_claim,
    ]


def steps(message: BaseMessage) -> list[tuple[str, str]]:
    """Turn one message into the steps the dashboard shows."""
    if isinstance(message, ToolMessage):
        return [("tool_result", f"{message.name}: {message.text}")]
    if isinstance(message, AIMessage) and message.tool_calls:
        return [
            ("tool_call", f"{c['name']} {json.dumps(c['args'])}")
            for c in message.tool_calls
        ]
    return [("message", message.text)]


def messages(stream: Iterator[dict[str, Any]]) -> Iterator[BaseMessage]:
    """Yield each new message from the agent's stream of updates."""
    for update in stream:
        for value in update.values():
            yield from value["messages"]


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    with backend() as client:
        instructions = client.get("/api/instructions")
        instructions.raise_for_status()
        client.post(f"/api/claims/{claim_id}/start").raise_for_status()
        agent = create_agent(
            llm or model(),
            tools=tools(client, claim_id, thread_id),
            system_prompt=instructions.json()["instructions"],
        )
        stream = agent.stream(
            {"messages": [{"role": "user", "content": f"Work claim {claim_id}."}]},
            config={"configurable": {"thread_id": thread_id}},
            stream_mode="updates",
        )
        reply = ""
        for message in messages(stream):
            for kind, content in steps(message):
                step = {"thread_id": thread_id, "kind": kind, "content": content}
                client.post(
                    f"/api/claims/{claim_id}/steps", json=step
                ).raise_for_status()
                if kind == "message":
                    reply = content
        return reply
