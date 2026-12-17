import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy.orm import Session
from db.models import (
    Addon,
    CompetitorDoc,
    Escalation,
    FollowUp,
    Lead,
    Message,
    Policy,
    Product,
    SimulatedInbox,
)
from db.session import SessionLocal, init_db


SEED_FILE = Path(__file__).resolve().parent / "seed_data.json"


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def seed_database(db: Session, force: bool = False):
    if not force and db.query(Product).count() > 0:
        return {"seeded": False, "reason": "already_populated"}

    with open(SEED_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    if force:
        db.query(SimulatedInbox).delete()
        db.query(Escalation).delete()
        db.query(FollowUp).delete()
        db.query(Message).delete()
        db.query(Lead).delete()
        db.query(CompetitorDoc).delete()
        db.query(Policy).delete()
        db.query(Addon).delete()
        db.query(Product).delete()
        db.commit()

    for item in data["products"]:
        db.add(
            Product(
                code=item["code"],
                name=item["name"],
                annual_price_inr=item["annual_price_inr"],
                monthly_price_inr=item["monthly_price_inr"],
                user_limit=item["user_limit"],
                key_features_json=json.dumps(item["key_features"]),
                ideal_for=item["ideal_for"],
                active=item.get("active", True),
            )
        )

    for item in data["addons"]:
        db.add(
            Addon(
                name=item["name"],
                price_inr=item["price_inr"],
                billing_unit=item["billing_unit"],
                description=item["description"],
                active=item.get("active", True),
            )
        )

    for item in data["policies"]:
        db.add(
            Policy(
                key=item["key"],
                value_json=json.dumps(item["value"]),
            )
        )

    for item in data["competitor_docs"]:
        db.add(
            CompetitorDoc(
                competitor_name=item["competitor_name"],
                title=item["title"],
                content=item["content"],
                embedding_json=None,
            )
        )

    lead_map = {}
    now = utcnow()
    for idx, item in enumerate(data["leads"]):
        lead = Lead(
            name=item["name"],
            email=item["email"],
            phone=item.get("phone"),
            company=item.get("company", ""),
            team_size=item.get("team_size"),
            current_tool=item.get("current_tool"),
            budget_inr=item.get("budget_inr"),
            timeline=item.get("timeline"),
            stage=item["stage"],
            qualification_score=item["qualification_score"],
            conversion_probability=item["conversion_probability"],
            recommended_plan=item.get("recommended_plan"),
            preferred_channel=item.get("preferred_channel", "email"),
            consent_status=item.get("consent_status", "granted"),
            do_not_contact=item.get("do_not_contact", False),
            csat_rating=item.get("csat_rating"),
            sentiment_delta=item.get("sentiment_delta", 0.0),
            followup_count=item.get("followup_count", 0),
            lost_reason=item.get("lost_reason"),
            created_at=now - timedelta(days=5 - min(idx, 4)),
            updated_at=now - timedelta(hours=idx * 4),
        )
        db.add(lead)
        db.flush()
        lead_map[item["email"]] = lead

        for msg_idx, msg in enumerate(item.get("messages", [])):
            db.add(
                Message(
                    lead_id=lead.id,
                    session_id=msg["session_id"],
                    channel=msg.get("channel", "web_chat"),
                    direction=msg.get("direction", "inbound"),
                    role=msg["role"],
                    content=msg["content"],
                    intent=msg.get("intent"),
                    sentiment=msg.get("sentiment"),
                    tool_calls_json=json.dumps(msg.get("tool_calls", [])),
                    model_used=msg.get("model_used"),
                    latency_ms=msg.get("latency_ms"),
                    input_tokens=msg.get("input_tokens", 0),
                    output_tokens=msg.get("output_tokens", 0),
                    estimated_cost_usd=msg.get("estimated_cost_usd", 0.0),
                    is_flagged=msg.get("is_flagged", False),
                    flag_reason=msg.get("flag_reason"),
                    created_at=now - timedelta(hours=(idx * 4) + (2 - msg_idx)),
                )
            )

    priya = lead_map.get("priya@keralaspiceexports.com")
    rohan = lead_map.get("rohan.k@deccanmachinery.in")
    sneha = lead_map.get("sneha@urbanhomeinteriors.in")
    ananya = lead_map.get("ananya@medtechpulse.in")

    if priya:
        db.add(
            FollowUp(
                lead_id=priya.id,
                scheduled_at=now - timedelta(hours=2),
                channel="email",
                context_summary="Qualified 18-seat Professional Annual prospect; ready for vertical demo booking.",
                message_draft="Hi Priya, following up on your 18-seat Zoho CRM Professional quote for Malabar Spice Exports. Would tomorrow at 3 PM IST work for an export-workflow walkthrough?",
                status="pending",
                reason="qualified_demo_nudge",
            )
        )

    if rohan:
        db.add(
            FollowUp(
                lead_id=rohan.id,
                scheduled_at=now + timedelta(hours=12),
                channel="email",
                context_summary="Comparing Zoho CRM vs HubSpot Starter for 15-seat manufacturing team.",
                message_draft="Hi Rohan, sharing a quick INR cost comparison of Zoho CRM Standard vs HubSpot for your 15-rep Pune team, plus native Zoho Books GST integration highlights.",
                status="pending",
                reason="competitor_comparison_followup",
            )
        )

    if sneha:
        db.add(
            Escalation(
                lead_id=sneha.id,
                reason="high_value_deal_25_plus_seats",
                summary="Sneha Gupta (UrbanHome Interiors, 28 seats, Enterprise Annual, ~INR 8.5L budget) returning for multi-city Territory Management and Zia AI.",
                status="open",
            )
        )
        db.add(
            SimulatedInbox(
                lead_id=sneha.id,
                inbox_type="manager",
                subject="AE Escalation: UrbanHome Interiors (28 seats Enterprise)",
                body="High-value returning lead Sneha Gupta (28 seats, ~INR 8.5L budget) requested Territory Management and Zia AI walkthrough. Assigned for senior AE review.",
            )
        )

    if ananya:
        db.add(
            SimulatedInbox(
                lead_id=ananya.id,
                inbox_type="email",
                subject="Confirmed: Zoho CRM Enterprise Onboarding Demo - MedTech Pulse",
                body="Hi Ananya, your onboarding demo for 22 seats of Zoho CRM Enterprise Annual (with 10% volume discount + Priority Support) is scheduled for tomorrow at 11:00 AM IST.",
            )
        )

    db.commit()
    return {"seeded": True, "leads": len(lead_map)}


if __name__ == "__main__":
    init_db()
    with SessionLocal() as session:
        result = seed_database(session)
        print(result)
