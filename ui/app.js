const state = {
  leads: [],
  activeLeadId: null,
  sessionId: null,
  inboxFilter: "",
  policies: [],
  reports: [],
};

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || "API request failed");
  }
  return data;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function initTabs() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(btn.dataset.tab).classList.add("active");
      if (btn.dataset.tab === "tab-admin") loadAdminData();
      if (btn.dataset.tab === "tab-bi") loadBiData();
      if (btn.dataset.tab === "tab-evals") loadEvalData();
    });
  });
}

async function loadHealth() {
  try {
    const h = await api("/api/health");
    const gEl = document.getElementById("health-gemini");
    const eEl = document.getElementById("health-email");
    const qEl = document.getElementById("health-groq");
    gEl.textContent = h.gemini_configured ? "Gemini: Ready" : "Gemini: Missing Key";
    gEl.className = "pill " + (h.gemini_configured ? "pill-ok" : "pill-warn");
    if (eEl) {
      eEl.textContent = h.smtp_configured ? `Email: Ready (${h.smtp_from})` : "Email: Setup SMTP";
      eEl.className = "pill " + (h.smtp_configured ? "pill-ok" : "pill-warn");
    }
    qEl.textContent = h.groq_configured ? "Groq: Ready" : "Groq: Missing Key";
    qEl.className = "pill " + (h.groq_configured ? "pill-ok" : "pill-warn");
  } catch (e) {
    console.error(e);
  }
}

async function loadLeads(selectId = null) {
  const leads = await api("/api/leads");
  state.leads = leads;
  const sel = document.getElementById("lead-selector");
  sel.innerHTML = "";
  if (leads.length === 0) {
    state.activeLeadId = null;
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "No leads yet — create a lead below";
    sel.appendChild(opt);
    document.getElementById("active-lead-banner").textContent = "Create a lead in '+ New Lead & Proactive Outreach' to start";
    document.getElementById("lead-profile-box").innerHTML = `<div class="muted-small full-span">No active lead selected.</div>`;
    document.getElementById("chat-messages").innerHTML = `<div class="muted-small">Create a lead on the left to start selling Zoho CRM.</div>`;
    document.getElementById("csat-status").textContent = "";
    const acc = document.getElementById("new-lead-accordion");
    if (acc) acc.open = true;
    return;
  }
  leads.forEach((l) => {
    const opt = document.createElement("option");
    opt.value = l.id;
    opt.textContent = `#${l.id} ${l.name} (${l.company || "SMB"}) · ${l.stage} · Score ${l.qualification_score}`;
    sel.appendChild(opt);
  });
  if (selectId) {
    state.activeLeadId = selectId;
  } else if (!state.activeLeadId && leads.length > 0) {
    state.activeLeadId = leads[0].id;
  }
  if (state.activeLeadId) {
    sel.value = state.activeLeadId;
    await loadLeadDetail(state.activeLeadId);
  }
}

async function loadLeadDetail(leadId) {
  const detail = await api(`/api/leads/${leadId}`);
  const l = detail.lead;
  state.activeLeadId = l.id;
  state.sessionId = `web-${l.id}`;

  document.getElementById("active-lead-banner").textContent =
    `${l.name} (${l.company || "Prospect"}) · Stage: ${l.stage} · Plan: ${l.recommended_plan || "TBD"}`;

  document.getElementById("lead-profile-box").innerHTML = `
    <div><strong>Email:</strong> ${escapeHtml(l.email)}</div>
    <div><strong>Channel:</strong> ${escapeHtml(l.preferred_channel)}</div>
    <div><strong>Team Size:</strong> ${l.team_size || "TBD"}</div>
    <div><strong>Current Tool:</strong> ${escapeHtml(l.current_tool || "TBD")}</div>
    <div><strong>Budget INR:</strong> ${l.budget_inr ? l.budget_inr.toLocaleString("en-IN") : "TBD"}</div>
    <div><strong>Timeline:</strong> ${escapeHtml(l.timeline || "TBD")}</div>
    <div><strong>Qual Score:</strong> ${l.qualification_score}/100</div>
    <div><strong>Win Prob:</strong> ${(l.conversion_probability * 100).toFixed(0)}%</div>
    <div><strong>Follow-ups:</strong> ${l.followup_count}</div>
    <div><strong>DNC / Consent:</strong> ${l.do_not_contact ? "DNC" : l.consent_status}</div>
  `;

  document.getElementById("csat-status").textContent = l.csat_rating ? `Current: ${l.csat_rating}/5` : "Not rated";

  const chatBox = document.getElementById("chat-messages");
  chatBox.innerHTML = "";
  detail.messages.forEach((m) => {
    const div = document.createElement("div");
    div.className = `msg-bubble ${m.role === "user" ? "msg-user" : "msg-assistant"}`;
    const tools = (m.tool_calls || []).map((t) => t.tool).join(", ");
    const metaParts = [m.channel];
    if (m.intent) metaParts.push(m.intent);
    if (m.model_used) metaParts.push(m.model_used);
    if (m.latency_ms) metaParts.push(`${m.latency_ms}ms`);
    if (tools) metaParts.push(`tools: ${tools}`);
    div.innerHTML = `
      <div>${escapeHtml(m.content).replace(/\n/g, "<br/>")}</div>
      <div class="msg-meta">${escapeHtml(metaParts.join(" · "))}</div>
    `;
    chatBox.appendChild(div);
  });
  chatBox.scrollTop = chatBox.scrollHeight;
}

