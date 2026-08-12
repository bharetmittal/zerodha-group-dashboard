import { useEffect, useMemo, useState } from "react";
import { api, AccountSummary, MFHoldingRow, MFHoldingsResponse, MFSipRow } from "../api";
import MfGroupSection, { FundGroup } from "../components/MfGroupSection";
import { amcFromFundName, categoryFromFundName } from "../mfClassification";
import { usePrivacy } from "../privacy";

function groupHoldings(holdings: MFHoldingRow[], keyFn: (fund: string) => string): FundGroup[] {
  const buckets = new Map<string, MFHoldingRow[]>();
  for (const h of holdings) {
    const key = keyFn(h.fund);
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key)!.push(h);
  }
  return Array.from(buckets.entries())
    .map(([label, rows]) => ({
      label,
      rows,
      investedValue: rows.reduce((sum, r) => sum + r.invested_value, 0),
      currentValue: rows.reduce((sum, r) => sum + r.current_value, 0),
      pnl: rows.reduce((sum, r) => sum + r.pnl, 0),
    }))
    .sort((a, b) => b.currentValue - a.currentValue);
}

function pnlClass(n: number) {
  return n >= 0 ? "positive" : "negative";
}

function pnlPercent(pnl: number, invested: number) {
  return invested > 0 ? (pnl / invested) * 100 : null;
}

function fmtPct(pct: number | null) {
  return pct == null ? "—" : `${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%`;
}

