import { useEffect, useState } from "react";
import { NewsSummaryResponse } from "../api";

interface Props {
  fetcher: () => Promise<NewsSummaryResponse>;
  refreshKey: string;
}

export default function AiSummary({ fetcher, refreshKey }: Props) {
  const [result, setResult] = useState<NewsSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetcher()
      .then(setResult)
      .catch((err) =>
        setResult({ available: false, summary: null, error: err instanceof Error ? err.message : "Failed to load" })
      )
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshKey]);

  if (loading) {
    return (
      <div className="card ai-summary-card">
        <div className="ai-summary-header">
          <span className="ai-badge">AI SUMMARY</span>
          <span className="hint">Summarizing...</span>
        </div>
      </div>
    );
  }

  if (!result) return null;

  // Feature just isn't configured (no ANTHROPIC_API_KEY) -- fail quiet
  // rather than showing an error card to every viewer of a family app that
  // may never turn this on.
  if (!result.available && !result.error) return null;

  if (!result.available) {
    return (
      <div className="card ai-summary-card">
        <div className="ai-summary-header">
          <span className="ai-badge">AI SUMMARY</span>
        </div>
        <p className="hint">Unavailable right now: {result.error}</p>
      </div>
    );
  }

  return (
    <div className="card ai-summary-card">
      <div className="ai-summary-header">
        <span className="ai-badge">AI SUMMARY</span>
      </div>
      <div className="ai-summary-text">{result.summary}</div>
    </div>
  );
}
