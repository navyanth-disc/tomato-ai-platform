"""
[ZONE: gateway_services | LAYER: orchestration] gateway_services/llm_gateway/orchestration/visualizer.py
Role: Live Backend Visualizer HTML served at GET /visualize for Antigravity Browser inspection.
Pre-Flow (Upstream): Browser requests to GET /visualize handled by llm_gateway/orchestration/app.py.
Functional Flow (This File): Renders dark-mode dashboard polling /api/eval/providers, /api/demo/telemetry, and triggering live chaos/chat tests.
Post-Flow (Downstream): Displays live breaker state, cache hit rate, PII redactions, and tomato:traces stream entries in browser.
"""

VISUALIZER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tomato AI — Live Backend Telemetry & Pipeline Visualizer</title>
  <style>
    :root { color-scheme: dark; --bg: #0b1020; --card: #121a2f; --border: #243152; --text: #e6ecf8; --muted: #8ea0c6; --ok: #22c55e; --warn: #f59e0b; --err: #ef4444; --accent: #6366f1; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: ui-sans-serif, system-ui, sans-serif; background: var(--bg); color: var(--text); padding: 20px; }
    .wrap { max-width: 1200px; margin: 0 auto; display: grid; gap: 16px; }
    .header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; border-bottom: 1px solid var(--border); padding-bottom: 12px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 14px; }
    .label { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
    .val { font-size: 22px; font-weight: 700; margin-top: 4px; font-family: ui-monospace, monospace; }
    .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }
    .ok { background: rgba(34,197,94,.16); color: var(--ok); }
    .warn { background: rgba(245,158,11,.16); color: var(--warn); }
    .err { background: rgba(239,68,68,.16); color: var(--err); }
    button { background: var(--accent); color: white; border: none; padding: 8px 14px; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 13px; }
    button.sec { background: #1e2947; border: 1px solid var(--border); }
    input, select { background: #0b1020; color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 8px; font-size: 13px; }
    pre { background: #080c18; border: 1px solid var(--border); border-radius: 8px; padding: 12px; font-size: 12px; overflow-x: auto; max-height: 280px; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; }
    th, td { text-align: left; padding: 8px; border-bottom: 1px solid var(--border); font-family: ui-monospace, monospace; }
    th { color: var(--muted); }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <div>
        <h1 style="margin:0;font-size:20px;">Tomato AI — Live Backend Hot-Path Visualizer</h1>
        <div style="font-size:13px;color:var(--muted);margin-top:4px;">Real-time inspection of Gateway Breakers, Cache Hit Rate, PII Guardrails &amp; Redis Stream (tomato:traces)</div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        <a href="/docs" style="color:#93c5fd;font-size:13px;">Swagger /docs</a>
        <button onclick="refreshState()">Refresh Telemetry</button>
      </div>
    </div>

    <div class="grid">
      <div class="card"><div class="label">Gemini Circuit Breaker</div><div id="brGemini" class="val">—</div></div>
      <div class="card"><div class="label">Groq Circuit Breaker</div><div id="brGroq" class="val">—</div></div>
      <div class="card"><div class="label">Semantic Cache Hit Rate</div><div id="cacheRate" class="val">0%</div></div>
      <div class="card"><div class="label">Redis Stream Queue (tomato:traces)</div><div id="streamLen" class="val">0</div></div>
    </div>

    <div class="card" style="display:grid;gap:10px;">
      <div class="label">Live Hot-Path Probe (Tests Auth -> RPM -> INR -> PII Scrub -> Cache -> Router -> XADD)</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <input id="probePrompt" style="flex:1;min-width:260px;" value="My phone is 9876543210 and PAN is ABCDE1234F. How do Tomato refunds work?" />
        <select id="chaosSelect">
          <option value="">Normal (No Chaos)</option>
          <option value="fail-provider=gemini">X-Tomato-Chaos: fail-provider=gemini</option>
          <option value="fail-provider=groq">X-Tomato-Chaos: fail-provider=groq</option>
        </select>
        <button onclick="runProbe()">Fire Request</button>
        <button class="sec" onclick="runProbe(true)">Fire Repeat (Test Cache Hit)</button>
      </div>
      <pre id="probeOutput">Click "Fire Request" to create a test team via /api/eval/team and execute a live gateway call...</pre>
    </div>

    <div class="card">
      <div class="label" style="margin-bottom:8px;">Recent Redis Stream Trace Receipts (XADD output — Off Hot Path Boundary)</div>
      <div style="overflow-x:auto;">
        <table>
          <thead><tr><th>Trace ID</th><th>Provider</th><th>Model</th><th>Cache Hit</th><th>Fallback</th><th>Tokens</th><th>Cost ₹</th><th>Overhead ms</th><th>Redacted Prompt</th></tr></thead>
          <tbody id="traceBody"><tr><td colspan="9" style="color:var(--muted);">No traces yet.</td></tr></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    let demoApiKey = null;
    async function refreshState() {
      const res = await fetch('/api/backend/state');
      const data = await res.json();
      const g = data.breakers?.gemini || { state: 'CLOSED', failures: 0 };
      const q = data.breakers?.groq || { state: 'CLOSED', failures: 0 };
      document.getElementById('brGemini').innerHTML = `<span class="pill ${g.state==='CLOSED'?'ok':g.state==='OPEN'?'err':'warn'}">${g.state}</span> <span style="font-size:13px;color:var(--muted);">(${g.failures} fails)</span>`;
      document.getElementById('brGroq').innerHTML = `<span class="pill ${q.state==='CLOSED'?'ok':q.state==='OPEN'?'err':'warn'}">${q.state}</span> <span style="font-size:13px;color:var(--muted);">(${q.failures} fails)</span>`;
      document.getElementById('cacheRate').textContent = `${data.cache_hit_rate_pct}% (${data.cache_hits}/${data.cache_lookups})`;
      document.getElementById('streamLen').textContent = `${data.stream_length} events`;

      const tbody = document.getElementById('traceBody');
      if (!data.recent_traces?.length) {
        tbody.innerHTML = '<tr><td colspan="9" style="color:var(--muted);">No traces yet.</td></tr>';
        return;
      }
      tbody.innerHTML = data.recent_traces.map(t => `
        <tr>
          <td>${(t.trace_id||'').slice(0,8)}</td>
          <td>${t.provider||'-'}</td>
          <td>${t.model||'-'}</td>
          <td>${t.cache_hit==='true' ? '<span class="pill ok">HIT ₹0</span>' : 'MISS'}</td>
          <td>${t.fallback_used==='true' ? '<span class="pill warn">FALLBACK</span>' : 'no'}</td>
          <td>${Number(t.input_tokens||0)+Number(t.output_tokens||0)}</td>
          <td>₹${t.cost_inr||'0'}</td>
          <td>${t.gateway_overhead_ms||'0'} ms</td>
          <td>${(t.redacted_prompt||'').slice(0,70)}</td>
        </tr>`).join('');
    }

    async function runProbe() {
      if (!demoApiKey) {
        const tRes = await fetch('/api/eval/team', {
          method: 'POST',
          headers: {'Content-Type':'application/json'},
          body: JSON.stringify({ rpm: 60, budget_inr: 500, blocked_topics: ['crypto'] })
        });
        const tData = await tRes.json();
        demoApiKey = tData.api_key;
      }
      const headers = { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + demoApiKey };
      const chaos = document.getElementById('chaosSelect').value;
      if (chaos) headers['X-Tomato-Chaos'] = chaos;

      const resp = await fetch('/v1/chat/completions', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          model: 'auto',
          temperature: chaos ? 0.9 : 0.1,
          messages: [{ role: 'user', content: document.getElementById('probePrompt').value }]
        })
      });
      const json = await resp.json();
      document.getElementById('probeOutput').textContent = JSON.stringify(json, null, 2);
      await refreshState();
    }

    refreshState();
    setInterval(refreshState, 3000);
  </script>
</body>
</html>
"""

