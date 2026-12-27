import { useCallback, useEffect, useState } from "react";

type Tab = "gateway" | "observability" | "prompts" | "evals" | "refund";

interface Metrics {
  total_requests: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  error_rate: number;
  cache_hit_rate: number;
  real_calls_used: number;
  real_calls_remaining: number;
  spend_by_team: Record<string, number>;
  token_usage_by_team: Record<string, number>;
  provider_distribution: Record<string, number>;
}

interface TraceItem {
  id: number;
  request_id: string;
  route: string;
  provider: string;
  model: string;
  latency_ms: number;
  status: string;
  redacted_prompt_preview: string | null;
}

export default function App() {
  const [tab, setTab] = useState<Tab>("gateway");
  const [apiKey, setApiKey] = useState(() => localStorage.getItem("tomato_api_key") || "");
  const [health, setHealth] = useState<"checking" | "ready" | "error">("checking");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Gateway state
  const [model, setModel] = useState("auto");
  const [prompt, setPrompt] = useState("Explain circuit breakers in 2 sentences.");
  const [chatOutput, setChatOutput] = useState("");

  // Observability state
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [traces, setTraces] = useState<TraceItem[]>([]);

  // Prompts state
  const [promptName, setPromptName] = useState("refund-summary");
  const [promptContent, setPromptContent] = useState("Summarize refund for {{input}}");
  const [promptsList, setPromptsList] = useState<
    Array<{ name: string; active_version: number | null }>
  >([]);

  // Evals state
  const [versionA, setVersionA] = useState(1);
  const [versionB, setVersionB] = useState(2);
  const [evalResult, setEvalResult] = useState("");

  // Refund agent state
  const [orderId, setOrderId] = useState("ORD-100");
  const [refundReason, setRefundReason] = useState("spoiled");
  const [refundResult, setRefundResult] = useState("");

  useEffect(() => {
    localStorage.setItem("tomato_api_key", apiKey);
  }, [apiKey]);

  const checkHealth = useCallback(() => {
    fetch("/health/ready")
      .then((r) => setHealth(r.ok ? "ready" : "error"))
      .catch(() => setHealth("error"));
  }, []);

  useEffect(() => {
    checkHealth();
    const id = setInterval(checkHealth, 15000);
    return () => clearInterval(id);
  }, [checkHealth]);

  async function apiFetch<T>(url: string, init: RequestInit = {}): Promise<T> {
    setErrorBanner(null);
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(init.headers as Record<string, string> | undefined),
    };
    if (apiKey.trim()) {
      headers.Authorization = `Bearer ${apiKey.trim()}`;
    }
    const res = await fetch(url, { ...init, headers });
    if (res.status === 401) {
      setApiKey("");
      throw new Error("401 Unauthorized: API key missing or invalid. Click 'Create Demo Team' or paste a valid key.");
    }
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      const msg = body.detail || body.error || `HTTP ${res.status}`;
      throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    }
    return (await res.json()) as T;
  }

  async function createDemoTeam() {
    setBusy(true);
    try {
      const data = await apiFetch<{ api_key: string }>("/v1/eval/teams", {
        method: "POST",
        body: JSON.stringify({
          name: `demo-team-${Date.now()}`,
          rpm_limit: 60,
          budget_inr: 500,
          token_budget: 100000,
        }),
      });
      setApiKey(data.api_key);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function runChat() {
    setBusy(true);
    setChatOutput("");
    try {
      const data = await apiFetch<unknown>("/v1/chat/completions", {
        method: "POST",
        body: JSON.stringify({
          model,
          messages: [{ role: "user", content: prompt }],
        }),
      });
      setChatOutput(JSON.stringify(data, null, 2));
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function loadObservability() {
    setBusy(true);
    try {
      const [m, t] = await Promise.all([
        apiFetch<Metrics>("/v1/observability/metrics"),
        apiFetch<TraceItem[]>("/v1/observability/traces?limit=15"),
      ]);
      setMetrics(m);
      setTraces(t);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function createPrompt() {
    setBusy(true);
    try {
      await apiFetch("/v1/prompts", {
        method: "POST",
        body: JSON.stringify({
          name: promptName,
          content: promptContent,
          variables: ["input"],
          created_by: "console-user",
        }),
      });
      const list = await apiFetch<Array<{ name: string; active_version: number | null }>>("/v1/prompts");
      setPromptsList(list);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function promoteLatest(name: string) {
    setBusy(true);
    try {
      const versions = await apiFetch<Array<{ version: number }>>(`/v1/prompts/${name}/versions`);
      const latest = versions[versions.length - 1];
      if (!latest) return;
      await apiFetch(`/v1/prompts/${name}/versions/${latest.version}/promote`, {
        method: "POST",
        body: JSON.stringify({ promoted_by: "console-user" }),
      });
      const list = await apiFetch<Array<{ name: string; active_version: number | null }>>("/v1/prompts");
      setPromptsList(list);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function runQuickEval() {
    setBusy(true);
    try {
      const ds = await apiFetch<{ id: number }>("/v1/evals/datasets", {
        method: "POST",
        body: JSON.stringify({
          name: `ds-${Date.now()}`,
          items: [
            { input: "hello", expected: "mock" },
            { input: "refund", expected: "refund" },
          ],
        }),
      });
      const run = await apiFetch<unknown>("/v1/evals/runs", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: ds.id,
          prompt_name: promptName,
          version_a: versionA,
          version_b: versionB,
          model_a: "mock-fast",
          model_b: "mock-strong",
        }),
      });
      setEvalResult(JSON.stringify(run, null, 2));
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function seedDemoOrders() {
    setBusy(true);
    try {
      const res = await apiFetch<{ seeded_orders: string[] }>("/v1/agents/refund/orders/seed", {
        method: "POST",
      });
      setRefundResult(JSON.stringify(res, null, 2));
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function resolveRefund() {
    setBusy(true);
    try {
      const res = await apiFetch<unknown>("/v1/agents/refund/resolve", {
        method: "POST",
        body: JSON.stringify({ order_id: orderId, reason: refundReason }),
      });
      setRefundResult(JSON.stringify(res, null, 2));
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-dot" />
          <h1>Tomato AI Platform</h1>
        </div>
        <button className={`nav-btn ${tab === "gateway" ? "active" : ""}`} onClick={() => setTab("gateway")}>
          Gateway Playground
        </button>
        <button
          className={`nav-btn ${tab === "observability" ? "active" : ""}`}
          onClick={() => {
            setTab("observability");
            void loadObservability();
          }}
        >
          Observability & Metrics
        </button>
        <button className={`nav-btn ${tab === "prompts" ? "active" : ""}`} onClick={() => setTab("prompts")}>
          Prompt Registry
        </button>
        <button className={`nav-btn ${tab === "evals" ? "active" : ""}`} onClick={() => setTab("evals")}>
          Evaluation Runner
        </button>
        <button className={`nav-btn ${tab === "refund" ? "active" : ""}`} onClick={() => setTab("refund")}>
          Refund Agent
        </button>
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="row">
            <span
              className={`badge ${health === "ready" ? "green" : health === "checking" ? "amber" : "red"}`}
              onClick={checkHealth}
              style={{ cursor: "pointer" }}
              title="Click to re-check backend health"
            >
              {health === "ready" ? "Backend Ready" : health === "checking" ? "Checking..." : "Backend Offline"}
            </span>
            <span className="badge amber">Mock Mode Default</span>
          </div>
          <div className="topbar-right">
            <button className="btn secondary" onClick={createDemoTeam} disabled={busy}>
              Create Demo Team
            </button>
            <label htmlFor="api-key" className="kpi-label" style={{ margin: 0 }}>
              API Key
            </label>
            <input
              id="api-key"
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Paste Bearer API Key"
              style={{ width: 220 }}
            />
          </div>
        </header>

        <section className="content">
          {errorBanner && (
            <div className="card" style={{ borderColor: "var(--accent)", background: "var(--accent-soft)" }}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span>{errorBanner}</span>
                <button className="btn secondary" onClick={() => setErrorBanner(null)}>
                  Dismiss
                </button>
              </div>
            </div>
          )}

          {tab === "gateway" && (
            <div className="card">
              <h2>OpenAI-Compatible Gateway Playground</h2>
              <div className="row" style={{ marginBottom: 12 }}>
                <select aria-label="Model selection" value={model} onChange={(e) => setModel(e.target.value)}>
                  <option value="auto">auto (Team Policy)</option>
                  <option value="mock-fast">mock-fast</option>
                  <option value="mock-strong">mock-strong</option>
                </select>
                <button className="btn" onClick={runChat} disabled={busy}>
                  {busy ? "Running..." : "Send Completion"}
                </button>
              </div>
              <textarea aria-label="Chat prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} />
              {chatOutput && <pre style={{ marginTop: 14 }}>{chatOutput}</pre>}
            </div>
          )}

          {tab === "observability" && (
            <>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <h2>Observability Dashboard</h2>
                <button className="btn secondary" onClick={loadObservability} disabled={busy}>
                  Refresh Metrics
                </button>
              </div>
              {metrics && (
                <>
                  <div className="grid-4">
                    <div className="card">
                      <div className="kpi-label">Total Requests</div>
                      <div className="kpi-val">{metrics.total_requests}</div>
                    </div>
                    <div className="card">
                      <div className="kpi-label">p50 / p95 Latency (ms)</div>
                      <div className="kpi-val">
                        {metrics.p50_latency_ms} / {metrics.p95_latency_ms}
                      </div>
                    </div>
                    <div className="card">
                      <div className="kpi-label">Error / Cache Hit Rate</div>
                      <div className="kpi-val">
                        {(metrics.error_rate * 100).toFixed(1)}% / {(metrics.cache_hit_rate * 100).toFixed(1)}%
                      </div>
                    </div>
                    <div className="card">
                      <div className="kpi-label">Real-Call Quota (Used / Rem)</div>
                      <div className="kpi-val">
                        {metrics.real_calls_used} / {metrics.real_calls_remaining}
                      </div>
                    </div>
                  </div>
                  <div className="grid-4">
                    <div className="card">
                      <div className="kpi-label">Spend by Team (INR)</div>
                      <pre>{JSON.stringify(metrics.spend_by_team, null, 2)}</pre>
                    </div>
                    <div className="card">
                      <div className="kpi-label">Tokens by Team</div>
                      <pre>{JSON.stringify(metrics.token_usage_by_team, null, 2)}</pre>
                    </div>
                    <div className="card">
                      <div className="kpi-label">Provider Distribution</div>
                      <pre>{JSON.stringify(metrics.provider_distribution, null, 2)}</pre>
                    </div>
                  </div>
                </>
              )}
              <div className="card">
                <h2>Recent Redacted Traces</h2>
                <table>
                  <thead>
                    <tr>
                      <th>Request ID</th>
                      <th>Route</th>
                      <th>Provider / Model</th>
                      <th>Latency (ms)</th>
                      <th>Status</th>
                      <th>Preview</th>
                    </tr>
                  </thead>
                  <tbody>
                    {traces.map((t) => (
                      <tr key={t.id}>
                        <td>{t.request_id}</td>
                        <td>{t.route}</td>
                        <td>
                          {t.provider} / {t.model}
                        </td>
                        <td>{t.latency_ms}</td>
                        <td>{t.status}</td>
                        <td>{t.redacted_prompt_preview ?? "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {tab === "prompts" && (
            <div className="card">
              <h2>Prompt Registry</h2>
              <div className="row" style={{ marginBottom: 12 }}>
                <input
                  aria-label="Prompt name"
                  value={promptName}
                  onChange={(e) => setPromptName(e.target.value)}
                  placeholder="Prompt name"
                />
                <button className="btn" onClick={createPrompt} disabled={busy}>
                  Create Version
                </button>
              </div>
              <textarea
                aria-label="Prompt template content"
                value={promptContent}
                onChange={(e) => setPromptContent(e.target.value)}
              />
              <div style={{ marginTop: 16 }}>
                {promptsList.map((p) => (
                  <div key={p.name} className="row" style={{ justifyContent: "space-between", padding: "8px 0" }}>
                    <span>
                      <strong>{p.name}</strong> — Active v{p.active_version ?? "none"}
                    </span>
                    <button className="btn secondary" onClick={() => promoteLatest(p.name)} disabled={busy}>
                      Promote Latest
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === "evals" && (
            <div className="card">
              <h2>Evaluation Runner (Mock-Only)</h2>
              <p className="kpi-label">Compares prompt versions without consuming real-provider quota.</p>
              <div className="row" style={{ marginTop: 10 }}>
                <input
                  aria-label="Version A"
                  type="number"
                  min={1}
                  value={versionA}
                  onChange={(e) => setVersionA(Number(e.target.value))}
                  style={{ width: 90 }}
                />
                <input
                  aria-label="Version B"
                  type="number"
                  min={1}
                  value={versionB}
                  onChange={(e) => setVersionB(Number(e.target.value))}
                  style={{ width: 90 }}
                />
                <button className="btn" onClick={runQuickEval} disabled={busy}>
                  Run Comparison
                </button>
              </div>
              {evalResult && <pre style={{ marginTop: 14 }}>{evalResult}</pre>}
            </div>
          )}

          {tab === "refund" && (
            <div className="card">
              <h2>Refund-Resolution Reference Agent</h2>
              <div className="row" style={{ marginBottom: 12 }}>
                <button className="btn secondary" onClick={seedDemoOrders} disabled={busy}>
                  Seed Demo Orders
                </button>
                <input
                  aria-label="Order ID"
                  value={orderId}
                  onChange={(e) => setOrderId(e.target.value)}
                  placeholder="Order ID"
                />
                <input
                  aria-label="Refund reason"
                  value={refundReason}
                  onChange={(e) => setRefundReason(e.target.value)}
                  placeholder="Reason"
                />
                <button className="btn" onClick={resolveRefund} disabled={busy}>
                  Resolve Refund
                </button>
              </div>
              {refundResult && <pre>{refundResult}</pre>}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