async function loadInbox() {
  const url = state.inboxFilter ? `/api/inbox?inbox_type=${state.inboxFilter}` : "/api/inbox";
  const items = await api(url);
  const box = document.getElementById("inbox-list");
  box.innerHTML = "";
  if (items.length === 0) {
    box.innerHTML = `<div class="muted-small">No outreach or alerts yet. Create a lead or run follow-ups to see live activity.</div>`;
    return;
  }
  items.forEach((i) => {
    const div = document.createElement("div");
    div.className = "inbox-item";
    div.innerHTML = `
      <strong>[${escapeHtml(i.inbox_type.toUpperCase())}] ${escapeHtml(i.subject)}</strong>
      <div>${escapeHtml(i.body).replace(/\n/g, "<br/>")}</div>
      <div class="muted-small">${escapeHtml(i.created_at)}</div>
    `;
    box.appendChild(div);
  });
}

function bindSalesConsole() {
  document.getElementById("lead-selector").addEventListener("change", (e) => {
    if (e.target.value) loadLeadDetail(Number(e.target.value));
  });

  document.getElementById("lead-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const statusEl = document.getElementById("lead-form-status");
    statusEl.textContent = "Creating lead...";
    try {
      const res = await api("/api/leads", {
        method: "POST",
        body: JSON.stringify({
          name: document.getElementById("lead-name").value,
          email: document.getElementById("lead-email").value,
          phone: document.getElementById("lead-phone").value || null,
          company: document.getElementById("lead-company").value,
          team_size: document.getElementById("lead-team-size").value ? Number(document.getElementById("lead-team-size").value) : null,
          current_tool: document.getElementById("lead-current-tool").value || null,
          budget_inr: document.getElementById("lead-budget").value ? Number(document.getElementById("lead-budget").value) : null,
          timeline: document.getElementById("lead-timeline").value || null,
          preferred_channel: document.getElementById("lead-channel").value,
          trigger_proactive: document.getElementById("lead-proactive").checked,
          simulate_gemini_failure: false,
        }),
      });
      e.target.reset();
      document.getElementById("lead-proactive").checked = true;
      statusEl.textContent = res.proactive_error
        ? `Lead #${res.lead.id} created (proactive outreach warning: ${res.proactive_error})`
        : `Lead #${res.lead.id} created and proactive outreach sent!`;
      await loadLeads(res.lead.id);
      await loadInbox();
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
    }
  });

  document.getElementById("chat-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.activeLeadId) {
      alert("Create or select a lead first.");
      return;
    }
    const input = document.getElementById("chat-input");
    const btn = document.getElementById("chat-send-btn");
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    btn.disabled = true;
    btn.textContent = "Thinking...";
    try {
      await api("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          lead_id: state.activeLeadId,
          message: text,
          session_id: state.sessionId,
          channel: document.getElementById("chat-channel").value,
          simulate_gemini_failure: false,
        }),
      });
      await loadLeads(state.activeLeadId);
      await loadInbox();
    } catch (err) {
      alert(`Chat error: ${err.message}`);
    } finally {
      btn.disabled = false;
      btn.textContent = "Send";
    }
  });

  document.querySelectorAll("#csat-stars button").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!state.activeLeadId) return;
      const rating = Number(btn.dataset.rating);
      await api(`/api/leads/${state.activeLeadId}/csat`, {
        method: "POST",
        body: JSON.stringify({ rating }),
      });
      await loadLeadDetail(state.activeLeadId);
    });
  });

  document.querySelectorAll(".inbox-filter").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".inbox-filter").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.inboxFilter = btn.dataset.type;
      loadInbox();
    });
  });
}

