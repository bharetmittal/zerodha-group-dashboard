import { useState } from "react";
import { MFHoldingRow } from "../api";
import { usePrivacy } from "../privacy";

function pnlClass(n: number) {
  return n >= 0 ? "positive" : "negative";
}

function pnlPercent(pnl: number, invested: number) {
  return invested > 0 ? (pnl / invested) * 100 : null;
}

function fmtPct(pct: number | null) {
  return pct == null ? "—" : `${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%`;
}

export interface FundGroup {
  label: string;
  rows: MFHoldingRow[];
  investedValue: number;
  currentValue: number;
  pnl: number;
}

interface Props {
  title: string;
  groups: FundGroup[];
}

export default function MfGroupSection({ title, groups }: Props) {
  const { inr, mask } = usePrivacy();
  const [open, setOpen] = useState<Set<string>>(new Set());

  const toggle = (label: string) => {
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      return next;
    });
  };

  return (
    <div>
      <h3>{title}</h3>
      {groups.map((g) => {
        const isOpen = open.has(g.label);
        return (
          <div key={g.label} className="sector-group">
            <div className="sector-header" onClick={() => toggle(g.label)}>
              <span className="sector-toggle">{isOpen ? "▾" : "▸"}</span>
              <span className="sector-name">{g.label}</span>
              <span className="hint">{g.rows.length} fund(s)</span>
              <span>
                Invested ₹{inr(g.investedValue)} → Current ₹{inr(g.currentValue)}
              </span>
              <span className={pnlClass(g.pnl)}>
                ₹{inr(g.pnl)} ({fmtPct(pnlPercent(g.pnl, g.investedValue))})
              </span>
            </div>
            {isOpen && (
              <table className="table">
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Fund</th>
                    <th>Units</th>
                    <th>Invested</th>
                    <th>Current</th>
                    <th>P&amp;L</th>
                    <th>P&amp;L %</th>
                  </tr>
                </thead>
                <tbody>
                  {g.rows.map((r, i) => (
                    <tr key={i}>
                      <td>{r.account_nickname}</td>
                      <td>{r.fund}</td>
                      <td>{mask(r.quantity.toFixed(3))}</td>
                      <td>₹{inr(r.invested_value)}</td>
                      <td>₹{inr(r.current_value)}</td>
                      <td className={pnlClass(r.pnl)}>₹{inr(r.pnl)}</td>
                      <td className={pnlClass(r.pnl)}>{fmtPct(pnlPercent(r.pnl, r.invested_value))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        );
      })}
      {groups.length === 0 && <p className="hint">No holdings match the current filters.</p>}
    </div>
  );
}
