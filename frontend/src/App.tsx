import { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, apiUrl, formatRelativeTime } from "./api";
import { GatewayTopology3D } from "./components/GatewayTopology3D";
import { Badge, Button, CodeBlock, EmptyState, Modal, SkeletonRows, ToastStack } from "./components/UI";
import {
  APIKeyItem,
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
  { id: "home", label: "Home", short: "HM" },
  { id: "gateway", label: "Playground", short: "PG" },
  { id: "keys", label: "API Keys", short: "KY" },
  { id: "observability", label: "Observability", short: "OB" },
  { id: "prompts", label: "Prompt Registry", short: "PR" },
  { id: "evals", label: "Evaluation Runner", short: "EV" },
  { id: "refund", label: "Refund Agent", short: "RF" },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("home");
  const [theme, setTheme] = useState<"dark" | "light">(
    () => (localStorage.getItem("tomato_theme") as "dark" | "light") || "dark"
  );
  const [jwtToken, setJwtToken] = useState(() => localStorage.getItem("tomato_jwt") || "");
  const [userEmail, setUserEmail] = useState(() => localStorage.getItem("tomato_user_email") || "");
  const [authMode, setAuthMode] = useState<"login" | "signup">("signup");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authName, setAuthName] = useState("");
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
  const [modelA, setModelA] = useState("openai/gpt-oss-120b");
  const [modelB, setModelB] = useState("gemini-4-hydrogen");

  // Refund agent state
  const [orderId, setOrderId] = useState("ORD-100");
  const [refundReason, setRefundReason] = useState("spoiled");
  const [orderDetails, setOrderDetails] = useState<MockOrder | null>(null);
  const [refundResult, setRefundResult] = useState<RefundResolveResponse | null>(null);

  // API Keys state
  const [apiKeys, setApiKeys] = useState<APIKeyItem[]>([]);
  const [expiryDays, setExpiryDays] = useState(30);
  const [newlyCreatedKey, setNewlyCreatedKey] = useState<string | null>(null);

  const pushToast = useCallback((type: ToastMessage["type"], text: string) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [...prev, { id, type, text }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 3200);
  }, []);

  useEffect(() => {
    localStorage.setItem("tomato_api_key", apiKey);
  }, [apiKey]);

  useEffect(() => {
    localStorage.setItem("tomato_theme", theme);
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    localStorage.setItem("tomato_jwt", jwtToken);
    localStorage.setItem("tomato_user_email", userEmail);
  }, [jwtToken, userEmail]);

  async function handleAuthSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrorBanner(null);
    setBusy(true);
    try {
      const endpoint = authMode === "signup" ? "/v1/auth/signup" : "/v1/auth/login";
      const payload =
        authMode === "signup"
          ? { email: authEmail, password: authPassword, full_name: authName }
          : { email: authEmail, password: authPassword };
      const res = await fetch(apiUrl(endpoint), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || data.error || `HTTP ${res.status}`);
      }
      setJwtToken(data.access_token);
      setUserEmail(data.user.email);
      if (data.api_key) {
        setApiKey(data.api_key);
      }
      setTab("home");
      pushToast("success", authMode === "signup" ? "Account created & API key provisioned!" : "Signed in.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  function handleSignOut() {
    setJwtToken("");
    setUserEmail("");
    setApiKey("");
    setErrorBanner(null);
  }

  const checkHealth = useCallback(() => {
    fetch(apiUrl("/health/ready"))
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

  if (false && !jwtToken) {
    return (
      <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 20 }}>
        <div className="card" style={{ maxWidth: 420, width: "100%", padding: 28 }}>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 18 }}>
            <div className="row">
              <span className="brand-dot" />
              <h1 style={{ fontSize: 18, fontWeight: 700 }}>Tomato AI Platform</h1>
            </div>
            <Button
              variant="secondary"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              style={{ padding: "4px 10px", fontSize: 12 }}
            >
              {theme === "dark" ? "Light" : "Dark"}
            </Button>
          </div>
          <h2 style={{ marginBottom: 6 }}>{authMode === "signup" ? "Create your account" : "Sign in to Tomato AI"}</h2>
          <p className="kpi-label" style={{ marginBottom: 18 }}>
            {authMode === "signup"
              ? "Sign up to automatically provision your workspace & Bearer API key."
              : "Enter your credentials to access the LLM Gateway console."}
          </p>
          {errorBanner && (
            <div className="card" style={{ borderColor: "var(--accent)", background: "var(--accent-soft)", marginBottom: 14, padding: 10 }}>
              <span style={{ fontSize: 13 }}>{errorBanner}</span>
            </div>
          )}
          <form onSubmit={handleAuthSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {authMode === "signup" && (
              <input
                aria-label="Full Name"
                required
                value={authName}
                onChange={(e) => setAuthName(e.target.value)}
                placeholder="Full Name (e.g. Praveen Kumar)"
              />
            )}
            <input
              aria-label="Email"
              type="email"
              required
              value={authEmail}
              onChange={(e) => setAuthEmail(e.target.value)}
              placeholder="you@company.com"
            />
            <input
              aria-label="Password"
              type="password"
              required
              minLength={6}
              value={authPassword}
              onChange={(e) => setAuthPassword(e.target.value)}
              placeholder="Password (min 6 chars)"
            />
            <Button type="submit" loading={busy} style={{ justifyContent: "center" }}>
              {authMode === "signup" ? "Create Account & Continue" : "Sign In"}
            </Button>
          </form>
          <div style={{ marginTop: 16, textAlign: "center" }}>
            <button
              className="btn secondary"
              type="button"
              onClick={() => {
                setErrorBanner(null);
                setAuthMode((m) => (m === "signup" ? "login" : "signup"));
              }}
              style={{ width: "100%", justifyContent: "center" }}
            >
              {authMode === "signup" ? "Already have an account? Sign In" : "Need an account? Sign Up"}
            </button>
          </div>
        </div>
        <ToastStack toasts={toasts} />
      </div>
    );
  }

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
        <header className="topbar" style={{ justifyContent: "flex-end" }}>
          <div className="topbar-right">
            <Button
              variant="secondary"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
              aria-label="Toggle light or dark theme"
              title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
            >
              {theme === "dark" ? "☀️" : "🌙"}
            </Button>
            <Button variant="secondary" onClick={() => setTab("keys")}>
              🔑 Generate API Key
            </Button>
            <Button variant="secondary" onClick={handleSignOut} title={userEmail}>
              Sign Out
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
              title="Get Your API Key"
              description="Generate a scoped Bearer API key with expiration in the API Keys section."
              action={
                <Button onClick={() => setTab("keys")}>
                  🔑 Generate API Key
                </Button>
              }
            />
          )}

          {tab === "home" && (
            <>
              <div className="card" style={{ padding: "28px 24px" }}>
                <Badge tone="red">Enterprise LLM Gateway</Badge>
                <h2 style={{ fontSize: 28, marginTop: 12, marginBottom: 10, letterSpacing: "-0.02em" }}>
                  Route, Govern, and Observe Every LLM Call in One Place
                </h2>
                <p style={{ color: "var(--muted)", maxWidth: 720, lineHeight: 1.6, marginBottom: 18 }}>
                  Tomato AI Platform sits between your client applications and LLM providers (Gemini, Groq) to
                  enforce tenant budgets, semantic caching, PII redaction, prompt versioning, offline evaluations, and
                  real-time observability.
                </p>
                <div className="row">
                  <Button onClick={() => setTab("gateway")}>Open Playground</Button>
                  <Button variant="secondary" onClick={() => setTab("keys")}>
                    🔑 Generate API Key
                  </Button>
                </div>
              </div>

              <GatewayTopology3D activePulse={busy} />

              <div className="grid-4">
                <div className="card">
                  <h2>Policy Routing & Resilience</h2>
                  <p className="kpi-label">Automatic model selection, circuit breakers, and chaos-tested fallbacks.</p>
                </div>
                <div className="card">
                  <h2>Guardrails & Semantic Cache</h2>
                  <p className="kpi-label">PII redaction, blocked-topic filtering, and tenant-isolated caching.</p>
                </div>
                <div className="card">
                  <h2>Prompts & Mock Evals</h2>
                  <p className="kpi-label">Versioned prompt registry with live promotion and zero-quota A/B evals.</p>
                </div>
                <div className="card">
                  <h2>Async Observability</h2>
                  <p className="kpi-label">Non-blocking trace pipeline, p50/p95 latency, and team spend metrics.</p>
                </div>
              </div>
            </>
          )}

          {tab === "gateway" && (
            <>
              <GatewayTopology3D activePulse={busy} />
              <div className="card">
              <h2>OpenAI-Compatible Gateway Playground</h2>
              <div className="row" style={{ marginBottom: 12 }}>
                <select aria-label="Model selection" value={model} onChange={(e) => setModel(e.target.value)}>
                  <option value="auto">auto (Team Policy)</option>
                  <option value="openai/gpt-oss-120b">Groq — openai/gpt-oss-120b</option>
                  <option value="gemini-4-hydrogen">Gemini — gemini-4-hydrogen</option>
                  <option value="command-a-03-2025">Cohere — command-a-03-2025</option>
                </select>
                <Button onClick={runChat} loading={busy}>
                  Send Completion
                </Button>
              </div>
              <textarea aria-label="Chat prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} />

              {busy && (
                <div className="card" style={{ marginTop: 14, background: "var(--bg)" }}>
                  <div className="row" style={{ marginBottom: 10 }}>
                    <span className="spinner" aria-hidden="true" />
                    <span className="kpi-label" style={{ margin: 0 }}>Generating response from {model}...</span>
                  </div>
                  <SkeletonRows rows={3} />
                </div>
              )}

              {chatResp && !busy && (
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
                      {Object.keys(metrics.spend_by_team).length === 0 ? (
                        <p className="kpi-label">No spend recorded yet.</p>
                      ) : (
                        <table>
                          <thead>
                            <tr>
                              <th>Team</th>
                              <th>Spend (INR)</th>
                              <th>Tokens</th>
                            </tr>
                          </thead>
                          <tbody>
                            {Object.entries(metrics.spend_by_team).map(([teamId, spend]) => (
                              <tr key={teamId}>
                                <td title={teamId}>{teamId.slice(0, 8)}…</td>
                                <td>₹{spend.toFixed(4)}</td>
                                <td>{metrics.token_usage_by_team[teamId] ?? 0}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      )}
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
                <h2>Create / Update Prompt</h2>
                <p className="kpi-label" style={{ marginBottom: 12 }}>
                  Create a new immutable version without affecting the currently active version.
                </p>
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <input
                    aria-label="Prompt name"
                    value={promptName}
                    onChange={(e) => setPromptName(e.target.value)}
                    placeholder="Prompt name (e.g. refund-summary)"
                  />
                  <input
                    aria-label="Variables (comma-separated)"
                    value={promptVars}
                    onChange={(e) => setPromptVars(e.target.value)}
                    placeholder="Variables (e.g. input, tone)"
                  />
                  <textarea
                    aria-label="Prompt template content"
                    value={promptContent}
                    onChange={(e) => setPromptContent(e.target.value)}
                    placeholder="Write your prompt template with {{variables}}..."
                  />
                  <div>
                    <Button onClick={createPrompt} loading={busy}>
                      Save New Version
                    </Button>
                  </div>
                </div>
              </div>

              <div className="card">
                <div className="row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
                  <h2 style={{ margin: 0 }}>Prompt Templates & Versions</h2>
                  <Button variant="secondary" onClick={loadPrompts} style={{ padding: "4px 10px", fontSize: 12 }}>
                    Refresh
                  </Button>
                </div>
                {promptsList.length === 0 ? (
                  <p className="kpi-label">No prompts yet. Create your first version on the left.</p>
                ) : (
                  <div className="row" style={{ marginBottom: 14 }}>
                    {promptsList.map((p) => (
                      <Button
                        key={p.name}
                        variant={selectedPrompt === p.name ? "primary" : "secondary"}
                        onClick={() => {
                          setSelectedPrompt(p.name);
                          void loadPrompts();
                        }}
                        style={{ padding: "6px 12px", fontSize: 12.5 }}
                      >
                        {p.name} {p.active_version ? `(v${p.active_version})` : ""}
                      </Button>
                    ))}
                  </div>
                )}

                {versions.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    {versions.map((v) => (
                      <div
                        key={v.id}
                        className="card"
                        style={{
                          background: "var(--bg)",
                          padding: 12,
                          borderColor: v.is_active ? "var(--green)" : "var(--border)",
                        }}
                      >
                        <div className="row" style={{ justifyContent: "space-between", marginBottom: 6 }}>
                          <div className="row">
                            <strong>v{v.version}</strong>
                            {v.is_active ? (
                              <Badge tone="green">Active</Badge>
                            ) : (
                              <Badge tone="amber">Inactive</Badge>
                            )}
                            {v.promoted_by && (
                              <span className="kpi-label" style={{ margin: 0 }}>
                                promoted by {v.promoted_by}
                              </span>
                            )}
                          </div>
                          {!v.is_active && (
                            <Button
                              variant="secondary"
                              onClick={() => setPromoteTarget(v.version)}
                              style={{ padding: "4px 10px", fontSize: 12 }}
                            >
                              Promote
                            </Button>
                          )}
                        </div>
                        <pre className="code-block" style={{ padding: 8, fontSize: 12 }}>
                          {v.content}
                        </pre>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "evals" && (
            <div className="card">
              <h2>Evaluation Runner</h2>
              <p className="kpi-label">Compare prompt versions and models side-by-side.</p>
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
                  <option value="openai/gpt-oss-120b">Groq — openai/gpt-oss-120b</option>
                  <option value="gemini-4-hydrogen">Gemini — gemini-4-hydrogen</option>
                  <option value="command-a-03-2025">Cohere — command-a-03-2025</option>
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
                  <option value="gemini-4-hydrogen">Gemini — gemini-4-hydrogen</option>
                  <option value="command-a-03-2025">Cohere — command-a-03-2025</option>
                  <option value="openai/gpt-oss-120b">Groq — openai/gpt-oss-120b</option>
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

          {tab === "keys" && (
            <div className="card">
              <h2>API Keys & Expiry</h2>
              <p className="kpi-label" style={{ marginBottom: 12 }}>
                Generate scoped Bearer API keys with automatic expiration and revoke old keys anytime.
              </p>
              <div className="row" style={{ marginBottom: 16 }}>
                <select
                  aria-label="Key expiration"
                  value={expiryDays}
                  onChange={(e) => setExpiryDays(Number(e.target.value))}
                >
                  <option value={7}>Expires in 7 days</option>
                  <option value={30}>Expires in 30 days</option>
                  <option value={90}>Expires in 90 days</option>
                </select>
                <Button
                  loading={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      if (jwtToken) {
                        const res = await apiFetch<{ raw_key: string }>("/v1/auth/keys", jwtToken, {
                          method: "POST",
                          body: JSON.stringify({ expires_in_days: expiryDays }),
                        });
                        setNewlyCreatedKey(res.raw_key);
                        setApiKey(res.raw_key);
                        const list = await apiFetch<APIKeyItem[]>("/v1/auth/keys", jwtToken);
                        setApiKeys(list);
                      } else {
                        const res = await apiFetch<{ api_key: string }>("/api/eval/team", "", {
                          method: "POST",
                          body: JSON.stringify({ rpm: 60, budget_inr: 1000 }),
                        });
                        setNewlyCreatedKey(res.api_key);
                        setApiKey(res.api_key);
                      }
                      pushToast("success", "New API key generated & activated.");
                    } catch (err) {
                      setErrorBanner(err instanceof Error ? err.message : String(err));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  Generate API Key
                </Button>
                <Button
                  variant="secondary"
                  loading={busy}
                  onClick={async () => {
                    const list = await apiFetch<APIKeyItem[]>("/v1/auth/keys", jwtToken).catch(() => []);
                    setApiKeys(list);
                  }}
                >
                  Refresh Keys
                </Button>
              </div>
              {newlyCreatedKey && (
                <div style={{ marginBottom: 16 }}>
                  <div className="kpi-label">New Key (copy now — shown once):</div>
                  <CodeBlock data={newlyCreatedKey} label="Copy Key" />
                </div>
              )}
              <table>
                <thead>
                  <tr>
                    <th>Prefix</th>
                    <th>Status</th>
                    <th>Expires</th>
                    <th>Created</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {apiKeys.map((k) => (
                    <tr key={k.id}>
                      <td>{k.key_prefix}...</td>
                      <td>
                        <Badge tone={k.is_active ? "green" : "red"}>{k.is_active ? "Active" : "Revoked"}</Badge>
                      </td>
                      <td>{k.expires_at ? formatRelativeTime(k.expires_at) : "Never"}</td>
                      <td>{formatRelativeTime(k.created_at)}</td>
                      <td>
                        {k.is_active && (
                          <Button
                            variant="secondary"
                            onClick={async () => {
                              await apiFetch(`/v1/auth/keys/${k.id}`, jwtToken, { method: "DELETE" });
                              const list = await apiFetch<APIKeyItem[]>("/v1/auth/keys", jwtToken);
                              setApiKeys(list);
                              pushToast("info", "API key revoked.");
                            }}
                          >
                            Revoke
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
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