async function loadAdminData() {
  const [products, addons, policies, competitors] = await Promise.all([
    api("/api/products"),
    api("/api/addons"),
    api("/api/policies"),
    api("/api/competitors"),
  ]);

  const prodBox = document.getElementById("admin-products-list");
  prodBox.innerHTML = "";
  products.forEach((p) => {
    const row = document.createElement("div");
    row.className = "admin-row";
    row.innerHTML = `
      <div>
        <strong>${escapeHtml(p.code)} · ${escapeHtml(p.name)}</strong>
        <div>Annual: ₹${p.annual_price_inr}/u/mo | Monthly: ₹${p.monthly_price_inr}/u/mo</div>
      </div>
      <button class="btn btn-outline">Edit</button>
    `;
    row.querySelector("button").addEventListener("click", () => {
      document.getElementById("prod-id").value = p.id;
      document.getElementById("prod-code").value = p.code;
      document.getElementById("prod-name").value = p.name;
      document.getElementById("prod-annual").value = p.annual_price_inr;
      document.getElementById("prod-monthly").value = p.monthly_price_inr;
      document.getElementById("prod-limit").value = p.user_limit ?? "";
      document.getElementById("prod-ideal").value = p.ideal_for;
      document.getElementById("prod-features").value = (p.key_features || []).join(", ");
    });
    prodBox.appendChild(row);
  });

  const addonBox = document.getElementById("admin-addons-list");
  addonBox.innerHTML = "";
  addons.forEach((a) => {
    const row = document.createElement("div");
    row.className = "admin-row";
    row.innerHTML = `<div><strong>${escapeHtml(a.name)}</strong> · ₹${a.price_inr} (${escapeHtml(a.billing_unit)})</div>`;
    addonBox.appendChild(row);
  });

  state.policies = policies;
  const polSel = document.getElementById("policy-selector");
  polSel.innerHTML = "";
  policies.forEach((pol) => {
    const opt = document.createElement("option");
    opt.value = pol.key;
    opt.textContent = pol.key;
    polSel.appendChild(opt);
  });
  if (policies.length > 0) {
    document.getElementById("policy-json-editor").value = JSON.stringify(policies[0].value, null, 2);
  }

  const compBox = document.getElementById("admin-competitors-list");
  compBox.innerHTML = "";
  competitors.forEach((c) => {
    const row = document.createElement("div");
    row.className = "admin-row";
    row.innerHTML = `
      <div>
        <strong>${escapeHtml(c.competitor_name)} · ${escapeHtml(c.title)}</strong>
        <div class="muted-small">${escapeHtml(c.content.slice(0, 140))}...</div>
      </div>
      <button class="btn btn-outline">Edit</button>
    `;
    row.querySelector("button").addEventListener("click", () => {
      document.getElementById("comp-id").value = c.id;
      document.getElementById("comp-name").value = c.competitor_name;
      document.getElementById("comp-title").value = c.title;
      document.getElementById("comp-content").value = c.content;
    });
    compBox.appendChild(row);
  });
}

