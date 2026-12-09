import { useCallback, useEffect, useRef, useState } from "react";

const API_BASE = ""; // Use the same-origin /api proxy.
const DEMO_USERNAME = "admin";
const DEMO_PASSWORD = "admin-pass";
const DEMO_DESCRIPTION = "Payment requests are failing and customers are experiencing increased latency.";

interface InvestigationEvent {
  event_id: string;
  event_type: string;
  timestamp: string;
  payload: Record<string, unknown>;
}

interface TriageResult {
  category: string;
  severity: string;
  summary: string;
  affected_components: string[];
  missing_information: string[];
}

interface TrustedEvidence {
  evidence_id: string;
  source: string;
  service: string | null;
  observation: string;
  metric_name: string | null;
  numeric_value: number | null;
  unit: string | null;
  measurement_window?: string | null;
  tool_name: string;
}

interface RawEvidence {
  tool_name: string;
  tool_call_id: string;
  observation: string;
  status: string;
}

interface Claim {
  claim_id: string;
  statement: string;
  claim_type: "observation" | "hypothesis";
  evidence_ids: string[];
}

interface GroundingResult {
  status: "verified" | "insufficient_evidence" | "provider_error";
  factual_summary: string;
  attempts: number;
  deterministic_errors: string[];
  report?: {
    summary: string;
    claims: Claim[];
    missing_information: string[];
    recommended_actions: string[];
    suggested_diagnostics?: string[];
  };
}

type TargetId = "demo" | "custom";
type JobStatus = "queued" | "running" | "waiting_review" | "awaiting_review" | "completed" | "failed" | "cancelled";

function isReportReady(status: JobStatus) {
  return ["completed", "waiting_review", "awaiting_review"].includes(status);
}

function getStatusLabel(status: JobStatus) {
  return isReportReady(status) ? "Report ready" : status.replace(/_/g, " ");
}

interface InvestigationTarget {
  id: TargetId;
  label: string;
  service: string;
  signals: string[];
}

interface InvestigationJob {
  target_id?: TargetId;
  incident_id: string;
  service: string;
  description: string;
  status: JobStatus;
  created_at: string;
  updated_at: string;
  triage: TriageResult | null;
  evidence: RawEvidence[];
  evidence_registry: TrustedEvidence[];
  grounding: GroundingResult | null;
  conclusion: string | null;
  agent_steps: number;
  error_message: string | null;
  events: InvestigationEvent[];
}

