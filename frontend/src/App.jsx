import { useCallback, useEffect, useState } from "react";

export default function App() {
  const [health, setHealth] = useState(null);
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);

  const checkBackend = useCallback(async () => {
    setChecking(true);
    setError("");

    try {
      const response = await fetch("/api/health");
      if (!response.ok) {
        throw new Error(`Backend returned HTTP ${response.status}`);
      }

      const body = await response.json();
      setHealth(body);
    } catch (requestError) {
      setHealth(null);
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Could not reach the backend.",
      );
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    checkBackend();
  }, [checkBackend]);

  return (
    <main className="page">
      <section className="status-card" aria-labelledby="page-title">
        <p className="eyebrow">FOOTBALL DATA, MADE CLEAR</p>
        <h1 id="page-title">Football-O-Metry</h1>
        <p className="intro">
          Your football analytics workspace is getting ready.
        </p>

        <div
          className={`service-status ${error ? "is-down" : health ? "is-up" : ""}`}
          role="status"
          aria-live="polite"
        >
          <span className="status-indicator" aria-hidden="true" />
          <div>
            <p className="status-label">Backend API</p>
            <p className="status-value">
              {checking
                ? "Checking connection…"
                : error
                  ? "Unavailable"
                  : health
                    ? `${health.service}: ${health.status}`
                    : "Waiting to check"}
            </p>
            {error && <p className="error-detail">{error}</p>}
          </div>
        </div>

        <button
          className="check-button"
          type="button"
          onClick={checkBackend}
          disabled={checking}
        >
          {checking ? "Checking…" : "Check backend"}
        </button>
      </section>
    </main>
  );
}
