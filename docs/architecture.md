# System Architecture

## Overview
The application is a single-service FastAPI backend serving a 4-tab responsive HTML/JS/CSS frontend, backed by SQLAlchemy + SQLite, APScheduler background jobs, Google Gemini (primary LLM + `gemini-embedding-001` RAG), Groq (`llama-3.3-70b-versatile` automatic failover + benchmarking), and real TLS/SSL SMTP email transport (`channels/email_service.py`). All pricing, add-ons, policies, and competitor docs live in SQLite so admin updates take effect immediately on the next conversation turn.

## Architecture Diagram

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

## Key Architectural Decisions
- **Database-Driven Ground Truth**: Zero hardcoded pricing tables or decision trees in prompts. `agent/prompts.py` compiles live catalog, add-on, and policy context from SQLite per turn, while `tools/pricing.py` and `tools/discount_policy.py` compute exact INR/GST totals and policy checks deterministically.
- **Resilient Dual-Provider Execution**: Every conversational turn and structured extraction tries Gemini first (`gemini-2.5-flash`) and transparently fails over to Groq (`llama-3.3-70b-versatile`) on exception, missing key, or simulated outage toggle, logging `model_used`, `latency_ms`, tokens, and cost per turn.
- **Hybrid RAG with Offline Fallback**: `agent/rag.py` persists Gemini `gemini-embedding-001` vectors in SQLite (`rag_embeddings` and `competitor_docs.embedding_json`) and falls back seamlessly to cosine-normalized keyword scoring whenever Gemini embeddings are unavailable.
- **Real SMTP Outbound Transport + Audit Log**: `channels/email_service.py` dispatches real TLS/SSL emails across proactive outreach, email chat turns, demo confirmations, follow-ups, escalations, and daily reports when `SMTP_*` variables are configured, while recording every outbound/alert event in SQLite for full visibility.
- **Cross-Session Memory**: `agent/prompts.py` loads historical `messages` across prior `session_id`s for a `lead_id` and injects a condensed cross-session memory block alongside the active session's turn history.