function ReadableReport({ job }: { job: InvestigationJob }) {
  const grounding = job.grounding;
  const report = grounding?.status === "verified" ? grounding.report : undefined;
  const happened = report?.summary.trim() || (
    grounding?.status === "provider_error"
      ? "Sentinel could not finish checking the evidence because a model request failed."
      : "Sentinel couldn’t verify what happened with the evidence available in this run."
  );
  const unknowns = report?.missing_information.map((item) => item.trim()).filter(Boolean) ?? [];
  const suggestedChecks = report?.suggested_diagnostics?.map((item) => item.trim()).filter(Boolean) ?? [];
  const nextChecks = [...new Set(suggestedChecks.length ? suggestedChecks : (report?.recommended_actions ?? []).map((item) => item.trim()).filter(Boolean))];

  return (
    <section className="card incident-report" aria-labelledby="incident-report-heading">
      <p className="eyebrow">Investigation report</p>
      <div className="report-section">
        <h3 id="incident-report-heading">What happened</h3>
        <p className="report-summary">{happened}</p>
      </div>
      <div className="report-section">
        <h3>What we don’t know</h3>
        {unknowns.length > 0 ? (
          <ul className="report-list">{unknowns.map((item, i) => <li key={i}>{item}</li>)}</ul>
        ) : (
          <p>{report ? "No additional unknowns were listed in this report." : "The cause of the reported incident is not confirmed."}</p>
        )}
      </div>
      <div className="report-section">
        <h3>What to check next</h3>
        {nextChecks.length > 0 ? (
          <ol className="report-list">{nextChecks.map((item, i) => <li key={i}>{item}</li>)}</ol>
        ) : (
          <p>{grounding?.status === "provider_error"
            ? "Check the model connection, then run the investigation again."
            : "Check that telemetry covers the time of the incident. If it does, inspect the underlying evidence before drawing a conclusion."}</p>
        )}
      </div>
      {!!report?.claims.length && (
        <details className="report-disclosure">
          <summary>Evidence behind this report <span className="report-count">{report.claims.length}</span></summary>
          <ul className="claim-list">
            {report.claims.map((claim) => (
              <li key={claim.claim_id}>
                <strong>{claim.claim_type === "hypothesis" ? "Unconfirmed hypothesis" : "Observation"}</strong>
                <span>{claim.statement}</span>
                {!!claim.evidence_ids.length && <span className="muted mono">Evidence: {claim.evidence_ids.join(", ")}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function InvestigationDetails({ job }: { job: InvestigationJob }) {
  return (
    <details className="card technical-details">
      <summary>Technical details <span className="muted">Telemetry and investigation timeline</span></summary>
      <div className="technical-details-body">
        <div className="technical-section">
          <h3>Reported symptom</h3>
          <p>{job.description}</p>
          {job.triage && (
            <p className="muted">
              Provisional triage: {job.triage.severity} severity, {job.triage.category} category. {job.agent_steps} agent steps.
            </p>
          )}
        </div>
        <details className="report-disclosure">
          <summary>Evidence records <span className="report-count">{job.evidence_registry.length}</span></summary>
          {job.evidence_registry.length > 0 ? (
            <div className="evidence-grid">
              {job.evidence_registry.map((item) => (
                <article key={item.evidence_id} className="evidence-card">
                  <strong>{item.evidence_id}</strong> <span className="badge">{item.source}</span>
                  <p className="muted">{item.tool_name}{item.measurement_window ? ` · ${item.measurement_window}` : ""}</p>
                  <p>{item.observation}</p>
                </article>
              ))}
            </div>
          ) : <p className="muted">No validated evidence records.</p>}
        </details>
        <details className="report-disclosure">
          <summary>Raw tool responses <span className="report-count">{job.evidence.length}</span></summary>
          {job.evidence.length > 0 ? (
            <div className="evidence-grid">
              {job.evidence.map((item) => (
                <article key={item.tool_call_id} className="evidence-card">
                  <strong>{item.tool_name}</strong> <span className="badge">{item.status}</span>
                  <pre>{item.observation}</pre>
                </article>
              ))}
            </div>
          ) : <p className="muted">No tool responses were collected.</p>}
        </details>
        <details className="report-disclosure">
          <summary>Investigation timeline <span className="report-count">{job.events.length}</span></summary>
          {job.events.length > 0 ? (
            <ol className="timeline">
              {job.events.map((event) => (
                <li key={event.event_id}>
                  <div>
                    <strong>{event.event_type}</strong>
                    {!!Object.keys(event.payload).length && <pre>{JSON.stringify(event.payload, null, 2)}</pre>}
                  </div>
                  <time className="muted mono" dateTime={event.timestamp}>{new Date(event.timestamp).toLocaleTimeString()}</time>
                </li>
              ))}
            </ol>
          ) : <p className="muted">No timeline events were recorded.</p>}
        </details>
      </div>
    </details>
  );
}

function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="currentColor" />
      <path d="M7 17h5l3-6 4 10 2-4h4" fill="none" stroke="white" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function App() {
  const [token, setToken] = useState("");
  const sessionToken = useRef("");
  const requestedJob = useRef("");
  const navigationVersion = useRef(0);
  const posting = useRef(false);
  const homeHeading = useRef<HTMLHeadingElement>(null);
  const [username, setUsername] = useState(DEMO_USERNAME);
  const [password, setPassword] = useState("");
  const [loginPending, setLoginPending] = useState(false);
  const [targets, setTargets] = useState<InvestigationTarget[]>([]);
  const [targetId, setTargetId] = useState<TargetId>("demo");
  const [targetsLoading, setTargetsLoading] = useState(true);
  const [targetsError, setTargetsError] = useState("");
  const [targetsRefresh, setTargetsRefresh] = useState(0);
  const selectedTarget = targets.find((target) => target.id === targetId);
  const hasCustomTarget = targets.some((target) => target.id === "custom");
  const [description, setDescription] = useState(DEMO_DESCRIPTION);
  const [jobs, setJobs] = useState<InvestigationJob[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [activeJob, setActiveJob] = useState<InvestigationJob | null>(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const fetchHistory = useCallback(async (authToken: string) => {
    const res = await fetch(`${API_BASE}/api/v1/incidents`, {
      headers: { Authorization: `Bearer ${authToken}` },
    });
    if (res.ok) {
      const data: InvestigationJob[] = await res.json();
      if (sessionToken.current === authToken) setJobs(data);
    }
  }, []);

  const fetchJob = useCallback(async (id: string, authToken: string) => {
    const res = await fetch(`${API_BASE}/api/v1/incidents/${id}`, {
      headers: { Authorization: `Bearer ${authToken}` },
    });
    if (res.ok) {
      const data: InvestigationJob = await res.json();
      if (sessionToken.current === authToken && requestedJob.current === id) setActiveJob(data);
    }
  }, []);

  useEffect(() => {
    if (!token) return;
    fetchHistory(token);
  }, [token, fetchHistory]);

  useEffect(() => {
    setTargets([]);
    setTargetsError("");
    setTargetsLoading(true);
    if (!token) return;

    const controller = new AbortController();
    async function loadTargets() {
      try {
        const response = await fetch(`${API_BASE}/api/v1/incidents/targets`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        if (!response.ok) {
          throw new Error(
            response.status === 401
              ? "Your session expired. Sign in again to reload monitoring targets."
              : "Could not load monitoring targets. Check that the Sentinel backend is running."
          );
        }
        const { targets: configured }: { targets: InvestigationTarget[] } = await response.json();
        if (controller.signal.aborted) return;
        setTargets(configured);
        setTargetId((current) =>
          configured.some((target) => target.id === current) ? current : (configured[0]?.id ?? "demo")
        );
        if (!configured.length) setTargetsError("No monitoring targets are configured.");
      } catch (error) {
        if (!controller.signal.aborted) {
          setTargetsError(error instanceof Error ? error.message : "Could not load monitoring targets.");
        }
      } finally {
        if (!controller.signal.aborted) setTargetsLoading(false);
      }
    }
    void loadTargets();
    return () => controller.abort();
  }, [token, targetsRefresh]);

  useEffect(() => {
    if (!token || !selectedId) return;
    fetchJob(selectedId, token);

    const isActive =
      !activeJob ||
      activeJob.incident_id !== selectedId ||
      activeJob.status === "queued" ||
      activeJob.status === "running";

    if (!isActive) return;

    const timer = setInterval(() => {
      fetchJob(selectedId, token);
      fetchHistory(token);
    }, 1500);
    return () => clearInterval(timer);
  }, [token, selectedId, activeJob?.status, activeJob?.incident_id, fetchJob, fetchHistory]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    if (loginPending) return;
    setError("");
    setLoginPending(true);
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      if (!res.ok) {
        setError(res.status === 401 ? "That username and password didn’t match." : "Sign-in is temporarily unavailable. Try again.");
        return;
      }
      const data = await res.json();
      sessionToken.current = data.access_token;
      navigationVersion.current++;
      requestedJob.current = "";
      setJobs([]);
      setSelectedId("");
      setActiveJob(null);
      setTargets([]);
      setTargetsLoading(true);
      setPassword("");
      setToken(data.access_token);
    } catch {
      setError("Could not reach Sentinel. Check that the backend is running.");
    } finally {
      setLoginPending(false);
    }
  }

  async function submitJob(target: InvestigationTarget, symptoms: string) {
    if (posting.current) return;
    const requestToken = token;
    const requestNavigation = navigationVersion.current;
    posting.current = true;
    setError("");
    setSubmitting(true);
    try {
      const res = await fetch(`${API_BASE}/api/v1/incidents/jobs`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${requestToken}`,
        },
        body: JSON.stringify({
          target_id: target.id,
          service: target.service,
          description: symptoms,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (sessionToken.current !== requestToken) return;
      if (!res.ok || typeof data.incident_id !== "string") {
        setError(
          typeof data.detail === "string"
            ? data.detail
            : `Failed to submit investigation (${res.status}).`
        );
        return;
      }
      if (navigationVersion.current === requestNavigation) openJob(data.incident_id);
      await fetchHistory(requestToken);
      if (requestedJob.current === data.incident_id) await fetchJob(data.incident_id, requestToken);
    } catch {
      if (sessionToken.current === requestToken) {
        setError("Could not reach Sentinel. Check the incident history before trying again.");
      }
    } finally {
      posting.current = false;
      setSubmitting(false);
    }
  }

  async function handleCreateJob(e: React.FormEvent) {
    e.preventDefault();
    if (selectedTarget && !targetsLoading) await submitJob(selectedTarget, description);
  }

  function openJob(id: string) {
    if (requestedJob.current !== id) {
      navigationVersion.current++;
      setActiveJob(null);
    }
    requestedJob.current = id;
    setSelectedId(id);
  }

  function goHome() {
    navigationVersion.current++;
    requestedJob.current = "";
    setSelectedId("");
    setActiveJob(null);
    setTargetId("demo");
    setDescription(DEMO_DESCRIPTION);
    setError("");
    window.scrollTo(0, 0);
    homeHeading.current?.focus();
  }

  function signOut() {
    sessionToken.current = "";
    setToken("");
    setJobs([]);
    setPassword("");
    goHome();
  }

  async function handleCancel() {
    if (!activeJob) return;
    const res = await fetch(`${API_BASE}/api/v1/incidents/${activeJob.incident_id}/cancel`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      setError(`Cannot cancel (${res.status}).`);
      return;
    }
    await fetchJob(activeJob.incident_id, token);
    await fetchHistory(token);
  }

  const rerunTarget = activeJob
    ? targets.find((target) => target.id === (activeJob.target_id ?? "demo") && target.service === activeJob.service)
    : undefined;

  return (
    <div className="app-shell">
      <header className="topbar">
        <a
          href="#"
          className="brand"
          aria-label="Sentinel AI home"
          onClick={(event) => { event.preventDefault(); goHome(); }}
        >
          <BrandMark />
          <span>Sentinel AI</span>
          <span className="brand-caption">Incident investigations</span>
        </a>
        {token && (
          <div className="topbar-right">
            <button type="button" className="secondary sign-out" onClick={signOut}>
              Sign out
            </button>
          </div>
        )}
      </header>

      {!token ? (
        <div className="login-wrap">
          <section className="login-intro" aria-labelledby="sentinel-intro">
            <p className="eyebrow">Incident investigation workspace</p>
            <h1 id="sentinel-intro" ref={homeHeading} tabIndex={-1}>Find where to look first.</h1>
            <p className="intro-copy">
              Submit a symptom. Sentinel checks available telemetry and leaves an evidence-backed report you can use to investigate.
            </p>
            <ol className="intro-steps">
              <li><span>01</span> Describe what went wrong</li>
              <li><span>02</span> Inspect the evidence</li>
              <li><span>03</span> Review the findings</li>
            </ol>
          </section>
          <form className="login-card" onSubmit={handleLogin}>
            <p className="eyebrow">Operator access</p>
            <h2>Sign in</h2>
            <p className="muted login-note">Access your investigation workspace.</p>
            {error && <div className="alert-error" role="alert">{error}</div>}
            <div className="field">
              <label htmlFor="username">Username</label>
              <input id="username" autoComplete="username" required disabled={loginPending} value={username} onChange={(e) => setUsername(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                disabled={loginPending}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <button type="submit" className="form-primary" disabled={loginPending}>
              {loginPending ? "Signing in…" : "Sign in"}
            </button>
            <details className="setup-details login-demo">
              <summary>Running the demo locally?</summary>
              <p>Use <code>{DEMO_USERNAME}</code> with <code>{DEMO_PASSWORD}</code>. These credentials are for local development only.</p>
              <button
                type="button"
                className="secondary"
                disabled={loginPending}
                onClick={() => { setUsername(DEMO_USERNAME); setPassword(DEMO_PASSWORD); }}
              >
                Fill demo credentials
              </button>
            </details>
          </form>
        </div>
      ) : (
        <div className="workspace">
          <section className="page-heading">
            <div>
              <p className="eyebrow">Operations workspace</p>
              <h1 ref={homeHeading} tabIndex={-1}>Investigations</h1>
              <p>Follow the evidence from the first symptom to the final report.</p>
            </div>
            <span className="workspace-note"><span aria-hidden="true" /> Read-only diagnostics</span>
          </section>
          <div className="layout">
          <aside aria-label="Investigation controls">
            <form className="card intake" onSubmit={handleCreateJob}>
              <h2>New investigation</h2>
              <div className="field">
                <label htmlFor="monitoring-target">Monitoring target</label>
                <select
                  id="monitoring-target"
                  value={selectedTarget?.id ?? ""}
                  onChange={(e) => {
                    const nextTarget = e.target.value as TargetId;
                    setTargetId(nextTarget);
                    setDescription((text) => {
                      if (nextTarget === "custom" && text === DEMO_DESCRIPTION) return "";
                      if (nextTarget === "demo" && !text.trim()) return DEMO_DESCRIPTION;
                      return text;
                    });
                  }}
                  disabled={targetsLoading || !targets.length || submitting}
                  aria-describedby="monitoring-target-help"
                >
                  {!selectedTarget && (
                    <option value="">{targetsLoading ? "Loading targets…" : "No target available"}</option>
                  )}
                  {targets.map((target) => (
                    <option key={target.id} value={target.id}>
                      {target.label} ({target.service})
                    </option>
                  ))}
                </select>
                <p className="muted connection-help" id="monitoring-target-help">
                  {selectedTarget?.signals.length
                    ? `Available signals: ${selectedTarget.signals.join(", ")}. `
                    : ""}
                  {hasCustomTarget
                    ? "Connections are configured by the operator."
                    : "The payment demo is built in."}
                </p>
                {!targetsLoading && !targetsError && (
                  <details className="setup-details">
                    <summary>Use your own monitoring</summary>
                    <p>
                      Ask the operator to configure the approved service and monitoring URLs in the
                      backend environment. Custom monitoring is available to authorized operators;
                      there are no dashboard fields for URLs or credentials.
                    </p>
                  </details>
                )}
                {targetsError && (
                  <div className="alert-error target-error" role="alert">
                    <p>{targetsError}</p>
                    <button
                      className="secondary"
                      type="button"
                      onClick={() => setTargetsRefresh((count) => count + 1)}
                    >
                      Reload targets
                    </button>
                  </div>
                )}
              </div>
              <div className="field">
                <label htmlFor="incident-description">Incident Description</label>
                <textarea
                  id="incident-description"
                  rows={3}
                  minLength={10}
                  maxLength={5000}
                  placeholder="What went wrong, and what did users notice?"
                  required
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </div>
              <button
                type="submit"
                disabled={submitting || targetsLoading || !selectedTarget}
                className="form-primary"
              >
                {submitting ? "Starting…" : "Start investigation"}
              </button>
            </form>

            <section className="card history" aria-label="Incident history">
              <div className="section-heading">
                <h2>Incident history</h2>
                <span className="history-count">{jobs.length}</span>
              </div>
              {jobs.length === 0 ? (
                <p className="muted">No investigations yet.</p>
              ) : (
                jobs.map((j) => (
                  <button
                    key={j.incident_id}
                    type="button"
                    className={`history-item ${selectedId === j.incident_id ? "active" : ""}`}
                    onClick={() => openJob(j.incident_id)}
                    aria-pressed={selectedId === j.incident_id}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: "0.25rem",
                      }}
                    >
                      <strong>{j.service}</strong>
                      <span className={`badge ${isReportReady(j.status) ? "completed" : j.status}`}>{getStatusLabel(j.status)}</span>
                    </div>
                    <div className="muted mono">
                      {j.target_id === "custom" ? "Connected monitoring" : "Payment demo"} ·{" "}
                      {j.incident_id.slice(0, 8)}…
                    </div>
                  </button>
                ))
              )}
            </section>
          </aside>

          <main className="investigation-detail">
            {error && <div className="alert-error" role="alert">{error}</div>}

            {!activeJob ? (
              <section className="card empty-investigation">
                <p className="eyebrow">Investigation detail</p>
                <h2>{selectedId ? "Opening investigation…" : "Start with a symptom."}</h2>
                <p className="muted">
                  {selectedId
                    ? "Waiting for the backend to return the incident."
                    : "Submit an incident or choose an item from history to see its timeline, evidence, and report."}
                </p>
                {!selectedId && (
                  <ul className="empty-steps">
                    <li><span>01</span> Timeline</li>
                    <li><span>02</span> Evidence</li>
                    <li><span>03</span> Report</li>
                  </ul>
                )}
              </section>
            ) : (
              <div key={activeJob.incident_id} className="investigation-result">
                <header className="card result-header">
                  <div>
                    <h2>{activeJob.service}</h2>
                    <div className="muted">
                      {activeJob.target_id === "custom" ? "Connected monitoring" : "Payment demo"}
                      <span className="mono"> · ID: {activeJob.incident_id}</span>
                    </div>
                  </div>
                  <div className="result-actions">
                    <span className={`badge ${isReportReady(activeJob.status) ? "completed" : activeJob.status}`}>
                      {getStatusLabel(activeJob.status)}
                    </span>
                    {isReportReady(activeJob.status) && rerunTarget && (
                      <button type="button" className="secondary" disabled={submitting} onClick={() => submitJob(rerunTarget, activeJob.description)}>
                        {submitting ? "Starting…" : "Run again"}
                      </button>
                    )}
                    {(activeJob.status === "queued" || activeJob.status === "running") && (
                      <button type="button" className="secondary" onClick={handleCancel}>Cancel</button>
                    )}
                  </div>
                </header>

                {isReportReady(activeJob.status) ? (
                  <ReadableReport job={activeJob} />
                ) : (
                  <section className="card investigation-progress" role="status" aria-live="polite">
                    <h3>{{
                      queued: "Investigation queued",
                      running: "Checking available telemetry",
                      failed: "Investigation could not finish",
                      cancelled: "Investigation cancelled",
                    }[activeJob.status as "queued" | "running" | "failed" | "cancelled"]}</h3>
                    <p>{
                      activeJob.status === "queued" ? "Sentinel will start when the worker is ready." :
                      activeJob.status === "running" ? "The report will appear here once the evidence has been checked." :
                      activeJob.status === "failed" ? (activeJob.error_message || "No report was produced. Check the backend before trying again.") :
                      "No report was produced for this run."
                    }</p>
                  </section>
                )}

                {activeJob.status !== "queued" && activeJob.status !== "running" && <InvestigationDetails job={activeJob} />}
              </div>
            )}
          </main>
          </div>
        </div>
      )}
    </div>
  );
}
