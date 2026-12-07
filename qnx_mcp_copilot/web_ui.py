"""Embedded dark-mode Web Dashboard and JSON API for qnx-mcp-copilot."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from qnx_mcp_copilot.analyzers import QnxCopilotEngine
from qnx_mcp_copilot.fixtures import SCENARIOS
from qnx_mcp_copilot.mcp_server import TOOL_DEFINITIONS, handle_request
from qnx_mcp_copilot.transports import QnxTransport, ReplaySimulatorTransport

DEFAULT_SCENARIO = "automotive_adas_inversion"

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QNX MCP Copilot - Real-Time Engineering Dashboard</title>
<style>
  :root {
    --bg: #0b0f17;
    --panel: #121824;
    --panel-2: #182030;
    --border: #253047;
    --text: #e6edf7;
    --muted: #8b9bb4;
    --accent: #38bdf8;
    --accent-2: #818cf8;
    --ok: #22c55e;
    --warn: #f59e0b;
    --crit: #ef4444;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    line-height: 1.45;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 14px 24px;
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    position: sticky;
    top: 0;
    z-index: 10;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    font-size: 1.05rem;
    letter-spacing: 0.02em;
  }
  .badge {
    font-size: 0.72rem;
    padding: 2px 8px;
    border-radius: 999px;
    background: rgba(56, 189, 248, 0.14);
    color: var(--accent);
    border: 1px solid rgba(56, 189, 248, 0.35);
    font-family: var(--mono);
  }
  .controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }
  select, input, textarea, button {
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 7px 11px;
    font-size: 0.86rem;
    font-family: inherit;
  }
  button {
    cursor: pointer;
    font-weight: 600;
    transition: border-color 0.15s, background 0.15s;
  }
  button.primary {
    background: rgba(56, 189, 248, 0.16);
    border-color: var(--accent);
    color: var(--accent);
  }
  button:hover { border-color: var(--accent); }
  main {
    max-width: 1440px;
    margin: 0 auto;
    padding: 20px 24px 48px;
    display: grid;
    gap: 16px;
  }
  .grid-top {
    display: grid;
    grid-template-columns: 280px 1fr;
    gap: 16px;
  }
  .grid-2 {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }
  @media (max-width: 980px) {
    .grid-top, .grid-2 { grid-template-columns: 1fr; }
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 18px;
    overflow: hidden;
  }
  .card h2 {
    margin: 0 0 12px;
    font-size: 0.92rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .gauge-wrap {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }
  .gauge-score {
    font-size: 2.1rem;
    font-weight: 800;
    font-family: var(--mono);
  }
  .meta-kv {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 8px;
    margin-bottom: 12px;
  }
  .kv-box {
    background: var(--panel-2);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 10px;
  }
  .kv-label { font-size: 0.72rem; color: var(--muted); text-transform: uppercase; }
  .kv-val { font-size: 0.88rem; font-family: var(--mono); margin-top: 2px; word-break: break-word; }
  .sev {
    display: inline-block;
    font-size: 0.72rem;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 4px;
    font-family: var(--mono);
    text-transform: uppercase;
  }
  .sev-CRITICAL, .sev-HIGH { background: rgba(239, 68, 68, 0.18); color: #fca5a5; border: 1px solid rgba(239,68,68,0.4); }
  .sev-WARNING, .sev-MEDIUM { background: rgba(245, 158, 11, 0.18); color: #fcd34d; border: 1px solid rgba(245,158,11,0.4); }
  .sev-INFO, .sev-LOW, .sev-OK { background: rgba(34, 197, 94, 0.16); color: #86efac; border: 1px solid rgba(34,197,94,0.35); }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
    font-family: var(--mono);
  }
  th, td {
    text-align: left;
    padding: 7px 8px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
  }
  th { color: var(--muted); font-weight: 600; font-size: 0.74rem; text-transform: uppercase; }
  .scroll-box { max-height: 290px; overflow: auto; }
  .heat-bar {
    height: 8px;
    border-radius: 4px;
    background: var(--panel-2);
    overflow: hidden;
    min-width: 80px;
  }
  .heat-fill { height: 100%; border-radius: 4px; }
  .finding-item {
    border-left: 3px solid var(--border);
    padding: 8px 12px;
    background: var(--panel-2);
    border-radius: 0 6px 6px 0;
    margin-bottom: 8px;
  }
  .finding-item.crit { border-left-color: var(--crit); }
  .finding-item.warn { border-left-color: var(--warn); }
  .finding-item.info { border-left-color: var(--ok); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; }
  .chip {
    font-size: 0.75rem;
    font-family: var(--mono);
    padding: 4px 8px;
    border-radius: 4px;
    background: var(--panel-2);
    border: 1px solid var(--border);
    cursor: pointer;
    color: var(--muted);
  }
  .chip:hover { color: var(--text); border-color: var(--accent); }
  pre {
    background: #070a10;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
    font-family: var(--mono);
    font-size: 0.78rem;
    overflow: auto;
    max-height: 280px;
    margin: 8px 0 0;
    white-space: pre-wrap;
    word-break: break-word;
  }
  .row { display: flex; gap: 8px; align-items: center; }
  .row input { flex: 1; font-family: var(--mono); }
  .muted { color: var(--muted); font-size: 0.84rem; }
</style>
</head>
<body>
<header>
  <div class="brand">
    <span>QNX MCP COPILOT</span>
    <span class="badge">QNX Neutrino 8.0 | MCP JSON-RPC 2.0</span>
  </div>
  <div class="controls">
    <label for="scenarioSelect" class="muted">Scenario:</label>
    <select id="scenarioSelect"></select>
    <button class="primary" id="refreshBtn">Refresh</button>
    <button id="downloadMdBtn">Export Report (.md)</button>
  </div>
</header>

<main>
  <section class="grid-top">
    <div class="card gauge-wrap">
      <h2>Target Health Score</h2>
      <svg width="148" height="148" viewBox="0 0 148 148">
        <circle cx="74" cy="74" r="60" fill="none" stroke="#1e293b" stroke-width="12"/>
        <circle id="gaugeArc" cx="74" cy="74" r="60" fill="none" stroke="#38bdf8"
                stroke-width="12" stroke-linecap="round"
                stroke-dasharray="376.99" stroke-dashoffset="376.99"
                transform="rotate(-90 74 74)"/>
      </svg>
      <div class="gauge-score" id="healthScore">--</div>
      <div id="healthStatus" class="sev sev-INFO">LOADING</div>
      <div id="targetSubtitle" class="muted" style="text-align:center;"></div>
    </div>

    <div class="card">
      <h2>Target Overview &amp; Root-Cause Findings</h2>
      <div class="meta-kv" id="targetMeta"></div>
      <div id="narrativeBox" class="muted" style="margin-bottom:10px;"></div>
      <div class="scroll-box" id="findingsList"></div>
    </div>
  </section>

  <section class="grid-2">
    <div class="card">
      <h2>Thread Priority &amp; Mutex Blocking <span id="invBadge" class="badge">0 inversions</span></h2>
      <div class="scroll-box">
        <table>
          <thead><tr><th>PID:TID</th><th>Thread</th><th>Prio / Pol</th><th>State</th><th>Blocked On</th></tr></thead>
          <tbody id="threadsBody"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <h2>IPC Channel Queue Heatmap <span id="ipcBadge" class="badge">0 channels</span></h2>
      <div class="scroll-box">
        <table>
          <thead><tr><th>Process (CHID)</th><th>Queue</th><th>Clients</th><th>Avg Wait</th><th>Load</th></tr></thead>
          <tbody id="ipcBody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <section class="grid-2">
    <div class="card">
      <h2>slog2 Severity Timeline <span id="slogBadge" class="badge">0 entries</span></h2>
      <div class="scroll-box">
        <table>
          <thead><tr><th>Time</th><th>Sev</th><th>Buffer</th><th>Message</th></tr></thead>
          <tbody id="slogBody"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <h2>Memory Growth Diff (t0 vs t1) <span id="memBadge" class="badge">0 regions</span></h2>
      <div class="scroll-box">
        <table>
          <thead><tr><th>Process</th><th>Type</th><th>t0 (KB)</th><th>t1 (KB)</th><th>Delta</th></tr></thead>
          <tbody id="memBody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <section class="grid-2">
    <div class="card">
      <h2>Trace Anomalies &amp; Remediation</h2>
      <div class="scroll-box">
        <table>
          <thead><tr><th>ID</th><th>Severity</th><th>Title</th><th>Evidence</th></tr></thead>
          <tbody id="traceBody"></tbody>
        </table>
      </div>
      <pre id="remediationBox"></pre>
    </div>

    <div class="card">
      <h2>Safety-Critical Policy Guard Tester</h2>
      <p class="muted" style="margin-top:0;">Tests target commands against the read-only QNX allowlist before any SSH/qconn execution.</p>
      <div class="row">
        <input id="policyInput" type="text" value="pidin -F &quot;%a %b %N %p %H %J&quot;" />
        <button class="primary" id="policyBtn">Evaluate</button>
      </div>
      <div class="chips">
        <span class="chip" data-cmd='pidin -F "%a %b %N %p %H %J"'>pidin threads</span>
        <span class="chip" data-cmd="slog2info -w">slog2info -w</span>
        <span class="chip" data-cmd="slay -9 lidar_fusion">slay -9 (blocked)</span>
        <span class="chip" data-cmd="pidin; rm -rf /">shell injection (blocked)</span>
        <span class="chip" data-cmd="shutdown -S reboot">shutdown (blocked)</span>
      </div>
      <pre id="policyOut"></pre>
    </div>
  </section>

  <section class="card">
    <h2>Interactive MCP JSON-RPC 2.0 Console</h2>
    <div class="row" style="margin-bottom:8px;">
      <select id="mcpToolSelect"></select>
      <button class="primary" id="mcpCallBtn">Call MCP Tool</button>
      <button id="mcpListBtn">tools/list</button>
    </div>
    <textarea id="mcpPayload" rows="4" style="width:100%; font-family:var(--mono);"></textarea>
    <pre id="mcpOut"></pre>
  </section>
</main>

<script>
const SCENARIO_LABELS = {
  automotive_adas_inversion: "Automotive ADAS - Priority Inversion",
  robotics_ipc_stall: "Robotics - IPC Channel Stall",
  edge_ai_shmem_leak: "Edge AI - /dev/shmem Leak"
};

let currentScenario = "automotive_adas_inversion";

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;"
  }[c]));
}

function setGauge(score) {
  const s = Math.max(0, Math.min(100, Number(score ?? 0)));
  const circ = 376.99;
  const offset = circ * (1 - s / 100);
  const arc = document.getElementById("gaugeArc");
  arc.style.strokeDashoffset = offset.toFixed(2);
  let color = "#22c55e", label = "HEALTHY";
  if (s < 50) { color = "#ef4444"; label = "CRITICAL"; }
  else if (s < 80) { color = "#f59e0b"; label = "DEGRADED"; }
  arc.style.stroke = color;
  document.getElementById("healthScore").textContent = s;
  document.getElementById("healthScore").style.color = color;
  const st = document.getElementById("healthStatus");
  st.textContent = label;
  st.className = "sev " + (s < 50 ? "sev-CRITICAL" : s < 80 ? "sev-WARNING" : "sev-OK");
}

function renderReport(data) {
  const health = data.target_health || {};
  const target = health.target || data.target || {};
  const score = data.health_score ?? health.health_score ?? 0;
  setGauge(score);

  document.getElementById("targetSubtitle").textContent =
    (target.hostname || target.node || "qnx-target") + " (" + (target.arch || "aarch64") + ")";

  const freeMb = target.free_mem_kb != null ? Math.round(target.free_mem_kb / 1024) + " MB" : "N/A";
  const totalMb = target.total_mem_kb != null ? Math.round(target.total_mem_kb / 1024) + " MB" : "";
  const memLabel = totalMb ? `${freeMb} / ${totalMb}` : freeMb;
  const metaItems = [
    ["OS / Kernel", (target.os_name || target.os || "QNX") + " " + (target.os_version || target.release || "8.0.0")],
    ["CPU / Arch", (target.cpu_count ? target.cpu_count + "x " : "") + (target.arch || "N/A")],
    ["Memory Free", memLabel],
    ["Transport", health.transport || data.transport || "ReplaySimulator"]
  ];
  document.getElementById("targetMeta").innerHTML = metaItems.map(([k, v]) =>
    `<div class="kv-box"><div class="kv-label">${esc(k)}</div><div class="kv-val">${esc(v)}</div></div>`
  ).join("");

  document.getElementById("narrativeBox").textContent = data.root_cause_narrative || data.summary || "";

  const findings = data.findings || [];
  document.getElementById("findingsList").innerHTML = findings.length ? findings.map(f => {
    const sev = String(f.severity || "INFO").toUpperCase();
    const cls = (sev === "CRITICAL" || sev === "HIGH") ? "crit" : (sev === "WARNING" || sev === "MEDIUM") ? "warn" : "info";
    const remText = Array.isArray(f.remediation) ? f.remediation.join(" | ") : (f.remediation || "");
    return `<div class="finding-item ${cls}">
      <div><span class="sev sev-${esc(sev)}">${esc(sev)}</span> <strong>${esc(f.title || f.category || "Finding")}</strong></div>
      <div class="muted" style="margin-top:4px;">${esc(f.summary || f.detail || f.description || "")}</div>
      ${remText ? `<div style="font-family:var(--mono);font-size:0.76rem;color:var(--accent);margin-top:4px;">Fix: ${esc(remText)}</div>` : ""}
    </div>`;
  }).join("") : '<div class="muted">No findings reported.</div>';

  // Threads + Priority Inversions
  const proc = data.process_tree || {};
  const threads = proc.threads || (proc.processes || []).flatMap(p => p.threads || []);
  const inv = data.priority_inversions || {};
  const invList = inv.inversions || inv.findings || [];
  document.getElementById("invBadge").textContent = (inv.inversion_count ?? invList.length) + " inversions";
  const blockedIds = new Set(invList.map(x => `${(x.waiter && x.waiter.pid) ?? x.high_pid ?? x.blocked_pid ?? ""}:${(x.waiter && x.waiter.tid) ?? x.high_tid ?? x.blocked_tid ?? ""}`));
  document.getElementById("threadsBody").innerHTML = threads.slice(0, 60).map(t => {
    const key = `${t.pid}:${t.tid}`;
    const isBlocked = t.state === "MUTEX" || blockedIds.has(key);
    return `<tr style="${isBlocked ? "background:rgba(239,68,68,0.12);" : ""}">
      <td>${esc(t.pid)}:${esc(t.tid)}</td>
      <td>${esc(t.name)}</td>
      <td>${esc(t.priority)} ${esc(t.policy)}</td>
      <td><span class="sev ${t.state === "MUTEX" || t.state === "REPLY" ? "sev-CRITICAL" : "sev-INFO"}">${esc(t.state)}</span></td>
      <td>${esc(t.blocked_on || "-")}</td>
    </tr>`;
  }).join("");

  // IPC Channels
  const ipc = data.ipc_channels || {};
  const channels = ipc.channels || [];
  document.getElementById("ipcBadge").textContent = channels.length + " channels";
  const maxQ = Math.max(1, ...channels.map(c => Number(c.queue_depth || 0)));
  document.getElementById("ipcBody").innerHTML = channels.map(c => {
    const q = Number(c.queue_depth || 0);
    const pct = Math.min(100, Math.round((q / maxQ) * 100));
    const color = q >= 10 ? "#ef4444" : q >= 4 ? "#f59e0b" : "#22c55e";
    return `<tr>
      <td>${esc(c.process_name)} (${esc(c.chid)})</td>
      <td>${esc(q)}</td>
      <td>${esc(c.clients)}</td>
      <td>${esc(c.avg_wait_us)} us</td>
      <td><div class="heat-bar"><div class="heat-fill" style="width:${pct}%;background:${color};"></div></div></td>
    </tr>`;
  }).join("");

  // slog2
  const slog = data.slog2 || {};
  const entries = slog.entries || [];
  document.getElementById("slogBadge").textContent = entries.length + " entries";
  document.getElementById("slogBody").innerHTML = entries.slice(0, 50).map(e => {
    const sev = String(e.severity || "INFO").toUpperCase();
    return `<tr>
      <td>${esc(e.timestamp)}</td>
      <td><span class="sev sev-${esc(sev)}">${esc(sev)}</span></td>
      <td>${esc(e.buffer)}</td>
      <td>${esc(e.message)}</td>
    </tr>`;
  }).join("");

  // Memory Diff
  const mem = data.memory_diff || {};
  const diffs = mem.region_diffs || mem.deltas || mem.diffs || mem.regions || [];
  document.getElementById("memBadge").textContent = diffs.length + " regions";
  document.getElementById("memBody").innerHTML = diffs.slice(0, 40).map(m => {
    const delta = Number(m.delta_kb ?? ((m.t1_kb ?? m.size_kb ?? 0) - (m.t0_kb ?? 0)));
    const cls = delta > 1024 ? "sev-CRITICAL" : delta > 0 ? "sev-WARNING" : "sev-INFO";
    return `<tr>
      <td>${esc(m.process_name)}</td>
      <td>${esc(m.region_type)}</td>
      <td>${esc(m.t0_kb ?? "-")}</td>
      <td>${esc(m.t1_kb ?? m.size_kb ?? "-")}</td>
      <td><span class="sev ${cls}">${delta >= 0 ? "+" + delta : delta} KB</span></td>
    </tr>`;
  }).join("");

  // Trace Anomalies & Remediations
  const trace = data.trace_anomalies || {};
  const traceFindings = trace.findings || trace.anomalies || trace.events || [];
  document.getElementById("traceBody").innerHTML = traceFindings.length ? traceFindings.slice(0, 40).map(ev => {
    const sev = String(ev.severity || "INFO").toUpperCase();
    const evidence = Array.isArray(ev.evidence) ? ev.evidence.join(" ; ") : (ev.detail || ev.summary || "");
    return `<tr>
      <td>${esc(ev.id || ev.timestamp_us || "-")}</td>
      <td><span class="sev sev-${esc(sev)}">${esc(sev)}</span></td>
      <td>${esc(ev.title || ev.event_type || "-")}</td>
      <td>${esc(evidence)}</td>
    </tr>`;
  }).join("") : '<tr><td colspan="4" class="muted">No trace anomalies detected.</td></tr>';

  const rems = data.remediation_commands || data.remediations || [];
  document.getElementById("remediationBox").textContent =
    rems.length ? "Recommended QNX Actions:\n" + rems.map((r, i) => `${i + 1}. ${r}`).join("\n") : "No remediations needed.";
}

async function loadScenarios() {
  const res = await fetch("/api/scenarios");
  const data = await res.json();
  const sel = document.getElementById("scenarioSelect");
  sel.innerHTML = (data.scenarios || []).map(s =>
    `<option value="${esc(s)}">${esc(SCENARIO_LABELS[s] || s)}</option>`
  ).join("");
  if (data.default) currentScenario = data.default;
  sel.value = currentScenario;
}

async function loadReport() {
  const res = await fetch("/api/report?scenario=" + encodeURIComponent(currentScenario));
  const data = await res.json();
  renderReport(data);
}

async function checkPolicy() {
  const cmd = document.getElementById("policyInput").value;
  const res = await fetch("/api/policy/check", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ command: cmd })
  });
  const data = await res.json();
  document.getElementById("policyOut").textContent = JSON.stringify(data, null, 2);
}

async function initMcpConsole() {
  const resp = await fetch("/api/mcp", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list", params: {} })
  });
  const data = await resp.json();
  const tools = (data.result && data.result.tools) || [];
  const sel = document.getElementById("mcpToolSelect");
  sel.innerHTML = tools.map(t => `<option value="${esc(t.name)}">${esc(t.name)}</option>`).join("");
  updateMcpTemplate();
}

function updateMcpTemplate() {
  const tool = document.getElementById("mcpToolSelect").value;
  const args = tool === "qnx_policy_guard" ? { command: "pidin -F \"%a %b %N %p %H\"" } : {};
  document.getElementById("mcpPayload").value = JSON.stringify({
    jsonrpc: "2.0",
    id: 42,
    method: "tools/call",
    params: { name: tool, arguments: args }
  }, null, 2);
}

async function sendMcp(overrideObj) {
  const payload = overrideObj || JSON.parse(document.getElementById("mcpPayload").value);
  const res = await fetch("/api/mcp?scenario=" + encodeURIComponent(currentScenario), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  document.getElementById("mcpOut").textContent = JSON.stringify(data, null, 2);
}

document.getElementById("scenarioSelect").addEventListener("change", e => {
  currentScenario = e.target.value;
  loadReport();
});
document.getElementById("refreshBtn").addEventListener("click", loadReport);
document.getElementById("downloadMdBtn").addEventListener("click", () => {
  window.location.href = "/api/report.md?scenario=" + encodeURIComponent(currentScenario);
});
document.getElementById("policyBtn").addEventListener("click", checkPolicy);
document.querySelectorAll(".chip").forEach(el => {
  el.addEventListener("click", () => {
    document.getElementById("policyInput").value = el.dataset.cmd;
    checkPolicy();
  });
});
document.getElementById("mcpToolSelect").addEventListener("change", updateMcpTemplate);
document.getElementById("mcpCallBtn").addEventListener("click", () => sendMcp(null));
document.getElementById("mcpListBtn").addEventListener("click", () =>
  sendMcp({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} })
);

(async () => {
  await loadScenarios();
  await loadReport();
  await checkPolicy();
  await initMcpConsole();
})();
</script>
</body>
</html>
"""


