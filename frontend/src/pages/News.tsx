import { useEffect, useState } from "react";
import { api, NewsItem } from "../api";
import AiSummary from "../components/AiSummary";

function isoDate(d: Date) {
  return d.toISOString().slice(0, 10);
}

function defaultFromDate() {
  const d = new Date();
  d.setDate(d.getDate() - 30);
  return isoDate(d);
}

function defaultToDate() {
  return isoDate(new Date());
}

export default function News() {
  const [items, setItems] = useState<NewsItem[]>([]);
  const [fromDate, setFromDate] = useState(defaultFromDate());
  const [toDate, setToDate] = useState(defaultToDate());
  // Tracks the range actually loaded (vs. the raw input state, which
  // changes on every keystroke) -- the AI summary should only refetch when
  // "Apply"/"Reset" is actually clicked, same as the news list itself.
  const [appliedRange, setAppliedRange] = useState({ from: fromDate, to: toDate });

  const load = (from: string, to: string) => {
    api.news(from || undefined, to || undefined).then(setItems);
    setAppliedRange({ from, to });
  };

  useEffect(() => {
    load(fromDate, toDate);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const applyFilter = (e: React.FormEvent) => {
    e.preventDefault();
    load(fromDate, toDate);
  };

  const clearFilter = () => {
    const from = defaultFromDate();
    const to = defaultToDate();
    setFromDate(from);
    setToDate(to);
    load(from, to);
  };

  return (
    <div>
      <h2>News &amp; Announcements</h2>
      <p className="hint">
        Recent NSE corporate announcements for stocks currently held across the group. Sourced from NSE's public
        (unofficial) feed — best-effort, refreshed roughly every 30 minutes. Shows the last 30 days by default —
        pick an older date range below to look further back. Date filtering only searches what this app has cached
        locally over time, not NSE's full historical archive — an old date may return nothing if nothing was cached
        that day.
      </p>

      <AiSummary
        fetcher={() => api.newsSummary(appliedRange.from || undefined, appliedRange.to || undefined)}
        refreshKey={`${appliedRange.from}|${appliedRange.to}`}
      />

      <form className="filter-bar" onSubmit={applyFilter}>
        <label>
          From
          <input type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} />
        </label>
        <label>
          To
          <input type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} />
        </label>
        <div className="row-actions">
          <button type="submit">Apply</button>
          <button type="button" className="link-button" onClick={clearFilter}>
            Reset to last 30 days
          </button>
        </div>
      </form>

      <div className="news-list">
        {items.map((item, i) => (
          <div className="card news-item" key={i}>
            <div className="news-item-header">
              <span className="mono">{item.tradingsymbol}</span>
              {item.broadcast_date && <span className="hint">{new Date(item.broadcast_date).toLocaleString("en-IN")}</span>}
            </div>
            <div className="news-subject">{item.subject}</div>
            {item.description && <div className="news-description">{item.description}</div>}
            {item.attachment_url && (
              <a href={item.attachment_url} target="_blank" rel="noreferrer">
                View attachment
              </a>
            )}
          </div>
        ))}
        {items.length === 0 && <div className="hint">No announcements match the current filter.</div>}
      </div>
    </div>
  );
}
