import { useEffect, useState } from "react";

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
  const [apiKey, setApiKey] = useState(
    () => localStorage.getItem("tomato_api_key") || "tomato-dev-key"
  );
  const [health, setHealth] = useState<"checking" | "ready" | "error">("checking");

  // Gateway state
  const [model, setModel] = useState("auto");
  const [prompt, setPrompt] = useState("Explain circuit breakers in 2 sentences.");
  const [chatOutput, setChatOutput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);

  // Observability state
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [traces, setTraces] = useState<TraceItem[]>([]);

  // Prompts state
  const [promptName, setPromptName] = useState("refund-summary");
  const [promptContent, setPromptContent] = useState("Summarize refund for {{input}}");
  const [promptsList, setPromptsList] = useState<Array<{ name: string; active_version: number | null }>>([]);

  // Evals state
  const [evalResult, setEvalResult] = useState<string>("");

  // Refund agent state
  const [orderId, setOrderId] = useState("ORD-100");
  const [refundReason, setRefundReason] = useState("spoiled");
  const [refundResult, setRefundResult] = useState<string>("");

  useEffect(() => {
    localStorage.setItem("tomato_api_key", apiKey);
  }, [apiKey]);

  useEffect(() => {
    fetch("/health/ready")
      .then((r) => setHealth(r.ok ? "ready" : "error"))
      .catch(() => setHealth("error"));
  }, []);

  const authHeaders = {
    "Content-Type": "application/json",
    Authorization: `Bearer ${apiKey}`,
  };

  async function runChat() {
    setChatLoading(true);
    setChatOutput("");
    try {
      const res = await fetch("/v1/chat/completions", {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify({
          model,
          messages: [{ role: "user", content: prompt }],
        }),
      });
      const data = await res.json();
      setChatOutput(JSON.stringify(data, null, 2));
    } catch (err) {
      setChatOutput(String(err));
    } finally {
      setChatLoading(false);
    }
  }

  async function loadObservability() {
    const [mRes, tRes] = await Promise.all([
      fetch("/v1/observability/metrics", { headers: authHeaders }),
      fetch("/v1/observability/traces?limit=15", { headers: authHeaders }),
    ]);
    if (mRes.ok) setMetrics(await mRes.json());
    if (tRes.ok) setTraces(await tRes.json());
  }

  async function createPrompt() {
    await fetch("/v1/prompts", {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        name: promptName,
        content: promptContent,
        variables: ["input"],
        created_by: "console-user",
      }),
    });
    const res = await fetch("/v1/prompts", { headers: authHeaders });
    if (res.ok) setPromptsList(await res.json());
  }

  async function promoteLatest(name: string) {
    const vRes = await fetch(`/v1/prompts/${name}/versions`, { headers: authHeaders });
    if (!vRes.ok) return;
    const versions = await vRes.json();
    const latest = versions[versions.length - 1];
    if (!latest) return;
    await fetch(`/v1/prompts/${name}/versions/${latest.version}/promote`, {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ promoted_by: "console-user" }),
    });
    const res = await fetch("/v1/prompts", { headers: authHeaders });
    if (res.ok) setPromptsList(await res.json());
  }

  async function runQuickEval() {
    const dsRes = await fetch("/v1/evals/datasets", {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        name: `ds-${Date.now()}`,
        items: [{ input: "hello", expected: "mock" }],
      }),
    });
    if (!dsRes.ok) {
      setEvalResult(await dsRes.text());
      return;
    }
    const ds = await dsRes.json();
    const runRes = await fetch("/v1/evals/runs", {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({
        dataset_id: ds.id,
        prompt_name: promptName,
        version_a: 1,
        version_b: 1,
        model_a: "mock-fast",
        model_b: "mock-strong",
      }),
    });
    setEvalResult(JSON.stringify(await runRes.json(), null, 2));
  }

  async function resolveRefund() {
    const res = await fetch("/v1/agents/refund/resolve", {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ order_id: orderId, reason: refundReason }),
    });
    setRefundResult(JSON.stringify(await res.json(), null, 2));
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
            <span className={`badge ${health === "ready" ? "green" : health === "checking" ? "amber" : "red"}`}>
              {health === "ready" ? "Backend Ready" : health === "checking" ? "Checking..." : "Backend Offline"}
            </span>
            <span className="badge amber">Mock Mode Default</span>
          </div>
          <div className="topbar-right">
            <label htmlFor="api-key" className="kpi-label" style={{ margin: 0 }}>
              API Key
            </label>
            <input
              id="api-key"
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Bearer API Key"
              style={{ width: 220 }}
            />
          </div>
        </header>

        <section className="content">
          {tab === "gateway" && (
            <div className="card">
              <h2>OpenAI-Compatible Gateway Playground</h2>
              <div className="row" style={{ marginBottom: 12 }}>
                <select value={model} onChange={(e) => setModel(e.target.value)}>
                  <option value="auto">auto (Team Policy)</option>
                  <option value="mock-fast">mock-fast</option>
                  <option value="mock-strong">mock-strong</option>
                </select>
                <button className="btn" onClick={runChat} disabled={chatLoading}>
                  {chatLoading ? "Running..." : "Send Completion"}
                </button>
              </div>
              <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} />
              {chatOutput && <pre style={{ marginTop: 14 }}>{chatOutput}</pre>}
            </div>
          )}

          {tab === "observability" && (
            <>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <h2>Observability Dashboard</h2>
                <button className="btn secondary" onClick={loadObservability}>
                  Refresh Metrics
                </button>
              </div>
              {metrics && (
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
                <input value={promptName} onChange={(e) => setPromptName(e.target.value)} placeholder="Prompt name" />
                <button className="btn" onClick={createPrompt}>
                  Create Version
                </button>
              </div>
              <textarea value={promptContent} onChange={(e) => setPromptContent(e.target.value)} />
              <div style={{ marginTop: 16 }}>
                {promptsList.map((p) => (
                  <div key={p.name} className="row" style={{ justifyContent: "space-between", padding: "8px 0" }}>
                    <span>
                      <strong>{p.name}</strong> — Active v{p.active_version ?? "none"}
                    </span>
                    <button className="btn secondary" onClick={() => promoteLatest(p.name)}>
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
              <button className="btn" onClick={runQuickEval} style={{ marginTop: 10 }}>
                Run Smoke Evaluation
              </button>
              {evalResult && <pre style={{ marginTop: 14 }}>{evalResult}</pre>}
            </div>
          )}

          {tab === "refund" && (
            <div className="card">
              <h2>Refund-Resolution Reference Agent</h2>
              <div className="row" style={{ marginBottom: 12 }}>
                <input value={orderId} onChange={(e) => setOrderId(e.target.value)} placeholder="Order ID" />
                <input value={refundReason} onChange={(e) => setRefundReason(e.target.value)} placeholder="Reason" />
                <button className="btn" onClick={resolveRefund}>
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
