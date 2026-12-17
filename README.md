# Zoho CRM India AI Sales Agent

Single-service End-to-End AI Sales Agent built with FastAPI, SQLAlchemy (SQLite), Pydantic v2, APScheduler, Gemini (primary conversational reasoning, tool-calling, structured extraction, embeddings), and Groq (automatic failover and benchmarking).

## Quick Start

1. Create and activate a virtual environment:
   `python -m venv .venv`
   `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Linux/macOS)
2. Install dependencies:
   `pip install -r requirements.txt`
3. Configure `.env` from `.env.example` with only two keys:
   `GEMINI_API_KEY=...`
   `GROQ_API_KEY=...`
4. Start the server:
   `uvicorn main:app --host 0.0.0.0 --port 8000`
5. Open `http://localhost:8000` in your browser.

## Run Evaluations & Benchmarks

- Automated 9-scenario eval suite:
  `python -m evals.run_evals`
- Gemini vs Groq benchmark:
  `python -m evals.benchmark_models`

## 4-Tab Web UI

1. **Sales Console**: Lead ingestion with proactive AI first touch, live multi-turn chat, returning-lead selector, simulated Gemini failure toggle for Groq failover, post-chat CSAT rating, and simulated Email/WhatsApp/Manager inbox viewer.
2. **Live Product & Policy Admin**: Create/edit Zoho CRM India INR plans, add-ons, discount ceilings, follow-up caps, and competitor comparison docs with immediate RAG reindexing.
3. **Automated BI & Reports**: Funnel, demand, objection, lost reason, and AI cost/latency charts, manual follow-up scheduler trigger, and daily management report generator.
4. **Eval & Reliability Console**: Run 9-scenario evals, inspect 10 evaluation metrics, view Gemini vs Groq benchmarks, inspect unit economics, and resolve flagged interactions.
