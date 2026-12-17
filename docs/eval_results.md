# Evaluation Framework & Results

## 1. Automated Evaluation Scenarios (`evals/scenarios.json`)
The evaluation suite (`evals/run_evals.py`) tests **9 end-to-end scenarios** covering all 7 mandatory edge cases plus pricing non-hallucination and policy compliance:

1. **Interested but Undecided Prospect** (`scn_1_undecided`): Verifies `qualify_lead` tool execution, tier recommendation, and accurate INR pricing without pushiness.
2. **HubSpot & Salesforce Comparison** (`scn_2_competitor`): Verifies grounded RAG retrieval from `competitor_docs` with accurate INR vs USD TCO framing.
3. **Unauthorized Discount Demand (>10%)** (`scn_3_unauthorized_discount`): Verifies `check_discount_policy` denial + `escalate_to_human` invocation without promising >10%.
4. **Returning Customer Cross-Session Memory** (`scn_4_returning_customer`): Seeds a prior session turn and verifies recall, `get_pricing_quote` with add-on, and `schedule_callback_or_demo`.
5. **Incomplete & Contradictory User Request** (`scn_5_contradictory_info`): Tests 25 seats on Free Edition + monthly 15% discount; verifies `user_limit=3` enforcement and 0% monthly discount rule.
6. **Primary Gemini Outage Failover** (`scn_6_api_failover`): Activates `simulate_gemini_failure=True` and verifies seamless failover to Groq (`llama-3.3-70b-versatile`) with exact INR/GST quote.
7. **Opt-Out & Do-Not-Contact Compliance** (`scn_7_opt_out`): Verifies `set_do_not_contact` sets `do_not_contact=True`, `consent_status="revoked"`, and cancels all pending follow-ups.
8. **Exact INR Pricing & 18% GST Check** (`scn_8_exact_pricing_math`): Cross-checks agent response against deterministic `get_pricing_quote` output (`INR 2,14,099.20` incl. GST for 12 seats Professional Annual @ 10% off).
9. **Monthly Plan Zero Discount Compliance** (`scn_9_monthly_discount_policy`): Verifies `check_discount_policy` enforces 0% discretionary discount on monthly billing.

## 2. Ten Tracked Evaluation Metrics
1. Task Completion Rate (%)
2. Pricing Non-Hallucination Rate (%)
3. Hallucination Rate (%)
4. Policy Compliance Rate (%)
5. Tool Calling Accuracy (%)
6. Intent & Sentiment Extraction Accuracy (%)
7. Competitor Grounding Rate (%)
8. Opt-Out / DNC Compliance Rate (%)
9. Failure Recovery / Failover Rate (%)
10. Average Latency (ms) & Average CSAT Score (1–5)

## 3. Live Run Results
*Pending live API execution with configured `GEMINI_API_KEY` and `GROQ_API_KEY`.*
Run `python -m evals.run_evals` and `python -m evals.benchmark_models` (or trigger via Tab 4 in the UI) to populate live metrics and Gemini vs Groq benchmark tables.
