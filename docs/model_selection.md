# Model Selection & Hybrid Scorer Rationale

## 1. Primary Model: Google Gemini (`gemini-2.5-flash` + `gemini-embedding-001`)
- **Why chosen**: Strong native function-calling adherence, structured JSON extraction (`response_mime_type="application/json"`), low per-token cost (~$0.15/1M input, ~$0.60/1M output), and unified API key (`GEMINI_API_KEY`) for both reasoning and embeddings (`gemini-embedding-001`).
- **Alternatives considered**:
  - *Larger frontier reasoning models (e.g., Gemini Pro / GPT-4o)*: Higher latency (1.8–3.5s/turn) and 5–10x higher token cost, unnecessary when deterministic math and policy rules are offloaded to Python tools (`get_pricing_quote`, `check_discount_policy`).
  - *Open-weights local models (Ollama)*: Adds GPU/RAM infrastructure requirements incompatible with lightweight single-service Render deployment.

## 2. Failover & Benchmark Model: Groq (`llama-3.3-70b-versatile`)
- **Why chosen**: Sub-second inference speed via Groq LPU, reliable OpenAI-compatible tool calling and JSON object mode, and strict isolation using only `GROQ_API_KEY`.
- **Trade-offs**: Slightly higher cost per 1M input tokens (~$0.59/1M) than Gemini Flash, and requires a separate keyword fallback for RAG embeddings during a Gemini outage. Pairing Gemini primary + Groq failover gives both minimal steady-state cost and high availability.

## 3. Hybrid Lead Scorer Rationale (`agent/scorer.py`)
Pure LLM lead scoring fluctuates across turns and lacks auditability for Indian sales managers. Conversely, pure rule-based scoring misses conversational buying intent and sentiment shifts. Our hybrid scorer combines:
1. **Deterministic Weighted Rubric (0–100 points)**:
   - `team_size` (up to 25 pts: ≥25 seats = 25, 10–24 = 20, 4–9 = 14)
   - `budget_fit` (up to 25 pts: compares `budget_inr` against live DB annual tier cost)
   - `timeline` (up to 20 pts: immediate/weeks = 20, this month = 15, next quarter = 10)
   - `sentiment` (up to 15 pts: maps extracted `sentiment_score` ∈ [-1, 1] linearly)
   - `objections_resolved` (up to 15 pts: maps `objections_resolved_ratio` ∈ [0, 1])
2. **Blended Conversion Probability**: `0.60 × (formula_score / 100) + 0.40 × llm_conversion_probability`, bounded by hard stage invariants (`converted` ≥ 0.92, `lost`/`do_not_contact` ≤ 0.05).

## 4. Why STT/TTS Voice Was Omitted for B2B SaaS
- **Channel Fit**: Indian SMB B2B SaaS CRM evaluations predominantly happen over **WhatsApp, Email, and Web Chat**, where buyers expect shareable INR/GST tables, feature matrices, and asynchronous review with finance/founders.
- **Accuracy & Auditability**: Exact tier names, seat counts, GST totals, and opt-out consent require zero-ambiguity text logs and deterministic compliance trails rather than noisy ASR transcripts.
- **Unit Economics**: Adding real-time STT/TTS pipelines increases per-lead inference cost by 5–15x and introduces telephony dependencies (Twilio/WebRTC) outside the lean two-key architecture.
