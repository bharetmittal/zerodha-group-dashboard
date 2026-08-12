import { useEffect, useMemo, useState } from "react";
import { api, AccountSummary, HoldingRow, PositionRow } from "../api";
import StockChart from "./StockChart";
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

export default function Stocks() {
  const { inr, mask } = usePrivacy();
  const [accounts, setAccounts] = useState<AccountSummary[]>([]);
  const [holdings, setHoldings] = useState<HoldingRow[]>([]);
  const [positions, setPositions] = useState<PositionRow[]>([]);
  const [selected, setSelected] = useState<{ exchange: string; tradingsymbol: string } | null>(null);
  const [accountFilter, setAccountFilter] = useState<string>("all");
  const [symbolFilter, setSymbolFilter] = useState<string>("all");
  const [openSectors, setOpenSectors] = useState<Set<string>>(new Set());

  useEffect(() => {
    api.listAccounts().then(setAccounts);
    api.holdings().then(setHoldings);
    api.positions().then(setPositions);
  }, []);

  const symbols = useMemo(
    () => Array.from(new Set(holdings.map((h) => h.tradingsymbol))).sort(),
    [holdings]
  );

  const filteredHoldings = useMemo(
    () =>
      holdings.filter(
        (h) =>
          (accountFilter === "all" || String(h.account_id) === accountFilter) &&
          (symbolFilter === "all" || h.tradingsymbol === symbolFilter)
      ),
    [holdings, accountFilter, symbolFilter]
  );

  const filteredTotal = useMemo(
    () => ({
      invested_value: filteredHoldings.reduce((sum, h) => sum + h.average_price * h.quantity, 0),
      current_value: filteredHoldings.reduce((sum, h) => sum + h.last_price * h.quantity, 0),
      pnl: filteredHoldings.reduce((sum, h) => sum + h.pnl, 0),
    }),
    [filteredHoldings]
  );

  const filteredPositions = useMemo(
    () =>
      positions.filter(
        (p) =>
          (accountFilter === "all" || String(p.account_id) === accountFilter) &&
          (symbolFilter === "all" || p.tradingsymbol === symbolFilter)
      ),
    [positions, accountFilter, symbolFilter]
  );

  const bySector = useMemo(() => {
    const buckets = new Map<string, HoldingRow[]>();
    for (const h of filteredHoldings) {
      const key = h.sector || "Uncategorized";
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key)!.push(h);
    }
    return Array.from(buckets.entries())
      .map(([sector, rows]) => ({
        sector,
        rows,
        investedValue: rows.reduce((sum, r) => sum + r.average_price * r.quantity, 0),
        currentValue: rows.reduce((sum, r) => sum + r.last_price * r.quantity, 0),
        pnl: rows.reduce((sum, r) => sum + r.pnl, 0),
      }))
      .sort((a, b) => b.currentValue - a.currentValue);
  }, [filteredHoldings]);

  const toggleSector = (sector: string) => {
    setOpenSectors((prev) => {
      const next = new Set(prev);
      if (next.has(sector)) next.delete(sector);
      else next.add(sector);
      return next;
    });
  };

  const openChart = (h: { exchange: string; tradingsymbol: string }) =>
    setSelected({ exchange: h.exchange, tradingsymbol: h.tradingsymbol });

  return (
    <div>
      <h2>Stocks</h2>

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
          Symbol
          <select value={symbolFilter} onChange={(e) => setSymbolFilter(e.target.value)}>
            <option value="all">All symbols</option>
            {symbols.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>

      <h3>Holdings</h3>
      <p className="hint">Click a row to see its price chart with 50/200 DMA.</p>
      <table className="table">
        <thead>
          <tr>
            <th>Account</th>
            <th>Symbol</th>
            <th>Sector</th>
            <th>Qty</th>
            <th>Avg price</th>
            <th>LTP</th>
            <th>Invested</th>
            <th>Current</th>
            <th>P&amp;L</th>
            <th>P&amp;L %</th>
            <th>DMA</th>
          </tr>
        </thead>
        <tbody>
          {filteredHoldings.map((h, i) => {
            const invested = h.average_price * h.quantity;
            return (
            <tr key={i} className="clickable-row" onClick={() => openChart(h)}>
              <td>{h.account_nickname}</td>
              <td>{h.tradingsymbol}</td>
              <td>{h.sector}</td>
              <td>{mask(String(h.quantity))}</td>
              <td>{inr(h.average_price)}</td>
              <td>{inr(h.last_price)}</td>
              <td>₹{inr(invested)}</td>
              <td>₹{inr(h.last_price * h.quantity)}</td>
              <td className={pnlClass(h.pnl)}>₹{inr(h.pnl)}</td>
              <td className={pnlClass(h.pnl)}>{fmtPct(pnlPercent(h.pnl, invested))}</td>
              <td>
                {h.dma_crossover && (
                  <span className={`badge dma-${h.dma_crossover.direction}`}>
                    {h.dma_crossover.direction === "up" ? "↑" : "↓"}
                    {h.dma_crossover.dma}DMA
                  </span>
                )}
              </td>
            </tr>
            );
          })}
          {filteredHoldings.length === 0 && (
            <tr>
              <td colSpan={11}>No holdings match the current filters.</td>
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
              <td />
            </tr>
          </tfoot>
        )}
      </table>

      <h3>By sector</h3>
      <p className="hint">Click a sector to expand its stocks.</p>
      {bySector.map((bucket) => {
        const open = openSectors.has(bucket.sector);
        return (
          <div key={bucket.sector} className="sector-group">
            <div className="sector-header" onClick={() => toggleSector(bucket.sector)}>
              <span className="sector-toggle">{open ? "▾" : "▸"}</span>
              <span className="sector-name">{bucket.sector}</span>
              <span className="hint">{bucket.rows.length} stocks</span>
              <span>
                Invested ₹{inr(bucket.investedValue)} → Current ₹{inr(bucket.currentValue)}
              </span>
              <span className={pnlClass(bucket.pnl)}>
                ₹{inr(bucket.pnl)} ({fmtPct(pnlPercent(bucket.pnl, bucket.investedValue))})
              </span>
            </div>
            {open && (
              <table className="table">
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Symbol</th>
                    <th>Qty</th>
                    <th>Avg price</th>
                    <th>LTP</th>
                    <th>Invested</th>
                    <th>Current</th>
                    <th>P&amp;L</th>
                    <th>P&amp;L %</th>
                    <th>DMA</th>
                  </tr>
                </thead>
                <tbody>
                  {bucket.rows.map((h, i) => {
                    const invested = h.average_price * h.quantity;
                    return (
                    <tr key={i} className="clickable-row" onClick={() => openChart(h)}>
                      <td>{h.account_nickname}</td>
                      <td>{h.tradingsymbol}</td>
                      <td>{mask(String(h.quantity))}</td>
                      <td>{inr(h.average_price)}</td>
                      <td>{inr(h.last_price)}</td>
                      <td>₹{inr(invested)}</td>
                      <td>₹{inr(h.last_price * h.quantity)}</td>
                      <td className={pnlClass(h.pnl)}>₹{inr(h.pnl)}</td>
                      <td className={pnlClass(h.pnl)}>{fmtPct(pnlPercent(h.pnl, invested))}</td>
                      <td>
                        {h.dma_crossover && (
                          <span className={`badge dma-${h.dma_crossover.direction}`}>
                            {h.dma_crossover.direction === "up" ? "↑" : "↓"}
                            {h.dma_crossover.dma}DMA
                          </span>
                        )}
                      </td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        );
      })}
      {bySector.length === 0 && <p className="hint">No holdings match the current filters.</p>}

      <h3>Positions</h3>
      <table className="table">
        <thead>
          <tr>
            <th>Account</th>
            <th>Symbol</th>
            <th>Product</th>
            <th>Qty</th>
            <th>Avg price</th>
            <th>LTP</th>
            <th>P&amp;L</th>
            <th>P&amp;L %</th>
          </tr>
        </thead>
        <tbody>
          {filteredPositions.map((p, i) => {
            const invested = p.average_price * p.quantity;
            return (
            <tr key={i}>
              <td>{p.account_nickname}</td>
              <td>{p.tradingsymbol}</td>
              <td>{p.product}</td>
              <td>{mask(String(p.quantity))}</td>
              <td>{inr(p.average_price)}</td>
              <td>{inr(p.last_price)}</td>
              <td className={pnlClass(p.pnl)}>₹{inr(p.pnl)}</td>
              <td className={pnlClass(p.pnl)}>{fmtPct(pnlPercent(p.pnl, invested))}</td>
            </tr>
            );
          })}
          {filteredPositions.length === 0 && (
            <tr>
              <td colSpan={8}>No open positions match the current filters.</td>
            </tr>
          )}
        </tbody>
      </table>

      {selected && (
        <StockChart exchange={selected.exchange} tradingsymbol={selected.tradingsymbol} onClose={() => setSelected(null)} />
      )}
    </div>
  );
}
