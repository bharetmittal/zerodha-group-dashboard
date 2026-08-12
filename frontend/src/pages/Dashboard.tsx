import { useEffect, useState } from "react";
import { api, DashboardSummary, MFHoldingsResponse, PortfolioValuePoint, SectorRow } from "../api";
import PortfolioValueChart from "../components/PortfolioValueChart";
import { usePrivacy } from "../privacy";

function pnlClass(n: number) {
  return n >= 0 ? "positive" : "negative";
}

export default function Dashboard() {
  const { inr } = usePrivacy();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [mfHoldings, setMfHoldings] = useState<MFHoldingsResponse | null>(null);
  const [sectors, setSectors] = useState<SectorRow[]>([]);
  const [history, setHistory] = useState<PortfolioValuePoint[]>([]);
  const [refreshing, setRefreshing] = useState(false);

  const load = () => {
    api.summary().then(setSummary);
    api.mfHoldings().then(setMfHoldings);
    api.sectors().then(setSectors);
    api.history().then(setHistory);
  };

  useEffect(() => {
    load();
  }, []);

  const refreshNow = async () => {
    setRefreshing(true);
    try {
      await api.refreshNow();
      load();
    } finally {
      setRefreshing(false);
    }
  };

  if (!summary) return <div>Loading...</div>;

  const gt = summary.grand_total;

  return (
    <div>
      <div className="dashboard-header">
        <h2>Dashboard</h2>
        <button onClick={refreshNow} disabled={refreshing}>
          {refreshing ? "Refreshing..." : "Refresh now"}
        </button>
      </div>

      <h3>Stocks</h3>
      <div className="stat-row">
        <div className="stat-card">
          <div className="stat-label">Current value</div>
          <div className="stat-value">₹{inr(gt.current_value)}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Invested value</div>
          <div className="stat-value">₹{inr(gt.invested_value)}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Overall P&amp;L</div>
          <div className={`stat-value ${pnlClass(gt.pnl)}`}>₹{inr(gt.pnl)}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Cash available</div>
          <div className="stat-value">₹{inr(gt.cash_available)}</div>
        </div>
      </div>

      <h3>Mutual Funds</h3>
      {mfHoldings ? (
        <div className="stat-row">
          <div className="stat-card">
            <div className="stat-label">Current value</div>
            <div className="stat-value">₹{inr(mfHoldings.grand_total.current_value)}</div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Invested value</div>
            <div className="stat-value">₹{inr(mfHoldings.grand_total.invested_value)}</div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Overall P&amp;L</div>
            <div className={`stat-value ${pnlClass(mfHoldings.grand_total.pnl)}`}>
              ₹{inr(mfHoldings.grand_total.pnl)}
            </div>
          </div>
        </div>
      ) : (
        <div>Loading...</div>
      )}

      <h3>Portfolio value over time</h3>
      <PortfolioValueChart points={history} />

      <h3>By account</h3>
      <table className="table">
        <thead>
          <tr>
            <th>Account</th>
            <th>Status</th>
            <th>Current value</th>
            <th>Invested value</th>
            <th>P&amp;L</th>
            <th>Cash</th>
          </tr>
        </thead>
        <tbody>
          {summary.accounts.map((a) => (
            <tr key={a.id}>
              <td>{a.nickname}</td>
              <td>
                <span className={`badge ${a.token_status}`}>{a.token_status}</span>
              </td>
              <td>₹{inr(a.current_value)}</td>
              <td>₹{inr(a.invested_value)}</td>
              <td className={pnlClass(a.pnl)}>₹{inr(a.pnl)}</td>
              <td>{a.cash_available != null ? `₹${inr(a.cash_available)}` : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>By sector</h3>
      <table className="table">
        <thead>
          <tr>
            <th>Sector</th>
            <th># Stocks</th>
            <th>Current value</th>
            <th>% of total</th>
            <th>P&amp;L</th>
          </tr>
        </thead>
        <tbody>
          {sectors.map((s) => (
            <tr key={s.sector}>
              <td>{s.sector}</td>
              <td>{s.symbol_count}</td>
              <td>₹{inr(s.current_value)}</td>
              <td>{s.percent_of_total.toFixed(1)}%</td>
              <td className={pnlClass(s.pnl)}>₹{inr(s.pnl)}</td>
            </tr>
          ))}
          {sectors.length === 0 && (
            <tr>
              <td colSpan={5}>No holdings cached yet.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
