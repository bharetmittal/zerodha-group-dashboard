import { FormEvent, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, AccountSummary, Broker } from "../api";
import { usePrivacy } from "../privacy";

const QUEUE_KEY = "kiteRefreshQueue";
const CURRENT_KEY = "kiteRefreshCurrent";
const RESULTS_KEY = "kiteRefreshResults";

interface QueueEntry {
  id: number;
  nickname: string;
}

interface ResultEntry extends QueueEntry {
  result: "success" | "failed";
}

export default function Accounts() {
  const { inr } = usePrivacy();
  const [accounts, setAccounts] = useState<AccountSummary[]>([]);
  const [nickname, setNickname] = useState("");
  const broker: Broker = "kite"; // Kite is the only supported broker
  const [apiKey, setApiKey] = useState("");
  const [secret, setSecret] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [refreshAllSummary, setRefreshAllSummary] = useState<ResultEntry[] | null>(null);
  const [searchParams, setSearchParams] = useSearchParams();

  const load = () => api.listAccounts().then(setAccounts);

  const loginResult = searchParams.get("login");

  const goToLoginUrl = async (id: number) => {
    const { login_url } = await api.getLoginUrl(id);
    window.location.href = login_url;
  };

  // Advances the "login to refresh all" queue -- runs once on mount, after
  // any redirect back from Kite. Kite's login is a full-page redirect (not
  // a popup), so a multi-account "refresh all" has to be a single-tab
  // sequence: navigate to account A's login, come back, record the result,
  // immediately navigate to account B's login, and so on, tracked via
  // localStorage since each step is a full page reload.
  useEffect(() => {
    const currentRaw = localStorage.getItem(CURRENT_KEY);
    if (!loginResult || !currentRaw) return;

    const current: QueueEntry = JSON.parse(currentRaw);
    const results: ResultEntry[] = JSON.parse(localStorage.getItem(RESULTS_KEY) || "[]");
    results.push({ ...current, result: loginResult === "success" ? "success" : "failed" });
    localStorage.setItem(RESULTS_KEY, JSON.stringify(results));
    localStorage.removeItem(CURRENT_KEY);

    const queue: QueueEntry[] = JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
    if (queue.length > 0) {
      const [next, ...rest] = queue;
      localStorage.setItem(QUEUE_KEY, JSON.stringify(rest));
      localStorage.setItem(CURRENT_KEY, JSON.stringify(next));
      goToLoginUrl(next.id);
    } else {
      localStorage.removeItem(QUEUE_KEY);
      localStorage.removeItem(RESULTS_KEY);
      setRefreshAllSummary(results);
      setSearchParams({}, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, []);

  const addAccount = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createAccount(nickname, broker, apiKey, secret);
      setNickname("");
      setApiKey("");
      setSecret("");
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add account");
    }
  };

  const remove = async (id: number) => {
    if (!confirm("Remove this account?")) return;
    await api.deleteAccount(id);
    load();
  };

  const loginToRefresh = async (id: number) => {
    await goToLoginUrl(id);
  };

  const loginToRefreshAll = async () => {
    const pending = accounts.filter((a) => a.broker === "kite" && a.token_status !== "valid");
    if (pending.length === 0) return;
    setRefreshAllSummary(null);
    const [first, ...rest] = pending.map((a) => ({ id: a.id, nickname: a.nickname }));
    localStorage.setItem(QUEUE_KEY, JSON.stringify(rest));
    localStorage.setItem(CURRENT_KEY, JSON.stringify(first));
    localStorage.removeItem(RESULTS_KEY);
    await goToLoginUrl(first.id);
  };

  const copyRedirectUrl = async (id: number) => {
    const url = `${window.location.origin}/api/accounts/${id}/kite/callback`;
    await navigator.clipboard.writeText(url);
    setCopiedId(id);
    setTimeout(() => setCopiedId((current) => (current === id ? null : current)), 2000);
  };

  const kiteAccountsNeedingLogin = accounts.filter((a) => a.broker === "kite" && a.token_status !== "valid");

  return (
    <div>
      <div className="dashboard-header">
        <h2>Accounts</h2>
        {kiteAccountsNeedingLogin.length > 1 && (
          <button onClick={loginToRefreshAll}>Login to refresh all ({kiteAccountsNeedingLogin.length})</button>
        )}
      </div>
      {loginResult === "success" && <div className="banner success">Account connected — token refreshed.</div>}
      {loginResult === "failed" && <div className="banner error">Kite login failed. Try again.</div>}
      {refreshAllSummary &&
        (() => {
          const failed = refreshAllSummary.filter((r) => r.result === "failed");
          return (
            <div className={failed.length > 0 ? "banner error" : "banner success"}>
              Refreshed {refreshAllSummary.length - failed.length}/{refreshAllSummary.length} accounts.
              {failed.length > 0 && ` Failed: ${failed.map((r) => r.nickname).join(", ")}.`}
            </div>
          );
        })()}

      <table className="table">
        <thead>
          <tr>
            <th>Nickname</th>
            <th>Broker</th>
            <th>API Key</th>
            <th>Token status</th>
            <th>Cash available</th>
            <th>Redirect URL (Kite Connect app)</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((a) => (
            <tr key={a.id}>
              <td>{a.nickname}</td>
              <td className="mono">{a.broker}</td>
              <td className="mono">{a.api_key}</td>
              <td>
                <span className={`badge ${a.token_status}`}>{a.token_status}</span>
              </td>
              <td>{a.cash_available != null ? inr(a.cash_available) : "—"}</td>
              <td>
                <button className="link-button" onClick={() => copyRedirectUrl(a.id)}>
                  {copiedId === a.id ? "Copied!" : "Copy this account's URL"}
                </button>
              </td>
              <td className="row-actions">
                <button onClick={() => loginToRefresh(a.id)}>Login to refresh</button>
                <button className="danger" onClick={() => remove(a.id)}>
                  Remove
                </button>
              </td>
            </tr>
          ))}
          {accounts.length === 0 && (
            <tr>
              <td colSpan={7}>No accounts yet — add one below.</td>
            </tr>
          )}
        </tbody>
      </table>

      <h3>Add account</h3>
      <form className="card" onSubmit={addAccount}>
        <label>
          Nickname
          <input value={nickname} onChange={(e) => setNickname(e.target.value)} required />
        </label>
        <label>
          API key
          <input value={apiKey} onChange={(e) => setApiKey(e.target.value)} required />
        </label>
        <label>
          API secret
          <input type="password" value={secret} onChange={(e) => setSecret(e.target.value)} required />
        </label>
        {error && <div className="error">{error}</div>}
        <button type="submit">Add account</button>
      </form>

      <p className="hint">
        Register a Kite Connect app for this account at developers.kite.trade, then use the "Copy this account's
        URL" button in the table above to set its Redirect URL — each account needs its <strong>own</strong>{" "}
        redirect URL pointing at its own account id, or logging in will silently refresh the wrong account. Then use
        "Login to refresh" daily (or "Login to refresh all" to go through every expired account one after another) —
        Kite invalidates access tokens every day. Each one still needs your actual password/2FA; Kite doesn't allow
        that step to be automated.
      </p>
    </div>
  );
}
