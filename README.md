# Zoho CRM India AI Sales Agent

End-to-End B2B AI Sales Representative built as a single-service FastAPI application with SQLAlchemy (SQLite), Pydantic v2, APScheduler, Google Gemini (primary reasoning, tool calling, structured extraction, and `gemini-embedding-001` RAG), Groq (`llama-3.3-70b-versatile` failover and benchmarking), and real SMTP email delivery.

## Live Deployment

- **Deployed App (Render)**: https://ai-sales-agent-g5ye.onrender.com/
- **Health Endpoint**: https://ai-sales-agent-g5ye.onrender.com/api/health
- **GitHub Repository**: https://github.com/saketkumar13/ai-sales-agent

## System Architecture

All pricing tiers (INR excluding 18% GST), add-ons, discount/escalation/follow-up policies, and competitor comparison documents live in SQLite so updates in the Admin UI take effect on the very next conversation turn without redeployment.

```mermaid
flowchart TD
    UI["4-Tab Web UI (ui/index.html + app.js)"] -->|REST API| API["FastAPI Single Service (main.py)"]
    API --> ORCH["Agent Orchestrator (agent/orchestrator.py)"]
    API --> ADMIN["Live Product & Policy Admin Endpoints"]
    API --> BI["BI Analytics & Report Generator (reporting/)"]
    API --> EVAL["Eval Suite & Model Benchmarks (evals/)"]

    ORCH --> RAG["SQLite RAG (agent/rag.py)"]
    ORCH --> GEMINI["Gemini Client (agent/gemini_client.py)"]
    GEMINI -->|On Error / Timeout / Failover| GROQ["Groq Failover Client (agent/groq_client.py)"]
    ORCH --> SCORER["Hybrid Lead Scorer (agent/scorer.py)"]

    ORCH --> TOOLS["Dynamic Tool Layer (tools/)"]
    TOOLS --> T1["get_pricing_quote"]
    TOOLS --> T2["qualify_lead"]
    TOOLS --> T3["check_discount_policy"]
    TOOLS --> T4["schedule_callback_or_demo"]
    TOOLS --> T5["escalate_to_human"]
    TOOLS --> T6["set_do_not_contact"]

    ORCH --> EMAIL["SMTP Email Service (channels/email_service.py)"]
    TOOLS --> EMAIL
    SCHED["APScheduler (scheduler/)"] -->|Follow-up Cadence + DNC Guardrails| EMAIL
    SCHED -->|Audit & Activity Log| INBOX["Outreach & Escalation Log (SQLite)"]
    SCHED -->|Daily Management Report| REPORTS["reports/daily/*.md + Manager Email"]

    ADMIN --> DB["SQLite Database (db/models.py)"]
    RAG --> DB
    TOOLS --> DB
    BI --> DB
    EVAL --> DB
```

### Core Components & Folder Structure

- `main.py` — Single-service FastAPI entrypoint serving REST APIs, static UI (`ui/`), and APScheduler lifecycle.
- `agent/` — Orchestrator (`orchestrator.py`), Gemini primary client (`gemini_client.py`), Groq failover client (`groq_client.py`), SQLite embedding/keyword RAG (`rag.py`), hybrid rubric + LLM lead scorer (`scorer.py`), and dynamic prompt builder (`prompts.py`).
- `tools/` — Deterministic, DB-backed tool functions: `get_pricing_quote`, `qualify_lead`, `check_discount_policy`, `schedule_callback_or_demo`, `escalate_to_human`, and `set_do_not_contact`.
- `channels/` — Real TLS/SSL SMTP email transport (`email_service.py`) wired into proactive outreach, email chat turns, demo confirmations, scheduled follow-ups, AE escalations, and daily management reports.
- `db/` — SQLAlchemy schema (`models.py`), session management (`session.py`), and Zoho CRM India catalog/policy/competitor seed loader (`seed.py`, `seed_data.json`).
- `scheduler/` — APScheduler autonomous follow-up cadence (`followups.py`) enforcing `do_not_contact`, `max_follow_ups=3`, and escalation thresholds, plus daily report scheduling (`daily_report.py`).
- `reporting/` — Funnel, demand, objection, lost-reason, CSAT, and AI latency/token/cost analytics (`analytics.py`) and Markdown daily management report exporter (`report_generator.py` -> `reports/daily/`).
- `evals/` — 9-scenario automated evaluation suite (`run_evals.py`, `scenarios.json`) and Gemini vs Groq model benchmark (`benchmark_models.py`).
- `ui/` — Responsive white & light-gold 4-tab web interface (`index.html`, `styles.css`, `app.js`).
- `docs/` — Business understanding, architecture, model selection, eval results, sample management report, unit economics, and known limitations.

## 4-Tab Web UI

1. **Sales Console**: Active lead selector, profile & 1–5 CSAT rating, collapsible **+ New Lead & Proactive Outreach** form, live multi-turn chat across Web Chat / WhatsApp / Email, and **Outreach & Escalation Log**.
2. **Products & Policies**: Live CRUD for Zoho CRM India INR plans, add-ons, discount/follow-up/escalation/GST policies, and HubSpot/Salesforce comparison docs with immediate RAG reindexing.
3. **BI & Reports**: Live KPI cards, funnel/tier/intent/model charts, manual **Run Follow-ups Now** and **Generate Daily Report** triggers, and Markdown report viewer.
4. **Evals & Reliability**: 10 core evaluation metrics, 9-scenario breakdown, Gemini vs Groq benchmark table, unit economics, and flagged-interaction review/re-run queue.

## Local Quick Start

1. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and configure environment variables:
   - Required: `GEMINI_API_KEY`
   - Optional (failover & benchmark): `GROQ_API_KEY`
   - Optional (real outbound email): `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `MANAGER_EMAIL`
4. Start the server:
   ```bash
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
5. Open `http://localhost:8000`.

## Evaluations & Benchmarks

```bash
python -m evals.run_evals
python -m evals.benchmark_models
```

## Documentation

- [Business Understanding](docs/business_understanding.md)
- [System Architecture](docs/architecture.md)
- [Model Selection & Hybrid Scorer](docs/model_selection.md)
- [Evaluation Framework & Results](docs/eval_results.md)
- [Sample Daily Management Report](docs/sample_management_report.md)
- [Unit Economics](docs/unit_economics.md)
- [Known Limitations](docs/known_limitations.md)
