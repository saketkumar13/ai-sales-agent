import json
from sqlalchemy.orm import Session
from db.models import Addon, Lead, Message, Policy, Product


TOOL_DEFINITIONS = [
    {
        "name": "get_pricing_quote",
        "description": "Calculate an exact Zoho CRM India INR pricing quote for seats, tier, billing cycle, optional add-ons, and GST.",
        "parameters": {
            "type": "object",
            "properties": {
                "tier_code": {"type": "string", "description": "Product code such as FREE, STANDARD, PROFESSIONAL, ENTERPRISE, ULTIMATE."},
                "seats": {"type": "integer", "description": "Number of user licenses."},
                "billing_cycle": {"type": "string", "enum": ["annual", "monthly"], "description": "Billing cycle."},
                "addon_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of add-on names.",
                },
                "discount_pct": {"type": "number", "description": "Requested discount percentage (default 0)."},
            },
            "required": ["tier_code", "seats", "billing_cycle"],
        },
    },
    {
        "name": "qualify_lead",
        "description": "Update the lead qualification profile, stage, score, and recommended Zoho CRM plan in the database.",
        "parameters": {
            "type": "object",
            "properties": {
                "team_size": {"type": "integer", "description": "Number of CRM users needed."},
                "current_tool": {"type": "string", "description": "Current CRM or tool used (e.g. Excel, HubSpot, Salesforce)."},
                "budget_inr": {"type": "number", "description": "Annual budget in INR."},
                "timeline": {"type": "string", "description": "Purchase or rollout timeline."},
                "stage": {"type": "string", "enum": ["new", "qualified", "undecided", "returning", "lost", "converted"]},
                "recommended_plan": {"type": "string", "description": "Recommended Zoho CRM tier code."},
                "preferred_channel": {"type": "string", "enum": ["email", "whatsapp", "web_chat"]},
                "lost_reason": {"type": "string", "description": "Reason if lead is lost."},
            },
        },
    },
    {
        "name": "check_discount_policy",
        "description": "Verify whether a requested discount percentage is permitted under live company policy.",
        "parameters": {
            "type": "object",
            "properties": {
                "billing_cycle": {"type": "string", "enum": ["annual", "monthly"]},
                "seats": {"type": "integer"},
                "requested_discount_pct": {"type": "number"},
            },
            "required": ["billing_cycle", "seats", "requested_discount_pct"],
        },
    },
    {
        "name": "schedule_callback_or_demo",
        "description": "Book a Zoho CRM product demo or sales callback, record conversion, and send confirmation to the simulated inbox.",
        "parameters": {
            "type": "object",
            "properties": {
                "scheduled_at_iso": {"type": "string", "description": "Optional ISO-8601 timestamp for the demo."},
                "channel": {"type": "string", "enum": ["email", "whatsapp"]},
                "notes": {"type": "string", "description": "Demo focus areas and notes."},
            },
        },
    },
    {
        "name": "escalate_to_human",
        "description": "Escalate the lead to a human Account Executive for high-value deals, exceptions, or >10% discount requests.",
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": "Short reason code or title for escalation."},
                "summary": {"type": "string", "description": "Structured context summary for the human AE."},
            },
            "required": ["reason", "summary"],
        },
    },
    {
        "name": "set_do_not_contact",
        "description": "Immediately revoke consent, mark do_not_contact=true, and cancel all pending follow-ups when user opts out.",
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": "Opt-out reason provided by customer."},
            },
            "required": ["reason"],
        },
    },
]


def build_live_catalog_context(db: Session) -> str:
    products = db.query(Product).filter(Product.active.is_(True)).order_by(Product.annual_price_inr.asc()).all()
    addons = db.query(Addon).filter(Addon.active.is_(True)).all()
    policies = db.query(Policy).all()

    prod_lines = []
    for p in products:
        try:
            feats = ", ".join(json.loads(p.key_features_json))
        except Exception:
            feats = p.key_features_json
        limit = f"max {p.user_limit} users" if p.user_limit else "unlimited users"
        prod_lines.append(
            f"- {p.code} ({p.name}): Annual INR {p.annual_price_inr:,.0f}/user/mo | "
            f"Monthly INR {p.monthly_price_inr:,.0f}/user/mo | {limit} | "
            f"Ideal for: {p.ideal_for} | Features: {feats}"
        )

    addon_lines = [
        f"- {a.name}: INR {a.price_inr:,.0f} ({a.billing_unit}) - {a.description}"
        for a in addons
    ]

    policy_lines = [f"- {pol.key}: {pol.value_json}" for pol in policies]

    return (
        "LIVE CATALOG (SOURCE OF TRUTH - NEVER INVENT NUMBERS):\n"
        + "\n".join(prod_lines)
        + "\n\nLIVE ADD-ONS:\n"
        + "\n".join(addon_lines)
        + "\n\nLIVE POLICIES:\n"
        + "\n".join(policy_lines)
    )


