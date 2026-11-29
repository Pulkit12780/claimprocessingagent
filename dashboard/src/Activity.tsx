import { useApi } from "./api";
import type { Status, Step } from "./types";

function StepItem({ step }: Readonly<{ step: Step }>) {
  if (step.kind === "tool_result") {
    const [name = "", ...rest] = step.content.split(": ");
    return (
      <li className="step step-result">
        <details>
          <summary>Result from {name}</summary>
          <pre>{rest.join(": ")}</pre>
        </details>
      </li>
    );
  }
  if (step.kind === "tool_call") {
    return (
      <li className="step step-call">
        <span className="step-kind">Calls</span>{" "}
        <code className="mono">{step.content}</code>
      </li>
    );
  }
  return (
    <li className="step step-message">
      <span className="step-kind">Reply</span> {step.content}
    </li>
  );
}

export function Activity({
  claimId,
  status,
}: Readonly<{ claimId: string; status: Status }>) {
  const { data: steps } = useApi<Step[]>(
    `/api/claims/${claimId}/steps`,
    status === "in_progress" ? 2000 : 0,
  );
  if (!steps) return null;
  return (
    <section className="panel">
      <h2>Agent activity</h2>
      {steps.length === 0 ? (
        <p className="muted">The agent has not worked this claim yet.</p>
      ) : (
        <ol className="steps" aria-label="Agent steps">
          {steps.map((step) => (
            <StepItem key={step.step_id} step={step} />
          ))}
        </ol>
      )}
    </section>
  );
}
