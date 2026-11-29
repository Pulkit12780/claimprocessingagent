import { useState } from "react";
import { postJson, useApi } from "./api";
import type { Handler } from "./types";

export function SignOff({
  claimId,
  onSignedOff,
}: Readonly<{ claimId: string; onSignedOff: () => void }>) {
  const { data: handlers } = useApi<Handler[]>("/api/handlers");
  const [handlerId, setHandlerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  if (!handlers) return null;

  const signOff = () => {
    setBusy(true);
    setFailed(false);
    postJson(`/api/claims/${claimId}/sign-off`, {
      handler_id: handlerId,
    }).then(onSignedOff, () => {
      setFailed(true);
      setBusy(false);
    });
  };

  return (
    <div className="sign-off">
      <label>
        Handler{" "}
        <select
          value={handlerId}
          onChange={(e) => {
            setHandlerId(e.target.value);
          }}
        >
          <option value="">Choose a handler</option>
          {handlers.map((h) => (
            <option key={h.handler_id} value={h.handler_id}>
              {h.name}
            </option>
          ))}
        </select>
      </label>
      <button type="button" disabled={!handlerId || busy} onClick={signOff}>
        Sign off payment
      </button>
      {failed && <p role="alert">The sign-off did not go through.</p>}
    </div>
  );
}