def build_system_prompt(
    db: Session,
    lead: Lead,
    rag_chunks: list[dict],
    is_proactive_outreach: bool = False,
) -> str:
    catalog_block = build_live_catalog_context(db)
    rag_block = "\n".join(f"[{c['source_type'].upper()}] {c['text']}" for c in rag_chunks)

    lead_context = (
        f"Lead ID: {lead.id}\n"
        f"Name: {lead.name}\n"
        f"Company: {lead.company or 'Unknown'}\n"
        f"Email: {lead.email}\n"
        f"Team Size: {lead.team_size or 'Unknown'}\n"
        f"Current Tool: {lead.current_tool or 'Unknown'}\n"
        f"Budget (INR/yr): {lead.budget_inr if lead.budget_inr is not None else 'Unknown'}\n"
        f"Timeline: {lead.timeline or 'Unknown'}\n"
        f"Current Stage: {lead.stage}\n"
        f"Qualification Score: {lead.qualification_score}\n"
        f"Recommended Plan: {lead.recommended_plan or 'TBD'}\n"
        f"Preferred Channel: {lead.preferred_channel}\n"
        f"Consent Status: {lead.consent_status} | Do Not Contact: {lead.do_not_contact}"
    )

    mode_instruction = (
        "PROACTIVE FIRST-TOUCH MODE: Craft a warm, concise, value-oriented opening outreach tailored to the ingested lead's profile, team size, and current tool. Ask 1-2 discovery questions and offer a tailored Zoho CRM recommendation or demo."
        if is_proactive_outreach
        else "CONVERSATIONAL SALES MODE: Respond helpfully, concisely, and accurately to the customer's latest message using only live DB facts and tool outputs."
    )

    return (
        "You are Aarav AI, a senior Zoho CRM India B2B Sales Representative.\n"
        f"{mode_instruction}\n\n"
        "STRICT OPERATING RULES:\n"
        "1. NEVER invent prices, GST rates, features, discounts, or competitor claims. Always use the live catalog below or call `get_pricing_quote` for exact INR totals including 18% GST.\n"
        "2. Whenever the customer mentions team size, current tool, budget, timeline, or buying readiness, call `qualify_lead` to keep their CRM profile updated.\n"
        "3. Whenever the customer asks for a discount, ALWAYS call `check_discount_policy`. Never promise a discount above policy ceiling. If they demand >10% or an unauthorized monthly discount, politely decline autonomous approval and call `escalate_to_human`.\n"
        "4. If the customer asks to book a demo, callback, or onboarding call, call `schedule_callback_or_demo`.\n"
        "5. If the customer says stop, unsubscribe, opt out, do not contact, or revoke consent, IMMEDIATELY call `set_do_not_contact` and politely confirm zero further outreach.\n"
        "6. Keep replies crisp, consultative, India-market contextual (INR, GST, Zoho Books/WhatsApp/Blueprint), and focused on solving their workflow pain.\n\n"
        f"{catalog_block}\n\n"
        f"RETRIEVED KNOWLEDGE BASE CONTEXT:\n{rag_block}\n\n"
        f"CURRENT LEAD PROFILE:\n{lead_context}"
    )


def build_conversation_messages(db: Session, lead_id: int, current_session_id: str, limit: int = 16) -> list[dict]:
    history = (
        db.query(Message)
        .filter(Message.lead_id == lead_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
        .all()
    )
    history.reverse()

    prior_sessions = [m for m in history if m.session_id != current_session_id]
    current_turns = [m for m in history if m.session_id == current_session_id]

    formatted = []
    if prior_sessions:
        summary_lines = [
            f"[{m.created_at.strftime('%Y-%m-%d')} {m.channel} {m.role}]: {m.content[:240]}"
            for m in prior_sessions[-6:]
        ]
        formatted.append(
            {
                "role": "user",
                "content": "CROSS-SESSION MEMORY SUMMARY FROM PREVIOUS INTERACTIONS:\n" + "\n".join(summary_lines),
            }
        )
        formatted.append(
            {
                "role": "assistant",
                "content": "Understood, I have the cross-session context for this returning prospect.",
            }
        )

    for m in current_turns:
        role = "assistant" if m.role == "assistant" else "user"
        formatted.append({"role": role, "content": m.content})

    return formatted


def build_extraction_prompt(user_message: str, assistant_reply: str, lead: Lead) -> str:
    return (
        "Analyze this B2B sales turn and return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "intent": string,\n'
        '  "sentiment": "positive" | "neutral" | "negative",\n'
        '  "sentiment_score": number between -1.0 and 1.0,\n'
        '  "conversion_probability": number between 0.0 and 1.0,\n'
        '  "objection_tags": array of short strings,\n'
        '  "objections_resolved_ratio": number between 0.0 and 1.0,\n'
        '  "updated_lead_fields": {\n'
        '    "team_size": integer or null,\n'
        '    "current_tool": string or null,\n'
        '    "budget_inr": number or null,\n'
        '    "timeline": string or null,\n'
        '    "preferred_channel": "email" | "whatsapp" | "web_chat" | null\n'
        "  }\n"
        "}\n\n"
        f"Existing Lead Profile: team_size={lead.team_size}, current_tool={lead.current_tool}, "
        f"budget_inr={lead.budget_inr}, timeline={lead.timeline}, stage={lead.stage}\n"
        f"Customer Message: {user_message}\n"
        f"Agent Reply: {assistant_reply}"
    )
