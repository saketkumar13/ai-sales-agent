# Sample Daily Management Report

Below is an actual auto-generated management report produced by `reporting/report_generator.py` and delivered to both `reports/daily/` and the simulated Manager Inbox.

```markdown
# Zoho CRM India AI Sales Agent - Daily Management Report (2026-12-17)

## 1. Executive Funnel Summary
- **Total Leads**: 6
- **Conversion Rate**: 16.67%
- **Avg Qualification Score**: 70.0 / 100
- **Avg Conversion Probability**: 0.532
- **Avg CSAT Rating**: 4.2 (5 responses)
- **Open AE Escalations**: 2 (Total: 2)

### Funnel Stages
- `new`: 1
- `qualified`: 1
- `undecided`: 1
- `returning`: 1
- `lost`: 1
- `converted`: 1

## 2. Product-Level Demand (Recommended Tier)
- **PROFESSIONAL**: 2 lead(s)
- **STANDARD**: 1 lead(s)
- **ENTERPRISE**: 3 lead(s)

## 3. Intents, Objections & Lost Reasons
### Observed Intents
- `pricing_and_discovery`: 1
- `product_recommendation`: 1
- `quote_request`: 1
- `pricing_quote`: 1
- `competitor_comparison`: 1
- `objection_handling`: 1
- `clarification`: 1
- `returning_inquiry`: 1
- `expansion_discovery`: 1
- `budget_objection`: 1
- `graceful_close`: 1
- `demo_booking`: 1
- `conversion_confirmed`: 1

### Lost Sales Reasons
- Budget mismatch and locked into 12-month Salesforce contract: 1

## 4. Lead-Level Summaries & Automated Dispositions
| ID | Lead | Company | Stage | Plan | Score | Prob | Follow-ups | DNC |
|---|---|---|---|---|---:|---:|---:|---|
| 1 | Aarav Mehta | FinBridge Advisory Pvt Ltd | new | PROFESSIONAL | 68.0 | 0.45 | 0 | False |
| 2 | Priya Nair | Malabar Spice Exports | qualified | PROFESSIONAL | 84.0 | 0.72 | 2 | False |
| 3 | Rohan Kulkarni | Deccan Precision Machinery | undecided | STANDARD | 56.0 | 0.34 | 1 | False |
| 4 | Sneha Gupta | UrbanHome Interiors | returning | ENTERPRISE | 81.0 | 0.68 | 2 | False |
| 5 | Vikramaditya Rao | Surya Heavy Infra | lost | ENTERPRISE | 38.0 | 0.05 | 3 | False |
| 6 | Ananya Deshmukh | MedTech Pulse Diagnostics | converted | ENTERPRISE | 93.0 | 0.95 | 1 | False |

## 5. AI Performance, Latency, Token & Cost Metrics
- **Total AI Turns**: 7
- **Average Latency**: 814.29 ms (P95: 980.0 ms)
- **Total Tokens**: 7880 input / 980 output
- **Total Estimated LLM Cost**: $0.002180 USD
- **Flagged Interactions**: 1

### Model Breakdown
- **gemini-2.5-flash**: 6 turns | avg 870.0 ms | 7880 tokens | $0.001590 USD
- **llama-3.3-70b-versatile**: 1 turns | avg 480.0 ms | 980 tokens | $0.000590 USD

## 6. Detected Patterns
- Highest tier demand is ENTERPRISE (3 leads).
- Most frequent friction signal: competitor_comparison (1 occurrences).
- 1 lead(s) currently in undecided comparison stage.

## 7. Highlighted Problems
- 1 AI message(s) flagged for review/policy alignment.
- 2 open human AE escalation(s) awaiting response.
- Primary lost-deal driver: 'Budget mismatch and locked into 12-month Salesforce contract' (1 deal(s)).

## 8. Recommended Follow-Up & Management Actions
- Assign senior AE within 4 hours to open high-value/exception escalations.
- Prioritize demo booking outreach for qualified leads via preferred WhatsApp/Email channels.
- Audit flagged interaction queue and refine competitor/policy KB chunks.
```
