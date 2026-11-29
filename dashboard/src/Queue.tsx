import { useApi } from "./api";
import {
  DECISION_LABELS,
  STATUSES,
  STATUS_LABELS,
  label,
  money,
  date,
} from "./format";
import { StatusChip } from "./StatusChip";
import type { ClaimSummary } from "./types";

export function Queue({ refreshMs }: Readonly<{ refreshMs: number }>) {
  const { data: claims, error } = useApi<ClaimSummary[]>(
    "/api/claims",
    refreshMs,
  );
  if (error) return <p role="alert">The queue could not be loaded.</p>;
  if (!claims) return <p>Loading the queue</p>;

  return (
    <>
      <h1>Claims queue</h1>
      <ul className="counts" aria-label="Claims by state">
        {STATUSES.map((status) => (
          <li key={status} className={`count count-${status}`}>
            <span className="count-number">
              {claims.filter((c) => c.status === status).length}
            </span>
            <span>{STATUS_LABELS[status]}</span>
          </li>
        ))}
      </ul>
      <section className="panel table-wrap">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Submitted</th>
              <th className="number">Claimed</th>
              <th>State</th>
              <th>Decision</th>
              <th className="number">Payout</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{label(claim.claim_type)}</td>
                <td>{date(claim.submitted_on)}</td>
                <td className="number mono">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusChip status={claim.status} />
                </td>
                <td>{claim.decision ? DECISION_LABELS[claim.decision] : ""}</td>
                <td className="number mono">
                  {claim.payout === null ? "" : money(claim.payout)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
