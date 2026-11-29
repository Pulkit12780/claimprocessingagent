import { useEffect, useState } from "react";
import { useHash } from "./api";
import { ClaimPage } from "./ClaimPage";
import { Queue } from "./Queue";

function Health() {
  const [status, setStatus] = useState("checking");

  useEffect(() => {
    void fetch("/api/health")
      .then((response) => (response.ok ? "up" : "down"))
      .catch(() => "down")
      .then(setStatus);
  }, []);

  return <p className="health">Backend: {status}</p>;
}

function Page({ hash }: Readonly<{ hash: string }>) {
  const claim = /^#\/claims\/([\w-]+)$/.exec(hash);
  if (claim?.[1]) return <ClaimPage claimId={claim[1]} />;
  return <Queue refreshMs={0} />;
}

export function App() {
  const hash = useHash();
  return (
    <div className="app">
      <header className="top">
        <a className="brand" href="#/">
          UnderCover
        </a>
        <nav aria-label="Main">
          <a href="#/">Queue</a>
        </nav>
        <Health />
      </header>
      <main>
        <Page hash={hash} />
      </main>
    </div>
  );
}
