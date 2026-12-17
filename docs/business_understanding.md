# Business Understanding: Zoho CRM India AI Sales Agent

## 1. Target Market & Customer Segments (India B2B SaaS)
The virtual sales representative targets Indian SMB and mid-market companies evaluating **Zoho CRM** in **INR (excluding 18% GST)**:
- **Micro & Early-Stage Teams (1–3 users)**: Moving off Excel/WhatsApp; fit for **Free Edition (INR 0)**.
- **Growing SMBs (4–15 users)**: Need structured multi-pipeline tracking, basic workflow automation, and forecasting; fit for **Standard (INR 800/user/mo annual, INR 1,300 monthly)**.
- **Scaling Mid-Market Teams (10–30 users)**: Require Blueprint process governance, SalesSignals, GST-ready Quotes/Invoices, and ad integrations; fit for **Professional (INR 1,400/user/mo annual, INR 2,100 monthly)**.
- **Mid-Market & Enterprise Orgs (25+ users)**: Need Zia AI deal predictions, CommandCenter journeys, multi-city territory management, and Canvas UI studio; fit for **Enterprise (INR 2,400/user/mo annual, INR 3,000 monthly)** or **Ultimate (INR 2,600/user/mo annual, INR 3,200 monthly)**.

## 2. Pre-AI Sales Journey & Bottlenecks
1. **Slow First Touch**: Inbound web/WhatsApp leads often wait hours for an inside sales rep (ISR) to respond, causing drop-off.
2. **Manual Quote Math & Policy Drift**: Reps manually calculate `seats × tier × 12 + add-ons + 18% GST` or inconsistently promise unauthorized discounts (>10% or on monthly plans).
3. **Inconsistent Competitor Positioning**: Reps struggle to contrast Zoho CRM's INR TCO and Zoho Books/WhatsApp fit against USD-priced HubSpot and Salesforce without exaggerating features.
4. **Drop-Off in Follow-Ups & Compliance Risk**: Undecided leads slip through the cracks after 1 touch, or opt-out/DNC requests are missed across email/WhatsApp silos.

## 3. Common Buyer Objections in India
- **Pricing & GST Transparency**: Confusion between annual vs monthly per-user pricing and 18% GST impact.
- **Discount Demands**: Requests for 15–25% discounts or discounts on monthly billing or <10 seats.
- **Competitor Comparisons**: "Why pick Zoho CRM over HubSpot Starter/Pro or Salesforce?"
- **Migration & Implementation Effort**: Concerns about moving off spreadsheets, Freshsales, LeadSquared, or HubSpot.
- **Contract Lock-In & Budget Mismatch**: Existing annual commitments with legacy CRMs.

## 4. Primary Conversion Definition
- **Primary Conversion Event**: Booking a qualified product demo or sales onboarding callback via `schedule_callback_or_demo`, which transitions the lead stage to `converted`, logs a confirmed `FollowUp`, and dispatches confirmation to the customer's preferred simulated inbox (`email` or `whatsapp`) plus a Manager Inbox alert.
- **Secondary Outcomes**: `qualified` (scored ≥65 with clear plan fit), `escalated` (high-value deal ≥25 seats / ≥INR 250,000 or >10% discount exception routed to human AE), `lost` (max follow-up cap reached or budget/lock-in mismatch), or `do_not_contact` (consent revoked).

## 5. AI Value Levers
- **Sub-Second Proactive First Touch**: Immediate personalized outreach upon lead ingestion across Email or WhatsApp.
- **Zero-Hallucination Deterministic Pricing & Policy Enforcement**: Tool-backed INR/GST math and DB-driven discount ceilings.
- **Autonomous Nurturing with Guardrails**: APScheduler cadence capped at `max_follow_ups=3` with strict DNC enforcement.
- **Executive Visibility**: Automated daily BI reports highlighting demand by tier, objections, lost reasons, and unit economics.
