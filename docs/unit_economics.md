# Unit Economics Analysis

## 1. Token & Pricing Assumptions
- **Primary LLM (`gemini-2.5-flash`)**: $0.15 / 1M input tokens, $0.60 / 1M output tokens.
- **Failover LLM (`llama-3.3-70b-versatile` via Groq)**: $0.59 / 1M input tokens, $0.79 / 1M output tokens.
- **Typical Turn Profile** (observed in seeded interactions & orchestration): ~1,150 input tokens (live catalog + RAG chunks + conversation memory + tool definitions + extraction call) and ~140 output tokens.
- **USD/INR Reference Rate**: 84.0 INR / USD.

## 2. Per-Interaction & Per-Lead Cost
Using the `gemini-2.5-flash` primary path:
- **Cost per turn**:
  `(1,150 × $0.15 + 140 × $0.60) / 1,000,000 = $0.0002565 USD` (~**INR 0.0215 per turn**).
- **Average conversation length**: 5 AI turns per lead (1 proactive outreach + 3 discovery/objection/quote turns + 1 booking/close turn), plus up to 3 scheduled follow-ups.
- **Cost per lead (5–8 turns)**: ~$0.0013 – $0.0021 USD (**INR 0.11 – 0.18 per lead**).

## 3. Cost per Conversion & Monthly Cost per 1,000 Leads
- Assuming a conservative **15% lead-to-demo conversion rate** (and ~16.7% baseline in seeded funnel):
  - **Cost per demo conversion**: `$0.0015 / 0.15 = $0.010 USD` (**~INR 0.84 per booked demo**).
  - Even at a 5% failover rate to Groq and generous 8 turns/lead, cost per conversion stays under **INR 2.00**.
- **Monthly AI inference cost per 1,000 leads**:
  - `1,000 leads × $0.0015 = $1.50 USD/month` (**~INR 126/month**).
- **ROI vs Deal Value**:
  - A single 12-seat Zoho CRM Professional Annual deal generates **INR 2,01,600 ARR** (excl. GST). LLM inference cost represents `< 0.001%` of contract value, while eliminating manual ISR first-touch delays and quoting errors.

Live unit economics computed from actual DB message telemetry are exposed at `GET /api/unit-economics` and in Tab 4 of the UI.
