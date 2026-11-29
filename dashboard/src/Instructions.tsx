import { useApi } from "./api";

export function Instructions() {
  const { data } = useApi<{ instructions: string }>("/api/instructions");
  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        The instructions the UnderCover Agent works from. Read only.
      </p>
      <section className="panel">
        {data ? (
          <pre className="instructions">{data.instructions}</pre>
        ) : (
          <p>Loading the instructions</p>
        )}
      </section>
    </>
  );
}