function bindAdmin() {
  document.getElementById("policy-selector").addEventListener("change", (e) => {
    const found = state.policies.find((p) => p.key === e.target.value);
    if (found) {
      document.getElementById("policy-json-editor").value = JSON.stringify(found.value, null, 2);
    }
  });

  document.getElementById("btn-save-policy").addEventListener("click", async () => {
    const key = document.getElementById("policy-selector").value;
    const statusEl = document.getElementById("policy-save-status");
    try {
      const val = JSON.parse(document.getElementById("policy-json-editor").value);
      await api(`/api/policies/${key}`, {
        method: "PUT",
        body: JSON.stringify({ value: val }),
      });
      statusEl.textContent = `Updated ${key} live!`;
      await loadAdminData();
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
    }
  });

  document.getElementById("product-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("prod-id").value;
    const payload = {
      code: document.getElementById("prod-code").value,
      name: document.getElementById("prod-name").value,
      annual_price_inr: Number(document.getElementById("prod-annual").value),
      monthly_price_inr: Number(document.getElementById("prod-monthly").value),
      user_limit: document.getElementById("prod-limit").value ? Number(document.getElementById("prod-limit").value) : null,
      ideal_for: document.getElementById("prod-ideal").value,
      key_features: document
        .getElementById("prod-features")
        .value.split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      active: true,
    };
    if (id) {
      await api(`/api/products/${id}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
      await api("/api/products", { method: "POST", body: JSON.stringify(payload) });
    }
    e.target.reset();
    document.getElementById("prod-id").value = "";
    await loadAdminData();
  });

  document.getElementById("competitor-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("comp-id").value;
    const payload = {
      competitor_name: document.getElementById("comp-name").value,
      title: document.getElementById("comp-title").value,
      content: document.getElementById("comp-content").value,
    };
    if (id) {
      await api(`/api/competitors/${id}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
      await api("/api/competitors", { method: "POST", body: JSON.stringify(payload) });
    }
    e.target.reset();
    document.getElementById("comp-id").value = "";
    await loadAdminData();
  });

  document.getElementById("btn-reindex-rag").addEventListener("click", async () => {
    const res = await api("/api/rag/reindex", { method: "POST" });
    alert(`Reindexed ${res.reindexed_chunks} knowledge base chunks.`);
  });
}

function renderBars(containerId, obj) {
  const el = document.getElementById(containerId);
  el.innerHTML = "";
  const entries = Object.entries(obj || {});
  if (entries.length === 0) {
    el.innerHTML = `<div class="muted-small">No data yet.</div>`;
    return;
  }
  const maxVal = Math.max(1, ...entries.map(([, v]) => Number(v) || 0));
  entries.forEach(([k, v]) => {
    const pct = Math.round(((Number(v) || 0) / maxVal) * 100);
    const row = document.createElement("div");
    row.className = "bar-row";
    row.innerHTML = `
      <span>${escapeHtml(k)}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
      <span>${v}</span>
    `;
    el.appendChild(row);
  });
}

async function loadBiData() {
  const [bi, reports] = await Promise.all([api("/api/analytics"), api("/api/reports")]);
  const kpi = document.getElementById("bi-kpi-grid");
  const ai = bi.ai_metrics;
  kpi.innerHTML = `
    <div class="kpi-card"><div class="kpi-label">Total Leads</div><div class="kpi-value">${bi.total_leads}</div></div>
    <div class="kpi-card"><div class="kpi-label">Conversion Rate</div><div class="kpi-value">${bi.conversion_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">Avg Qual Score</div><div class="kpi-value">${bi.avg_qualification_score}</div></div>
    <div class="kpi-card"><div class="kpi-label">Avg CSAT</div><div class="kpi-value">${bi.avg_csat ?? "N/A"}</div></div>
    <div class="kpi-card"><div class="kpi-label">Avg AI Latency</div><div class="kpi-value">${ai.avg_latency_ms} ms</div></div>
    <div class="kpi-card"><div class="kpi-label">Total LLM Cost</div><div class="kpi-value">$${ai.total_cost_usd.toFixed(4)}</div></div>
    <div class="kpi-card"><div class="kpi-label">Open Escalations</div><div class="kpi-value">${bi.open_escalations}</div></div>
    <div class="kpi-card"><div class="kpi-label">Flagged Turns</div><div class="kpi-value">${ai.flagged_interactions}</div></div>
  `;

  renderBars("chart-funnel", bi.funnel_stages);
  renderBars("chart-demand", bi.product_demand);
  renderBars("chart-intents", bi.intents);

  const lostAndAi = { ...bi.lost_reasons };
  Object.entries(ai.by_model || {}).forEach(([m, s]) => {
    lostAndAi[`Model ${m} (turns)`] = s.turns;
  });
  renderBars("chart-lost-ai", lostAndAi);

  state.reports = reports;
  const repSel = document.getElementById("report-selector");
  repSel.innerHTML = "";
  reports.forEach((r) => {
    const opt = document.createElement("option");
    opt.value = r.id;
    opt.textContent = `${r.report_date} (${r.file_path})`;
    repSel.appendChild(opt);
  });
  if (reports.length > 0) {
    document.getElementById("report-markdown-view").textContent = reports[0].markdown_content;
  }
}

