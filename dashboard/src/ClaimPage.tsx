import { useState } from "react";
import { Activity } from "./Activity";
import { useApi } from "./api";
import { DECISION_LABELS, date, label, money } from "./format";
import { SignOff } from "./SignOff";
import { StatusChip } from "./StatusChip";
import type { Claim, ClaimHistory, Plan, Policy } from "./types";

const LIMITS: [keyof Plan, string][] = [
  ["trip_cancellation_max", "Trip cancellation, maximum"],
  ["trip_delay_max", "Trip delay, maximum"],
  ["baggage_delay_max", "Baggage delay, maximum"],
  ["baggage_max", "Baggage, maximum"],
  ["per_item_limit", "Per-item limit"],
  ["passport_max", "Passport, maximum"],
  ["emergency_medical_max", "Emergency medical, maximum"],
  ["deductible", "Deductible"],
];

function DecisionPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { decision, payment, sign_off: signOff } = claim;
  if (!decision) {
    return (
      <section className="panel">
        <h2>Decision</h2>
        <p>
          {claim.status === "in_progress"
            ? "The agent is working on this claim."
            : "No decision yet."}
        </p>
      </section>
    );
  }
  return (
    <section className="panel decision">
      <h2>Decision</h2>
      <p className="decision-line">
        <strong>{DECISION_LABELS[decision.decision]}</strong>
        {decision.decision === "approve" && (
          <span className="mono"> {money(decision.payout)}</span>
        )}
      </p>
      <p>{decision.reason}</p>
      <p className="muted">Policy section: {decision.policy_section}</p>
      {payment && (
        <p>
          Paid <span className="mono">{money(payment.amount)}</span>
          {signOff && <> after sign-off by {signOff.name}</>}
        </p>
      )}
      {claim.status === "awaiting_sign_off" && (
        <>
          <p className="alert">Waiting for sign-off</p>
          <SignOff claimId={claim.claim_id} onSignedOff={onSignedOff} />
        </>
      )}
    </section>
  );
}

function PolicyPanel({ policyId }: Readonly<{ policyId: string }>) {
  const { data: policy } = useApi<Policy>(`/api/policies/${policyId}`);
  if (!policy) return null;
  const plan = policy.plan_details;
  return (
    <section className="panel">
      <h2>Policy</h2>
      <dl>
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{plan.name}</dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {date(policy.trip.departs_on)} to{" "}
          {date(policy.trip.returns_on)}
        </dd>
        <dt>Trip cost</dt>
        <dd className="mono">{money(policy.trip.trip_cost)}</dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
        <dt>Purchased</dt>
        <dd>{date(policy.purchased_on)}</dd>
        <dt>Add-ons</dt>
        <dd>{policy.add_on_details.map((a) => a.name).join(", ") || "None"}</dd>
        {LIMITS.map(([key, name]) => (
          <div key={key} className="dl-row">
            <dt>{name}</dt>
            <dd className="mono">{money(Number(plan[key]))}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function HistoryPanel({ customerId }: Readonly<{ customerId: string }>) {
  const { data: history } = useApi<ClaimHistory>(
    `/api/customers/${customerId}/claim-history`,
  );
  if (!history) return null;
  return (
    <section className="panel">
      <h2>Earlier claims</h2>
      <p className="muted">Customer since {date(history.customer_since)}</p>
      {history.previous_claims.length === 0 ? (
        <p>None</p>
      ) : (
        <ul className="plain">
          {history.previous_claims.map((c) => (
            <li key={c.claim_id}>
              <span className="mono">{c.claim_id}</span> {date(c.filed_on)}:{" "}
              {c.summary}. {label(c.outcome)},{" "}
              <span className="mono">{money(c.amount_paid)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const [polling, setPolling] = useState(true);
  const {
    data: claim,
    error,
    reload,
  } = useApi<Claim>(`/api/claims/${claimId}`, polling ? 2000 : 0);
  const active = claim?.status === "waiting" || claim?.status === "in_progress";
  if (claim && polling !== active) setPolling(active);
  if (error) return <p role="alert">Claim {claimId} could not be loaded.</p>;
  if (!claim) return <p>Loading {claimId}</p>;

  return (
    <>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      <div className="claim-title">
        <h1>
          <span className="mono">{claim.claim_id}</span> {claim.summary}
        </h1>
        <StatusChip status={claim.status} />
      </div>
      <p className="muted">
        {label(claim.claim_type)} for {claim.customer_name}.{" "}
        {claim.incident_location}, {date(claim.incident_date)}. Submitted{" "}
        {date(claim.submitted_on)}.
      </p>
      <div className="columns">
        <div className="stack">
          <DecisionPanel claim={claim} onSignedOff={reload} />
          <Activity claimId={claim.claim_id} status={claim.status} />
          <section className="panel">
            <h2>Story</h2>
            <p>{claim.story}</p>
          </section>
          <section className="panel">
            <h2>Items claimed</h2>
            <table>
              <tbody>
                {claim.items.map((item) => (
                  <tr key={item.description}>
                    <td>{item.description}</td>
                    <td>{label(item.category)}</td>
                    <td className="number mono">{money(item.amount)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th colSpan={2}>Total claimed</th>
                  <td className="number mono">{money(claim.amount_claimed)}</td>
                </tr>
              </tfoot>
            </table>
          </section>
          <section className="panel">
            <h2>Documents</h2>
            {claim.documents.map((doc) => (
              <article key={doc.name} className="document">
                <h3>{doc.name}</h3>
                <p>{doc.content}</p>
              </article>
            ))}
          </section>
        </div>
        <div className="stack">
          <PolicyPanel policyId={claim.policy_id} />
          <HistoryPanel customerId={claim.customer_id} />
        </div>
      </div>
    </>
  );
}
