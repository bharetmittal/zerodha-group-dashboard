const BASE = "/api";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

export type Broker = "kite";

export interface AccountSummary {
  id: number;
  nickname: string;
  broker: Broker;
  api_key: string;
  token_status: "valid" | "expired" | "missing";
  cash_available: number | null;
  cash_updated_at: string | null;
}

export interface AccountWithTotals extends AccountSummary {
  invested_value: number;
  current_value: number;
  pnl: number;
}

export interface DashboardSummary {
  accounts: AccountWithTotals[];
  grand_total: {
    invested_value: number;
    current_value: number;
    pnl: number;
    cash_available: number;
  };
}

export interface DmaCrossover {
  dma: 50 | 200;
  direction: "up" | "down";
}

export interface HoldingRow {
  account_id: number;
  account_nickname: string;
  tradingsymbol: string;
  exchange: string;
  sector: string;
  quantity: number;
  average_price: number;
  last_price: number;
  pnl: number;
  day_change_percentage: number | null;
  dma_crossover: DmaCrossover | null;
}

export interface PositionRow {
  account_id: number;
  account_nickname: string;
  tradingsymbol: string;
  exchange: string;
  product: string | null;
  quantity: number;
  average_price: number;
  last_price: number;
  pnl: number;
}

export interface SectorRow {
  sector: string;
  current_value: number;
  invested_value: number;
  pnl: number;
  symbol_count: number;
  percent_of_total: number;
}

export interface PortfolioValuePoint {
  date: string;
  total_current_value: number;
  total_invested_value: number;
  total_pnl: number;
  total_cash: number;
}

export interface RatiosResponse {
  available: boolean;
  eps?: number | null;
  pe?: number | null;
  pb?: number | null;
  roe?: number | null;
  opm?: number | null;
  npm?: number | null;
  consolidated_eps?: number | null;
  consolidated_pe?: number | null;
  consolidated_pb?: number | null;
  consolidated_roe?: number | null;
  consolidated_opm?: number | null;
  consolidated_npm?: number | null;
}

export interface CandlePoint {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  sma50: number | null;
  sma200: number | null;
}

export interface NewsItem {
  tradingsymbol: string;
  subject: string | null;
  description: string | null;
  attachment_url: string | null;
  broadcast_date: string | null;
}

export interface NewsSummaryResponse {
  available: boolean;
  summary: string | null;
  generated_at?: string;
  error?: string;
}

export interface MFHoldingRow {
  account_id: number;
  account_nickname: string;
  folio: string | null;
  fund: string;
  tradingsymbol: string | null;
  quantity: number;
  average_price: number;
  last_price: number;
  pnl: number;
  invested_value: number;
  current_value: number;
}

export interface MFHoldingsResponse {
  holdings: MFHoldingRow[];
  grand_total: { invested_value: number; current_value: number; pnl: number };
}

export interface MFSipRow {
  account_id: number;
  account_nickname: string;
  sip_id: string;
  fund: string;
  status: string | null;
  frequency: string | null;
  instalment_amount: number | null;
  next_instalment: string | null;
  pending_instalments: number | null;
}

export const api = {
  login: (email: string, password: string, remember = false) =>
    request("/auth/login", { method: "POST", body: JSON.stringify({ email, password, remember }) }),
  logout: () => request("/auth/logout", { method: "POST" }),
  signup: (name: string, email: string, phone_number: string, password: string) =>
    request<{ ok: boolean; message: string }>("/auth/signup", {
      method: "POST",
      body: JSON.stringify({ name, email, phone_number, password }),
    }),
  resendVerification: (email: string) =>
    request("/auth/resend-verification", { method: "POST", body: JSON.stringify({ email }) }),

  listAccounts: () => request<AccountSummary[]>("/accounts"),
  createAccount: (nickname: string, broker: Broker, api_key: string, secret: string) =>
    request<AccountSummary>("/accounts", {
      method: "POST",
      body: JSON.stringify({ nickname, broker, api_key, api_secret: secret }),
    }),
  deleteAccount: (id: number) => request(`/accounts/${id}`, { method: "DELETE" }),
  getLoginUrl: (id: number) => request<{ login_url: string }>(`/accounts/${id}/login-url`),

  summary: () => request<DashboardSummary>("/dashboard/summary"),
  holdings: () => request<HoldingRow[]>("/dashboard/holdings"),
  positions: () => request<PositionRow[]>("/dashboard/positions"),
  sectors: () => request<SectorRow[]>("/dashboard/sectors"),
  history: () => request<PortfolioValuePoint[]>("/dashboard/history"),
  chart: (exchange: string, tradingsymbol: string) =>
    request<CandlePoint[]>(`/dashboard/chart/${encodeURIComponent(exchange)}/${encodeURIComponent(tradingsymbol)}`),
  ratios: (tradingsymbol: string) =>
    request<RatiosResponse>(`/dashboard/ratios/${encodeURIComponent(tradingsymbol)}`),
  news: (fromDate?: string, toDate?: string, symbol?: string) => {
    const params = new URLSearchParams();
    if (fromDate) params.set("from_date", fromDate);
    if (toDate) params.set("to_date", toDate);
    if (symbol) params.set("symbol", symbol);
    const qs = params.toString();
    return request<NewsItem[]>(`/dashboard/news${qs ? `?${qs}` : ""}`);
  },
  newsSummary: (fromDate?: string, toDate?: string) => {
    const params = new URLSearchParams();
    if (fromDate) params.set("from_date", fromDate);
    if (toDate) params.set("to_date", toDate);
    const qs = params.toString();
    return request<NewsSummaryResponse>(`/dashboard/news/summary${qs ? `?${qs}` : ""}`);
  },
  newsSummaryForSymbol: (tradingsymbol: string) =>
    request<NewsSummaryResponse>(`/dashboard/news/summary/${encodeURIComponent(tradingsymbol)}`),
  mfHoldings: () => request<MFHoldingsResponse>("/dashboard/mf-holdings"),
  mfSips: () => request<MFSipRow[]>("/dashboard/mf-sips"),
  refreshNow: () => request("/dashboard/refresh", { method: "POST" }),

  toggleMfSip: (sipId: string, accountId: number, active: boolean) =>
    request<{ status: string }>(`/mf-orders/sips/${encodeURIComponent(sipId)}/${active ? "resume" : "pause"}`, {
      method: "PATCH",
      body: JSON.stringify({ account_id: accountId }),
    }),
};