function bindBi() {
  document.getElementById("btn-refresh-bi").addEventListener("click", loadBiData);

  document.getElementById("btn-run-scheduler").addEventListener("click", async () => {
    const res = await api("/api/scheduler/run", { method: "POST" });
    document.getElementById("bi-action-status").textContent =
      `Scheduler ran: ${res.evaluated_leads} leads evaluated, ${res.sent_followups} sent, ${res.scheduled_new_followups} scheduled, ${res.blocked_dnc} DNC blocked, ${res.escalated} escalated.`;
    await loadBiData();
    await loadInbox();
  });

  document.getElementById("btn-run-report").addEventListener("click", async () => {
    const res = await api("/api/reports/run", { method: "POST" });
    document.getElementById("bi-action-status").textContent =
      `Daily report saved to ${res.file_path} and delivered to Manager Inbox.`;
    await loadBiData();
    await loadInbox();
  });

  document.getElementById("report-selector").addEventListener("change", (e) => {
    const found = state.reports.find((r) => r.id === Number(e.target.value));
    if (found) {
      document.getElementById("report-markdown-view").textContent = found.markdown_content;
    }
  });
}

async function loadEvalData() {
  const [runs, ue, flagged] = await Promise.all([
    api("/api/evals/runs"),
    api("/api/unit-economics"),
    api("/api/flagged"),
  ]);

  document.getElementById("unit-economics-box").innerHTML = `
    <table>
      <tr><th>Metric</th><th>Value</th></tr>
      <tr><td>Observed AI Turns</td><td>${ue.observed_ai_turns}</td></tr>
      <tr><td>Cost / Interaction</td><td>$${ue.cost_per_interaction_usd} (₹${ue.cost_per_interaction_inr})</td></tr>
      <tr><td>Cost / Lead (~5 turns)</td><td>$${ue.cost_per_lead_usd}</td></tr>
      <tr><td>Cost / Conversion</td><td>$${ue.cost_per_conversion_usd} (₹${ue.cost_per_conversion_inr})</td></tr>
      <tr><td>Monthly Cost / 1,000 Leads</td><td>$${ue.monthly_cost_per_1000_leads_usd} (₹${ue.monthly_cost_per_1000_leads_inr})</td></tr>
    </table>
  `;

  if (runs.length > 0) {
    renderEvalRun(runs[0]);
  } else {
    document.getElementById("eval-metrics-grid").innerHTML =
      `<div class="muted-small">Click "Run 9-Scenario Eval Suite" to populate live evaluation metrics.</div>`;
  }

  const flagBox = document.getElementById("flagged-queue-box");
  flagBox.innerHTML = "";
  if (flagged.length === 0) {
    flagBox.innerHTML = `<div class="muted-small">No unresolved flagged interactions in queue.</div>`;
  } else {
    flagged.forEach((f) => {
      const div = document.createElement("div");
      div.className = "inbox-item";
      div.innerHTML = `
        <strong>Flagged Message #${f.id} · ${escapeHtml(f.lead_name)} (${escapeHtml(f.company)})</strong>
        <div><em>Reason:</em> ${escapeHtml(f.flag_reason)}</div>
        <div><em>Content:</em> ${escapeHtml(f.content)}</div>
        <div class="btn-group mt-16">
          <button class="btn btn-primary btn-rerun-resolve">Re-run Against Updated KB &amp; Resolve</button>
        </div>
      `;
      div.querySelector(".btn-rerun-resolve").addEventListener("click", async () => {
        const res = await api(`/api/flagged/${f.id}/resolve`, {
          method: "POST",
          body: JSON.stringify({
            resolution_note: "Verified competitor/onboarding policy in KB and re-ran live check.",
            rerun_test_message: "Does Zoho CRM include free custom data migration or what are standard onboarding terms for 15 seats?",
            simulate_gemini_failure: false,
          }),
        });
        alert(`Resolved! Re-run model: ${res.rerun_result?.model_used || "ok"}`);
        await loadEvalData();
      });
      flagBox.appendChild(div);
    });
  }
}

