import { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, formatRelativeTime } from "./api";
import { GatewayTopology3D } from "./components/GatewayTopology3D";
import { Badge, Button, CodeBlock, EmptyState, Modal, SkeletonRows, ToastStack } from "./components/UI";
import {
  ChatResponse,
  EvalDataset,
  EvalRun,
  Metrics,
  MockOrder,
  PromptTemplate,
  PromptVersion,
  RefundResolveResponse,
  Tab,
  ToastMessage,
  TraceItem,
} from "./types";

const NAV_ITEMS: Array<{ id: Tab; label: string; short: string }> = [
  { id: "gateway", label: "Gateway Playground", short: "GW" },
  { id: "observability", label: "Observability", short: "OB" },
  { id: "prompts", label: "Prompt Registry", short: "PR" },
  { id: "evals", label: "Evaluation Runner", short: "EV" },
  { id: "refund", label: "Refund Agent", short: "RF" },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("gateway");
  const [collapsed, setCollapsed] = useState(false);
  const [apiKey, setApiKey] = useState(() => localStorage.getItem("tomato_api_key") || "");
  const [showKey, setShowKey] = useState(false);
  const [health, setHealth] = useState<"checking" | "ready" | "error">("checking");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [busy, setBusy] = useState(false);

  // Gateway state
  const [model, setModel] = useState("auto");
  const [prompt, setPrompt] = useState("Explain circuit breakers in 2 sentences.");
  const [chatResp, setChatResp] = useState<ChatResponse | null>(null);
  const [chatLatencyMs, setChatLatencyMs] = useState<number | null>(null);

  // Observability state
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [traceFilter, setTraceFilter] = useState("");
  const [expandedTraceId, setExpandedTraceId] = useState<number | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(false);

  // Prompts state
  const [promptName, setPromptName] = useState("refund-summary");
  const [promptContent, setPromptContent] = useState("Summarize refund for {{input}}");
  const [promptVars, setPromptVars] = useState("input");
  const [promptsList, setPromptsList] = useState<PromptTemplate[]>([]);
  const [selectedPrompt, setSelectedPrompt] = useState<string>("refund-summary");
  const [versions, setVersions] = useState<PromptVersion[]>([]);
  const [promoteTarget, setPromoteTarget] = useState<number | null>(null);

  // Evals state
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [evalRuns, setEvalRuns] = useState<EvalRun[]>([]);
  const [versionA, setVersionA] = useState(1);
  const [versionB, setVersionB] = useState(2);
  const [modelA, setModelA] = useState("mock-fast");
  const [modelB, setModelB] = useState("mock-strong");

  // Refund agent state
  const [orderId, setOrderId] = useState("ORD-100");
  const [refundReason, setRefundReason] = useState("spoiled");
  const [orderDetails, setOrderDetails] = useState<MockOrder | null>(null);
  const [refundResult, setRefundResult] = useState<RefundResolveResponse | null>(null);

  const pushToast = useCallback((type: ToastMessage["type"], text: string) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [...prev, { id, type, text }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 3200);
  }, []);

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

  const callApi = useCallback(
    async <T,>(url: string, init: RequestInit = {}): Promise<T> => {
      setErrorBanner(null);
      return apiFetch<T>(url, apiKey, init, () => setApiKey(""));
    },
    [apiKey]
  );

  async function createDemoTeam() {
    setBusy(true);
    try {
      const data = await callApi<{ api_key: string }>("/v1/eval/teams", {
        method: "POST",
        body: JSON.stringify({
          name: `demo-team-${Date.now()}`,
          rpm_limit: 60,
          budget_inr: 500,
          token_budget: 100000,
        }),
      });
      setApiKey(data.api_key);
      pushToast("success", "Demo team created and API key activated.");
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setErrorBanner(msg);
      pushToast("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function runChat() {
    if (!prompt.trim()) {
      setErrorBanner("Prompt cannot be empty.");
      return;
    }
    setBusy(true);
    const t0 = performance.now();
    try {
      const data = await callApi<ChatResponse>("/v1/chat/completions", {
        method: "POST",
        body: JSON.stringify({ model, messages: [{ role: "user", content: prompt }] }),
      });
      setChatResp(data);
      setChatLatencyMs(Math.round(performance.now() - t0));
      pushToast("success", "Completion received.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const loadObservability = useCallback(async () => {
    setBusy(true);
    try {
      const [m, t] = await Promise.all([
        callApi<Metrics>("/v1/observability/metrics"),
        callApi<TraceItem[]>("/v1/observability/traces?limit=25"),
      ]);
      setMetrics(m);
      setTraces(t);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }, [callApi]);

  useEffect(() => {
    if (!autoRefresh || tab !== "observability") return;
    const id = setInterval(() => void loadObservability(), 5000);
    return () => clearInterval(id);
  }, [autoRefresh, tab, loadObservability]);

  const loadPrompts = useCallback(async () => {
    try {
      const list = await callApi<PromptTemplate[]>("/v1/prompts");
      setPromptsList(list);
      if (selectedPrompt) {
        const vers = await callApi<PromptVersion[]>(`/v1/prompts/${selectedPrompt}/versions`).catch(() => []);
        setVersions(vers);
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    }
  }, [callApi, selectedPrompt]);

  async function createPrompt() {
    if (!promptName.trim() || !promptContent.trim()) {
      setErrorBanner("Prompt name and content are required.");
      return;
    }
    setBusy(true);
    try {
      await callApi("/v1/prompts", {
        method: "POST",
        body: JSON.stringify({
          name: promptName.trim(),
          content: promptContent,
          variables: promptVars
            .split(",")
            .map((v) => v.trim())
            .filter(Boolean),
          created_by: "console-user",
        }),
      });
      setSelectedPrompt(promptName.trim());
      await loadPrompts();
      pushToast("success", `Created new version for '${promptName.trim()}'.`);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function confirmPromote() {
    if (promoteTarget === null || !selectedPrompt) return;
    setBusy(true);
    try {
      await callApi(`/v1/prompts/${selectedPrompt}/versions/${promoteTarget}/promote`, {
        method: "POST",
        body: JSON.stringify({ promoted_by: "console-user" }),
      });
      setPromoteTarget(null);
      await loadPrompts();
      pushToast("success", `Promoted ${selectedPrompt} v${promoteTarget} to active.`);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const loadEvals = useCallback(async () => {
    try {
      const [ds, runs] = await Promise.all([
        callApi<EvalDataset[]>("/v1/evals/datasets"),
        callApi<EvalRun[]>("/v1/evals/runs"),
      ]);
      setDatasets(ds);
      setEvalRuns(runs);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    }
  }, [callApi]);

  async function runComparisonEval() {
    setBusy(true);
    try {
      const ds = await callApi<EvalDataset>("/v1/evals/datasets", {
        method: "POST",
        body: JSON.stringify({
          name: `ds-${Date.now()}`,
          items: [
            { input: "hello", expected: "mock" },
            { input: "refund", expected: "refund" },
          ],
        }),
      });
      await callApi<EvalRun>("/v1/evals/runs", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: ds.id,
          prompt_name: selectedPrompt || promptName,
          version_a: versionA,
          version_b: versionB,
          model_a: modelA,
          model_b: modelB,
        }),
      });
      await loadEvals();
      pushToast("success", "Evaluation comparison completed.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function seedDemoOrders() {
    setBusy(true);
    try {
      await callApi("/v1/agents/refund/orders/seed", { method: "POST" });
      const ord = await callApi<MockOrder>(`/v1/agents/refund/orders/${orderId}`).catch(() => null);
      setOrderDetails(ord);
      pushToast("success", "Demo orders ORD-100 & ORD-101 seeded.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function lookupOrder() {
    setBusy(true);
    try {
      const ord = await callApi<MockOrder>(`/v1/agents/refund/orders/${orderId}`);
      setOrderDetails(ord);
    } catch (err) {
      setOrderDetails(null);
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function resolveRefund() {
    setBusy(true);
    try {
      const res = await callApi<RefundResolveResponse>("/v1/agents/refund/resolve", {
        method: "POST",
        body: JSON.stringify({ order_id: orderId, reason: refundReason }),
      });
      setRefundResult(res);
      pushToast("success", `Refund ${res.status.toUpperCase()} for ${res.order_id}.`);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const filteredTraces = useMemo(() => {
    const q = traceFilter.trim().toLowerCase();
    if (!q) return traces;
    return traces.filter(
      (t) =>
        t.request_id.toLowerCase().includes(q) ||
        t.route.toLowerCase().includes(q) ||
        t.model.toLowerCase().includes(q) ||
        t.status.toLowerCase().includes(q)
    );
  }, [traces, traceFilter]);

  const quotaPct = metrics
    ? Math.min(100, (metrics.real_calls_used / Math.max(1, metrics.real_calls_used + metrics.real_calls_remaining)) * 100)
    : 0;

  return (
    <div className={`layout ${collapsed ? "collapsed" : ""}`}>
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="brand">
          <div className="brand-left">
            <span className="brand-dot" />
            {!collapsed && <h1>Tomato AI</h1>}
          </div>
          <Button
            variant="secondary"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            style={{ padding: "4px 8px", fontSize: 12 }}
          >
            {collapsed ? "»" : "«"}
          </Button>
        </div>

        {NAV_ITEMS.map((item) => (
          <button
            key={item.id}
            className={`nav-btn ${tab === item.id ? "active" : ""}`}
            onClick={() => {
              setTab(item.id);
              if (item.id === "observability") void loadObservability();
              if (item.id === "prompts") void loadPrompts();
              if (item.id === "evals") void loadEvals();
            }}
          >
            <span>{collapsed ? item.short : item.label}</span>
          </button>
        ))}
      </aside>

      <main className="main">
        <header className="topbar">
          <div className="row">
            <span
              onClick={checkHealth}
              style={{ cursor: "pointer" }}
              title="Click to re-check backend readiness"
            >
              <Badge tone={health === "ready" ? "green" : health === "checking" ? "amber" : "red"}>
                {health === "ready" ? "Backend Ready" : health === "checking" ? "Checking..." : "Backend Offline"}
              </Badge>
            </span>
            <Badge tone="amber">Mock Mode Default</Badge>
          </div>

          <div className="topbar-right">
            <Button variant="secondary" onClick={createDemoTeam} loading={busy}>
              Create Demo Team
            </Button>
            <input
              aria-label="Bearer API Key"
              type={showKey ? "text" : "password"}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Paste Bearer API Key"
              style={{ width: 200 }}
            />
            <Button variant="secondary" onClick={() => setShowKey((s) => !s)} aria-label="Toggle API key visibility">
              {showKey ? "Hide" : "Show"}
            </Button>
          </div>
        </header>

        <section className="content">
          {errorBanner && (
            <div className="card" style={{ borderColor: "var(--accent)", background: "var(--accent-soft)" }} role="alert">
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span>{errorBanner}</span>
                <Button variant="secondary" onClick={() => setErrorBanner(null)}>
                  Dismiss
                </Button>
              </div>
            </div>
          )}

          {!apiKey.trim() && (
            <EmptyState
              title="Connect your Tomato AI Team"
              description="No API key is configured. Create a temporary demo team in one click or paste an existing Bearer key above."
              action={
                <Button onClick={createDemoTeam} loading={busy}>
                  Create Demo Team
                </Button>
              }
            />
          )}

          {tab === "gateway" && (
            <>
              <GatewayTopology3D activePulse={busy} />
              <div className="card">
              <h2>OpenAI-Compatible Gateway Playground</h2>
              <div className="row" style={{ marginBottom: 12 }}>
                <select aria-label="Model selection" value={model} onChange={(e) => setModel(e.target.value)}>
                  <option value="auto">auto (Team Policy)</option>
                  <option value="mock-fast">mock-fast</option>
                  <option value="mock-strong">mock-strong</option>
                </select>
                <Button onClick={runChat} loading={busy}>
                  Send Completion
                </Button>
              </div>
              <textarea aria-label="Chat prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} />

              {chatResp && (
                <div style={{ marginTop: 16, display: "flex", flexDirection: "column", gap: 12 }}>
                  <div className="row">
                    <Badge tone="blue">Model: {chatResp.model}</Badge>
                    <Badge tone="green">Tokens: {chatResp.usage.total_tokens}</Badge>
                    {chatLatencyMs !== null && <Badge tone="amber">Latency: {chatLatencyMs} ms</Badge>}
                    <Badge tone="blue">ID: {chatResp.id}</Badge>
                  </div>
                  <div className="card" style={{ background: "var(--bg)" }}>
                    <p style={{ lineHeight: 1.6 }}>{chatResp.choices[0]?.message.content}</p>
                  </div>
                  <CodeBlock data={chatResp} />
                </div>
              )}
              </div>
            </>
          )}

          {tab === "observability" && (
            <>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <h2>Observability Dashboard</h2>
                <div className="row">
                  <label className="row" style={{ fontSize: 13, color: "var(--muted)" }}>
                    <input
                      type="checkbox"
                      checked={autoRefresh}
                      onChange={(e) => setAutoRefresh(e.target.checked)}
                    />
                    Auto-refresh (5s)
                  </label>
                  <Button variant="secondary" onClick={loadObservability} loading={busy}>
                    Refresh
                  </Button>
                </div>
              </div>

              {busy && !metrics ? (
                <SkeletonRows rows={4} />
              ) : metrics ? (
                <>
                  <div className="grid-4">
                    <div className="card">
                      <div className="kpi-label">Total Requests</div>
                      <div className="kpi-val">{new Intl.NumberFormat().format(metrics.total_requests)}</div>
                    </div>
                    <div className="card">
                      <div className="kpi-label">p50 / p95 Latency</div>
                      <div className="kpi-val">
                        {metrics.p50_latency_ms} / {metrics.p95_latency_ms} ms
                      </div>
                    </div>
                    <div className="card">
                      <div className="kpi-label">Error / Cache Hit Rate</div>
                      <div className="kpi-val">
                        {(metrics.error_rate * 100).toFixed(1)}% / {(metrics.cache_hit_rate * 100).toFixed(1)}%
                      </div>
                    </div>
                    <div className="card">
                      <div className="kpi-label">
                        Real-Call Quota ({metrics.real_calls_used} / {metrics.real_calls_used + metrics.real_calls_remaining})
                      </div>
                      <div className="progress-track">
                        <div className="progress-fill" style={{ width: `${quotaPct}%` }} />
                      </div>
                    </div>
                  </div>

                  <div className="grid-2">
                    <div className="card">
                      <h2>Provider Distribution</h2>
                      {Object.entries(metrics.provider_distribution).map(([prov, count]) => (
                        <div key={prov} style={{ marginBottom: 10 }}>
                          <div className="row" style={{ justifyContent: "space-between", fontSize: 13 }}>
                            <span>{prov}</span>
                            <span>{count}</span>
                          </div>
                          <div className="progress-track">
                            <div
                              className="progress-fill"
                              style={{ width: `${(count / Math.max(1, metrics.total_requests)) * 100}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                    <div className="card">
                      <h2>Spend & Tokens by Team</h2>
                      <CodeBlock
                        data={{
                          spend_inr: metrics.spend_by_team,
                          tokens: metrics.token_usage_by_team,
                        }}
                      />
                    </div>
                  </div>
                </>
              ) : null}

              <div className="card">
                <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
                  <h2 style={{ margin: 0 }}>Recent Redacted Traces</h2>
                  <input
                    aria-label="Filter traces"
                    value={traceFilter}
                    onChange={(e) => setTraceFilter(e.target.value)}
                    placeholder="Filter by route, model, status..."
                    style={{ width: 260 }}
                  />
                </div>
                <table>
                  <thead>
                    <tr>
                      <th>Request ID</th>
                      <th>Route</th>
                      <th>Provider / Model</th>
                      <th>Latency</th>
                      <th>Status</th>
                      <th>When</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredTraces.map((t) => (
                      <tr
                        key={t.id}
                        onClick={() => setExpandedTraceId(expandedTraceId === t.id ? null : t.id)}
                        style={{ cursor: "pointer" }}
                      >
                        <td>{t.request_id}</td>
                        <td>{t.route}</td>
                        <td>
                          {t.provider} / {t.model}
                        </td>
                        <td>{t.latency_ms} ms</td>
                        <td>
                          <Badge tone={t.status === "success" ? "green" : "red"}>{t.status}</Badge>
                        </td>
                        <td>{formatRelativeTime(t.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {expandedTraceId !== null && (
                  <div style={{ marginTop: 12 }}>
                    <CodeBlock data={traces.find((t) => t.id === expandedTraceId)} />
                  </div>
                )}
              </div>
            </>
          )}

          {tab === "prompts" && (
            <div className="grid-2">
              <div className="card">
                <h2>Create Prompt Version</h2>
                <div className="row" style={{ marginBottom: 10 }}>
                  <input
                    aria-label="Prompt name"
                    value={promptName}
                    onChange={(e) => setPromptName(e.target.value)}
                    placeholder="Prompt name"
                  />
                  <input
                    aria-label="Variables (comma-separated)"
                    value={promptVars}
                    onChange={(e) => setPromptVars(e.target.value)}
                    placeholder="Variables (e.g. input, tone)"
                  />
                </div>
                <textarea
                  aria-label="Prompt template content"
                  value={promptContent}
                  onChange={(e) => setPromptContent(e.target.value)}
                />
                <div style={{ marginTop: 10 }}>
                  <Button onClick={createPrompt} loading={busy}>
                    Create Version
                  </Button>
                </div>
              </div>

              <div className="card">
                <h2>Templates & Versions</h2>
                {promptsList.map((p) => (
                  <div key={p.name} className="row" style={{ justifyContent: "space-between", padding: "8px 0" }}>
                    <button
                      className="btn secondary"
                      onClick={() => {
                        setSelectedPrompt(p.name);
                        void loadPrompts();
                      }}
                    >
                      {p.name}
                    </button>
                    <Badge tone={p.active_version ? "green" : "amber"}>
                      {p.active_version ? `Active v${p.active_version}` : "Inactive"}
                    </Badge>
                  </div>
                ))}
                {versions.length > 0 && (
                  <div style={{ marginTop: 14 }}>
                    <div className="kpi-label">Versions for {selectedPrompt}</div>
                    {versions.map((v) => (
                      <div key={v.id} className="row" style={{ justifyContent: "space-between", padding: "6px 0" }}>
                        <span>
                          v{v.version} {v.promoted_by ? `(promoted by ${v.promoted_by})` : ""}
                        </span>
                        {!v.is_active && (
                          <Button variant="secondary" onClick={() => setPromoteTarget(v.version)}>
                            Promote
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "evals" && (
            <div className="card">
              <h2>Evaluation Runner (Mock-Only)</h2>
              <p className="kpi-label">Compares prompt versions without consuming real-provider quota.</p>
              <div className="row" style={{ marginTop: 10, marginBottom: 14 }}>
                <input
                  aria-label="Version A"
                  type="number"
                  min={1}
                  value={versionA}
                  onChange={(e) => setVersionA(Number(e.target.value))}
                  style={{ width: 80 }}
                />
                <select aria-label="Model A" value={modelA} onChange={(e) => setModelA(e.target.value)}>
                  <option value="mock-fast">mock-fast</option>
                  <option value="mock-strong">mock-strong</option>
                </select>
                <span>vs</span>
                <input
                  aria-label="Version B"
                  type="number"
                  min={1}
                  value={versionB}
                  onChange={(e) => setVersionB(Number(e.target.value))}
                  style={{ width: 80 }}
                />
                <select aria-label="Model B" value={modelB} onChange={(e) => setModelB(e.target.value)}>
                  <option value="mock-strong">mock-strong</option>
                  <option value="mock-fast">mock-fast</option>
                </select>
                <Button onClick={runComparisonEval} loading={busy}>
                  Run A/B Comparison
                </Button>
              </div>
              {evalRuns.length > 0 && <CodeBlock data={evalRuns[0]} />}
              {datasets.length > 0 && (
                <p className="kpi-label" style={{ marginTop: 10 }}>
                  Datasets: {datasets.length} | Total Runs: {evalRuns.length}
                </p>
              )}
            </div>
          )}

          {tab === "refund" && (
            <div className="card">
              <h2>Refund-Resolution Reference Agent</h2>
              <div className="row" style={{ marginBottom: 14 }}>
                <Button variant="secondary" onClick={seedDemoOrders} loading={busy}>
                  Seed Demo Orders
                </Button>
                <input
                  aria-label="Order ID"
                  value={orderId}
                  onChange={(e) => setOrderId(e.target.value)}
                  placeholder="Order ID (e.g. ORD-100)"
                />
                <Button variant="secondary" onClick={lookupOrder} loading={busy}>
                  Lookup Order
                </Button>
                <input
                  aria-label="Refund reason"
                  value={refundReason}
                  onChange={(e) => setRefundReason(e.target.value)}
                  placeholder="Reason"
                />
                <Button onClick={resolveRefund} loading={busy}>
                  Resolve Refund
                </Button>
              </div>

              {orderDetails && (
                <div className="card" style={{ background: "var(--bg)", marginBottom: 12 }}>
                  <div className="row">
                    <Badge tone="blue">{orderDetails.order_id}</Badge>
                    <span>{orderDetails.item_name}</span>
                    <span>₹{orderDetails.amount_inr}</span>
                    <Badge tone="amber">{orderDetails.status}</Badge>
                    <Badge tone={orderDetails.is_perishable ? "red" : "green"}>
                      {orderDetails.is_perishable ? "Perishable (2d window)" : "Non-perishable (14d window)"}
                    </Badge>
                  </div>
                </div>
              )}

              {refundResult && (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div className="row">
                    <Badge tone={refundResult.status === "approved" ? "green" : "red"}>
                      {refundResult.status.toUpperCase()}
                    </Badge>
                    <span>Refund: ₹{refundResult.refund_amount_inr}</span>
                    <Badge tone="blue">{refundResult.gateway_provider}</Badge>
                  </div>
                  <CodeBlock data={refundResult} />
                </div>
              )}
            </div>
          )}
        </section>
      </main>

      <Modal
        open={promoteTarget !== null}
        title="Confirm Prompt Promotion"
        onClose={() => setPromoteTarget(null)}
      >
        <p style={{ marginBottom: 16, color: "var(--muted)", fontSize: 13.5 }}>
          Promote <strong>{selectedPrompt}</strong> version <strong>v{promoteTarget}</strong> to active? This takes
          effect immediately without redeployment.
        </p>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <Button variant="secondary" onClick={() => setPromoteTarget(null)}>
            Cancel
          </Button>
          <Button onClick={confirmPromote} loading={busy}>
            Confirm Promote
          </Button>
        </div>
      </Modal>

      <ToastStack toasts={toasts} />
    </div>
  );
}
