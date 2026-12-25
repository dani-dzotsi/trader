import { useCallback, useEffect, useState } from "react";
import {
  AccountInfo,
  MLModel,
  PerformanceSummary,
  PositionInfo,
  RiskEvent,
  SystemStatus,
  TradingDecision,
  apiClient,
} from "./api/client";

export default function App() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [account, setAccount] = useState<AccountInfo | null>(null);
  const [positions, setPositions] = useState<PositionInfo[]>([]);
  const [perf, setPerf] = useState<PerformanceSummary | null>(null);
  const [decisions, setDecisions] = useState<TradingDecision[]>([]);
  const [models, setModels] = useState<MLModel[]>([]);
  const [riskEvents, setRiskEvents] = useState<RiskEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    try {
      const [s, p, d, m, r] = await Promise.all([
        apiClient.getStatus(),
        apiClient.getPerformance(),
        apiClient.getDecisions(),
        apiClient.getModels(),
        apiClient.getRiskEvents(),
      ]);
      setStatus(s);
      setPerf(p);
      setDecisions(d);
      setModels(m);
      setRiskEvents(r);
      setError(null);

      if (s.mt5_connected) {
        const [acc, pos] = await Promise.all([
          apiClient.getAccount(),
          apiClient.getPositions(),
        ]);
        setAccount(acc);
        setPositions(pos);
      } else {
        setAccount(null);
        setPositions([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
    const timer = setInterval(() => void loadDashboard(), 15000);
    return () => clearInterval(timer);
  }, [loadDashboard]);

  const handleEmergencyToggle = async () => {
    if (!status) return;
    if (status.emergency_stop_active) {
      await apiClient.clearEmergencyStop();
    } else {
      await apiClient.triggerEmergencyStop("Manual halt from dashboard");
    }
    await loadDashboard();
  };

  return (
    <div className="container">
      <header className="header">
        <div>
          <h1 style={{ margin: 0, fontSize: 22 }}>
            {status?.application ?? "Adaptive Forex AI"}
          </h1>
          <div className="badges" style={{ marginTop: 8 }}>
            <span className="badge">Mode: {status?.trading_mode ?? "—"}</span>
            <span className={`badge ${status?.trading_enabled ? "badge-ok" : "badge-warn"}`}>
              Trading: {status?.trading_enabled ? "ENABLED" : "DISABLED"}
            </span>
            <span className={`badge ${status?.mt5_connected ? "badge-ok" : "badge-err"}`}>
              MT5: {status?.mt5_connected ? "CONNECTED" : "DISCONNECTED"}
            </span>
            {status?.emergency_stop_active && (
              <span className="badge badge-err">EMERGENCY STOP ACTIVE</span>
            )}
          </div>
        </div>
        <div className="badges">
          <button className="btn" onClick={() => void loadDashboard()}>
            Refresh
          </button>
          <button
            className={`btn ${status?.emergency_stop_active ? "btn-safe" : "btn-danger"}`}
            onClick={() => void handleEmergencyToggle()}
          >
            {status?.emergency_stop_active ? "Clear Emergency Stop" : "Emergency Stop"}
          </button>
        </div>
      </header>

      {error && (
        <div className="card" style={{ marginBottom: 16, borderColor: "var(--red)" }}>
          {error}
        </div>
      )}

      <section className="grid-kpi">
        <div className="card">
          <div className="kpi-label">Equity</div>
          <div className="kpi-value">
            {account ? `${account.equity.toFixed(2)} ${account.currency}` : "—"}
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">Win Rate</div>
          <div className="kpi-value">
            {perf ? `${(perf.win_rate * 100).toFixed(1)}%` : "—"}
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">Expectancy</div>
          <div className="kpi-value">{perf ? `$${perf.expectancy.toFixed(2)}` : "—"}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Profit Factor</div>
          <div className="kpi-value">{perf ? perf.profit_factor.toFixed(2) : "—"}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Max Drawdown</div>
          <div className="kpi-value">{perf ? `$${perf.max_drawdown.toFixed(2)}` : "—"}</div>
        </div>
      </section>

      <section className="grid-panels">
        <div className="card">
          <h2 className="panel-title">Open Positions ({positions.length})</h2>
          {positions.length === 0 ? (
            <p className="muted">No open positions.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Ticket</th>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Volume</th>
                  <th>Open</th>
                  <th>P&amp;L</th>
                </tr>
              </thead>
              <tbody>
                {positions.map((pos) => (
                  <tr key={pos.ticket}>
                    <td>{pos.ticket}</td>
                    <td>{pos.symbol}</td>
                    <td>{pos.type}</td>
                    <td>{pos.volume}</td>
                    <td>{pos.price_open}</td>
                    <td>{pos.profit.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2 className="panel-title">ML Model Registry ({models.length})</h2>
          {models.length === 0 ? (
            <p className="muted">No registered models yet.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Version</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Expectancy</th>
                  <th>Brier</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={`${m.model_name}-${m.version}`}>
                    <td>{m.version}</td>
                    <td>{m.model_type}</td>
                    <td>{m.status}</td>
                    <td>{m.net_expectancy.toFixed(4)}R</td>
                    <td>{m.brier_score.toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2 className="panel-title">Recent Decisions ({decisions.length})</h2>
          {decisions.length === 0 ? (
            <p className="muted">No decisions recorded yet.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Direction</th>
                  <th>Outcome</th>
                  <th>Regime</th>
                </tr>
              </thead>
              <tbody>
                {decisions.map((d) => (
                  <tr key={d.decision_id}>
                    <td>{d.symbol}</td>
                    <td>{d.direction}</td>
                    <td>{d.outcome}</td>
                    <td>{d.h4_regime}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="card">
          <h2 className="panel-title">Risk Events ({riskEvents.length})</h2>
          {riskEvents.length === 0 ? (
            <p className="muted">No risk events recorded yet.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Symbol</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {riskEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td>{ev.event_type}</td>
                    <td>{ev.symbol}</td>
                    <td>{ev.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </div>
  );
}