export default function MutualFunds() {
  const { inr, mask } = usePrivacy();
  const [accounts, setAccounts] = useState<AccountSummary[]>([]);
  const [mfHoldings, setMfHoldings] = useState<MFHoldingsResponse | null>(null);
  const [mfSips, setMfSips] = useState<MFSipRow[]>([]);
  const [accountFilter, setAccountFilter] = useState<string>("all");
  const [fundFilter, setFundFilter] = useState<string>("all");
  const [sipActionError, setSipActionError] = useState<string | null>(null);

  const load = () => {
    api.listAccounts().then(setAccounts);
    api.mfHoldings().then(setMfHoldings);
    api.mfSips().then(setMfSips);
  };

  useEffect(() => {
    load();
  }, []);

  const funds = useMemo(
    () => Array.from(new Set((mfHoldings?.holdings ?? []).map((h) => h.fund))).sort(),
    [mfHoldings]
  );

  const filteredHoldings = useMemo(
    () =>
      (mfHoldings?.holdings ?? []).filter(
        (m) =>
          (accountFilter === "all" || String(m.account_id) === accountFilter) &&
          (fundFilter === "all" || m.fund === fundFilter)
      ),
    [mfHoldings, accountFilter, fundFilter]
  );

  const filteredTotal = useMemo(
    () => ({
      invested_value: filteredHoldings.reduce((sum, h) => sum + h.invested_value, 0),
      current_value: filteredHoldings.reduce((sum, h) => sum + h.current_value, 0),
      pnl: filteredHoldings.reduce((sum, h) => sum + h.pnl, 0),
    }),
    [filteredHoldings]
  );

  const byCategory = useMemo(() => groupHoldings(filteredHoldings, categoryFromFundName), [filteredHoldings]);
  const byAmc = useMemo(() => groupHoldings(filteredHoldings, amcFromFundName), [filteredHoldings]);

  const filteredSips = useMemo(
    () =>
      mfSips.filter(
        (s) =>
          (accountFilter === "all" || String(s.account_id) === accountFilter) &&
          (fundFilter === "all" || s.fund === fundFilter)
      ),
    [mfSips, accountFilter, fundFilter]
  );

  const toggleSip = async (s: MFSipRow) => {
    setSipActionError(null);
    try {
      await api.toggleMfSip(s.sip_id, s.account_id, s.status !== "ACTIVE");
      load();
    } catch (err) {
      setSipActionError(err instanceof Error ? err.message : "Failed to update SIP");
    }
  };

  return (
    <div>
      <h2>Mutual Funds</h2>
      <p className="hint">Kite (Coin) only — Groww's API doesn't expose mutual fund holdings.</p>

      <div className="filter-bar">
        <label>
          Account
          <select value={accountFilter} onChange={(e) => setAccountFilter(e.target.value)}>
            <option value="all">All accounts</option>
            {accounts.map((a) => (
              <option key={a.id} value={String(a.id)}>
                {a.nickname}
              </option>
            ))}
          </select>
        </label>
        <label>
          Fund
          <select value={fundFilter} onChange={(e) => setFundFilter(e.target.value)}>
            <option value="all">All funds</option>
            {funds.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </label>
      </div>

      <h3>Holdings</h3>
      <table className="table">
        <thead>
          <tr>
            <th>Account</th>
            <th>Fund</th>
            <th>Folio</th>
            <th>Units</th>
            <th>Avg NAV</th>
            <th>Current NAV</th>
            <th>Invested</th>
            <th>Current</th>
            <th>P&amp;L</th>
            <th>P&amp;L %</th>
          </tr>
        </thead>
        <tbody>
          {filteredHoldings.map((m, i) => (
            <tr key={i}>
              <td>{m.account_nickname}</td>
              <td>{m.fund}</td>
              <td className="mono">{m.folio}</td>
              <td>{mask(m.quantity.toFixed(3))}</td>
              <td>{inr(m.average_price)}</td>
              <td>{inr(m.last_price)}</td>
              <td>₹{inr(m.invested_value)}</td>
              <td>₹{inr(m.current_value)}</td>
              <td className={pnlClass(m.pnl)}>₹{inr(m.pnl)}</td>
              <td className={pnlClass(m.pnl)}>{fmtPct(pnlPercent(m.pnl, m.invested_value))}</td>
            </tr>
          ))}
          {filteredHoldings.length === 0 && (
            <tr>
              <td colSpan={10}>No mutual fund holdings match the current filters.</td>
            </tr>
          )}
        </tbody>
        {filteredHoldings.length > 0 && (
          <tfoot>
            <tr>
              <td colSpan={6}>
                <strong>Total</strong>
              </td>
              <td>
                <strong>₹{inr(filteredTotal.invested_value)}</strong>
              </td>
              <td>
                <strong>₹{inr(filteredTotal.current_value)}</strong>
              </td>
              <td className={pnlClass(filteredTotal.pnl)}>
                <strong>₹{inr(filteredTotal.pnl)}</strong>
              </td>
              <td className={pnlClass(filteredTotal.pnl)}>
                <strong>{fmtPct(pnlPercent(filteredTotal.pnl, filteredTotal.invested_value))}</strong>
              </td>
            </tr>
          </tfoot>
        )}
      </table>

      <p className="hint">
        Category and fund house below are inferred from the fund name (Kite doesn't provide this as structured
        data) — best-effort, not authoritative.
      </p>
      <MfGroupSection title="By category" groups={byCategory} />
      <MfGroupSection title="By fund house" groups={byAmc} />

      <h3>Active SIPs</h3>
      {sipActionError && <div className="banner error">{sipActionError}</div>}
      <table className="table">
        <thead>
          <tr>
            <th>Account</th>
            <th>Fund</th>
            <th>Status</th>
            <th>Frequency</th>
            <th>Amount</th>
            <th>Next instalment</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {filteredSips.map((s, i) => (
            <tr key={i}>
              <td>{s.account_nickname}</td>
              <td>{s.fund}</td>
              <td>{s.status}</td>
              <td>{s.frequency}</td>
              <td>{s.instalment_amount != null ? `₹${inr(s.instalment_amount)}` : "—"}</td>
              <td>{s.next_instalment ?? "—"}</td>
              <td className="row-actions">
                <button className="link-button" onClick={() => toggleSip(s)}>
                  {s.status === "ACTIVE" ? "Pause" : "Resume"}
                </button>
              </td>
            </tr>
          ))}
          {filteredSips.length === 0 && (
            <tr>
              <td colSpan={7}>No SIPs match the current filters.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
