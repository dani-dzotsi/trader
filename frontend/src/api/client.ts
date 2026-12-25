export interface SystemStatus {
  application: string;
  environment: string;
  trading_mode: string;
  trading_enabled: boolean;
  trading_symbol: string;
  emergency_stop_active: boolean;
  emergency_stop_reason: string | null;
  mt5_connected: boolean;
}

export interface AccountInfo {
  login: number;
  server: string;
  trade_mode: string;
  balance: number;
  equity: number;
  margin: number;
  margin_free: number;
  currency: string;
  leverage: number;
}

export interface PositionInfo {
  ticket: number;
  symbol: string;
  volume: number;
  type: string;
  price_open: number;
  sl: number | null;
  tp: number | null;
  profit: number;
}

export interface PerformanceSummary {
  total_trades: number;
  wins: number;
  losses: number;
  win_rate: number;
  profit_factor: number;
  expectancy: number;
  avg_r_multiple: number;
  total_net_pnl: number;
  max_drawdown: number;
}

export interface TradingDecision {
  decision_id: string;
  timestamp_utc: string;
  symbol: string;
  timeframe: string;
  strategy_name: string;
  strategy_version: string;
  direction: string;
  outcome: string;
  h4_regime: string;
  reason: string;
}

export interface MLModel {
  model_name: string;
  version: string;
  model_type: string;
  status: string;
  net_expectancy: number;
  brier_score: number;
  roc_auc: number;
  win_rate: number;
}

export interface RiskEvent {
  id: number;
  decision_id: string | null;
  symbol: string;
  event_type: string;
  reason: string;
  created_at: string;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    throw new Error(`${url} failed (${res.status})`);
  }
  return (await res.json()) as T;
}

export const apiClient = {
  getStatus: () => fetchJson<SystemStatus>("/api/status"),
  getAccount: () => fetchJson<AccountInfo>("/api/account"),
  getPositions: () => fetchJson<PositionInfo[]>("/api/positions"),
  getPerformance: () => fetchJson<PerformanceSummary>("/api/performance"),
  getDecisions: () => fetchJson<TradingDecision[]>("/api/decisions?limit=15"),
  getModels: () => fetchJson<MLModel[]>("/api/models"),
  getRiskEvents: () => fetchJson<RiskEvent[]>("/api/risk-events?limit=15"),
  triggerEmergencyStop: (reason: string, apiKey?: string) =>
    fetchJson<{ emergency_stop_active: boolean }>("/api/emergency-stop", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(apiKey ? { "X-API-Key": apiKey } : {}),
      },
      body: JSON.stringify({ reason }),
    }),
  clearEmergencyStop: (apiKey?: string) =>
    fetchJson<{ emergency_stop_active: boolean }>("/api/emergency-stop/clear", {
      method: "POST",
      headers: apiKey ? { "X-API-Key": apiKey } : {},
    }),
};