def _engine_for_scenario(
    scenario: str | None, base_transport: QnxTransport | None = None
) -> QnxCopilotEngine:
    if scenario and scenario in SCENARIOS:
        return QnxCopilotEngine(ReplaySimulatorTransport(scenario=scenario))
    if base_transport is not None:
        return QnxCopilotEngine(base_transport)
    return QnxCopilotEngine(ReplaySimulatorTransport(scenario=DEFAULT_SCENARIO))


class CopilotRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler for the embedded QNX MCP Copilot dashboard and APIs."""

    server_version = "QnxMcpCopilotHTTP/0.1"
    base_transport: QnxTransport | None = None
    default_scenario: str = DEFAULT_SCENARIO

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, indent=2, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        scenario = qs.get("scenario", [self.default_scenario])[0]

        if parsed.path == "/":
            body = DASHBOARD_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/scenarios":
            self._send_json(
                HTTPStatus.OK,
                {
                    "scenarios": list(SCENARIOS.keys()),
                    "default": self.default_scenario,
                    "mcp_tools": [t["name"] for t in TOOL_DEFINITIONS],
                },
            )
            return

        if parsed.path == "/api/report":
            engine = _engine_for_scenario(scenario, self.base_transport)
            report = engine.generate_incident_report()
            report.setdefault("target_health", engine.target_health())
            report.setdefault("process_tree", engine.process_tree())
            report.setdefault("priority_inversions", engine.detect_priority_inversions())
            report.setdefault("ipc_channels", engine.audit_ipc_channels())
            report.setdefault("slog2", engine.correlate_slog2())
            report.setdefault("memory_diff", engine.diff_memory_leaks())
            report.setdefault("trace_anomalies", engine.scan_trace_anomalies())
            self._send_json(HTTPStatus.OK, report)
            return

        if parsed.path == "/api/report.md":
            engine = _engine_for_scenario(scenario, self.base_transport)
            report = engine.generate_incident_report()
            md = report.get("markdown") or report.get("markdown_report") or (
                f"# QNX Incident Report ({scenario})\n\n"
                f"Health Score: {report.get('health_score', 'N/A')}\n"
            )
            body = str(md).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="qnx_incident_{scenario}.md"',
            )
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        scenario = qs.get("scenario", [self.default_scenario])[0]

        try:
            body = self._read_json_body()
        except Exception as exc:  # noqa: BLE001
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON: {exc}"})
            return

        if parsed.path == "/api/policy/check":
            command = str(body.get("command", ""))
            engine = _engine_for_scenario(scenario, self.base_transport)
            self._send_json(HTTPStatus.OK, engine.evaluate_policy(command))
            return

        if parsed.path == "/api/mcp":
            engine = _engine_for_scenario(scenario, self.base_transport)
            resp = handle_request(body, engine)
            if resp is None:
                self._send_json(HTTPStatus.OK, {"status": "accepted"})
            else:
                self._send_json(HTTPStatus.OK, resp)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    scenario: str = DEFAULT_SCENARIO,
    transport: QnxTransport | None = None,
) -> ThreadingHTTPServer:
    """Create a configured ThreadingHTTPServer for the QNX Web Dashboard."""

    class BoundHandler(CopilotRequestHandler):
        base_transport = transport
        default_scenario = scenario

    return ThreadingHTTPServer((host, port), BoundHandler)


def run_dashboard(
    host: str = "127.0.0.1",
    port: int = 8765,
    scenario: str = DEFAULT_SCENARIO,
    transport: QnxTransport | None = None,
) -> None:
    """Start the blocking Web Dashboard HTTP server."""
    server = create_server(
        host=host, port=port, scenario=scenario, transport=transport
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