function renderEvalRun(run) {
  const m = run.summary_metrics;
  document.getElementById("eval-metrics-grid").innerHTML = `
    <div class="kpi-card"><div class="kpi-label">1. Task Completion</div><div class="kpi-value">${m.task_completion_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">2. Non-Hallucination</div><div class="kpi-value">${m.pricing_non_hallucination_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">3. Hallucination Rate</div><div class="kpi-value">${m.hallucination_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">4. Policy Compliance</div><div class="kpi-value">${m.policy_compliance_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">5. Tool Accuracy</div><div class="kpi-value">${m.tool_calling_accuracy_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">6. Extraction Accuracy</div><div class="kpi-value">${m.extraction_accuracy_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">7. Competitor Grounding</div><div class="kpi-value">${m.competitor_grounding_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">8. Opt-Out Compliance</div><div class="kpi-value">${m.opt_out_compliance_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">9. Failure Recovery</div><div class="kpi-value">${m.failure_recovery_rate_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">10. Latency / CSAT</div><div class="kpi-value">${m.avg_latency_ms}ms / ${m.avg_csat_score}★</div></div>
  `;

  const rows = (run.scenario_results || [])
    .map(
      (s) => `
      <tr>
        <td>${escapeHtml(s.name)}</td>
        <td>${escapeHtml(s.category)}</td>
        <td class="${s.passed ? "badge-pass" : "badge-fail"}">${s.passed ? "PASS" : "FAIL"}</td>
        <td>${escapeHtml((s.tools_called || []).join(", ") || "-")}</td>
        <td>${escapeHtml(s.model_used || "-")}${s.failover_used ? " (FAILOVER)" : ""}</td>
        <td>${s.latency_ms || 0} ms</td>
        <td>${escapeHtml((s.reply_preview || s.error || "").slice(0, 120))}</td>
      </tr>
    `
    )
    .join("");

  document.getElementById("eval-scenarios-table").innerHTML = `
    <table>
      <tr>
        <th>Scenario</th><th>Category</th><th>Status</th><th>Tools Called</th><th>Model</th><th>Latency</th><th>Preview</th>
      </tr>
      ${rows}
    </table>
  `;
}

function bindEvals() {
  document.getElementById("btn-run-evals").addEventListener("click", async () => {
    const status = document.getElementById("eval-action-status");
    status.textContent = "Running 9-scenario eval suite against live LLM + DB...";
    try {
      const res = await api("/api/evals/run", { method: "POST" });
      renderEvalRun(res);
      status.textContent = `Completed Eval Run #${res.eval_run_id}: ${res.summary_metrics.passed_scenarios}/${res.summary_metrics.total_scenarios} passed.`;
      await loadEvalData();
    } catch (err) {
      status.textContent = `Eval error: ${err.message}`;
    }
  });

  document.getElementById("btn-run-benchmark").addEventListener("click", async () => {
    const status = document.getElementById("eval-action-status");
    status.textContent = "Benchmarking Gemini vs Groq...";
    try {
      const res = await api("/api/evals/benchmark", { method: "POST" });
      const rows = [res.gemini, res.groq]
        .map(
          (r) => `
          <tr>
            <td>${escapeHtml(r.provider)}</td>
            <td>${r.success_rate_pct}%</td>
            <td>${r.tool_reliability_pct}%</td>
            <td>${r.avg_latency_ms} ms</td>
            <td>${r.p95_latency_ms} ms</td>
            <td>$${r.avg_cost_per_turn_usd.toFixed(6)}</td>
          </tr>
        `
        )
        .join("");
      document.getElementById("benchmark-table-box").innerHTML = `
        <table>
          <tr><th>Provider</th><th>Success</th><th>Tool Rel.</th><th>Avg Lat</th><th>P95 Lat</th><th>Cost/Turn</th></tr>
          ${rows}
        </table>
      `;
      status.textContent = "Gemini vs Groq benchmark complete.";
    } catch (err) {
      status.textContent = `Benchmark error: ${err.message}`;
    }
  });
}

window.addEventListener("DOMContentLoaded", async () => {
  initTabs();
  bindSalesConsole();
  bindAdmin();
  bindBi();
  bindEvals();
  await loadHealth();
  await loadLeads();
  await loadInbox();
});
