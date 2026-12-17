from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from channels.email_service import send_real_email
from db.models import Escalation, FollowUp, Lead, Message, SimulatedInbox
from tools.discount_policy import load_policy_dict
from tools.escalation import escalate_to_human


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _compose_followup_message(lead: Lead, context_summary: str) -> str:
    plan = lead.recommended_plan or "Zoho CRM Professional"
    seats_txt = f" for your {lead.team_size}-member team" if lead.team_size else ""
    company_txt = f" at {lead.company}" if lead.company else ""
    return (
        f"Hi {lead.name}, checking back regarding Zoho CRM ({plan}){seats_txt}{company_txt}. "
        f"{context_summary} Would you like me to share an updated INR quote or lock in a 15-minute walkthrough?"
    )


def run_followup_scheduler(db: Session) -> dict:
    now = utcnow()
    followup_pol = load_policy_dict(
        db,
        "followup_policy",
        {"max_follow_ups": 3, "cadence_hours": [24, 72, 120], "auto_close_after_max": True},
    )
    esc_pol = load_policy_dict(
        db,
        "escalation_policy",
        {
            "high_value_annual_inr": 250000.0,
            "high_value_seats": 25,
            "negative_sentiment_threshold": -0.4,
            "repeated_objection_threshold": 2,
        },
    )

    max_follow_ups = int(followup_pol.get("max_follow_ups", 3))
    cadence_hours = followup_pol.get("cadence_hours", [24, 72, 120])
    high_value_inr = float(esc_pol.get("high_value_annual_inr", 250000.0))
    high_value_seats = int(esc_pol.get("high_value_seats", 25))
    neg_threshold = float(esc_pol.get("negative_sentiment_threshold", -0.4))

    stats = {
        "evaluated_leads": 0,
        "sent_followups": 0,
        "real_emails_sent": 0,
        "scheduled_new_followups": 0,
        "blocked_dnc": 0,
        "closed_max_followups": 0,
        "escalated": 0,
        "actions": [],
    }

    leads = db.query(Lead).all()
    for lead in leads:
        stats["evaluated_leads"] += 1

        if lead.do_not_contact or lead.consent_status == "revoked":
            pending = (
                db.query(FollowUp)
                .filter(FollowUp.lead_id == lead.id, FollowUp.status == "pending")
                .all()
            )
            for fu in pending:
                fu.status = "cancelled"
                fu.reason = "do_not_contact_enforced"
            stats["blocked_dnc"] += 1
            stats["actions"].append({"lead_id": lead.id, "action": "blocked_dnc"})
            continue

        if lead.stage in ("converted", "lost"):
            continue

        if int(lead.followup_count or 0) >= max_follow_ups:
            pending = (
                db.query(FollowUp)
                .filter(FollowUp.lead_id == lead.id, FollowUp.status == "pending")
                .all()
            )
            for fu in pending:
                fu.status = "cancelled"
                fu.reason = "max_follow_ups_reached"
            lead.stage = "lost"
            lead.lost_reason = lead.lost_reason or f"No response after {max_follow_ups} automated follow-ups"
            lead.conversion_probability = min(float(lead.conversion_probability or 0.0), 0.05)
            lead.updated_at = now
            stats["closed_max_followups"] += 1
            stats["actions"].append({"lead_id": lead.id, "action": "closed_max_followups"})
            continue

        should_escalate_reason = None
        if (lead.team_size or 0) >= high_value_seats or (lead.budget_inr or 0.0) >= high_value_inr:
            existing_esc = (
                db.query(Escalation)
                .filter(Escalation.lead_id == lead.id, Escalation.status == "open")
                .first()
            )
            if not existing_esc and lead.stage in ("qualified", "returning", "undecided"):
                should_escalate_reason = "high_value_deal_threshold"

        if float(lead.sentiment_delta or 0.0) <= neg_threshold:
            existing_esc = (
                db.query(Escalation)
                .filter(Escalation.lead_id == lead.id, Escalation.status == "open")
                .first()
            )
            if not existing_esc:
                should_escalate_reason = "negative_sentiment_threshold"

        if should_escalate_reason:
            escalate_to_human(
                db=db,
                lead_id=lead.id,
                reason=should_escalate_reason,
                summary=f"Autonomous scheduler flagged {lead.name} ({lead.company}) for AE review: {should_escalate_reason}.",
            )
            stats["escalated"] += 1
            stats["actions"].append({"lead_id": lead.id, "action": f"escalated:{should_escalate_reason}"})

        due_followups = (
            db.query(FollowUp)
            .filter(
                FollowUp.lead_id == lead.id,
                FollowUp.status == "pending",
                FollowUp.scheduled_at <= now,
            )
            .all()
        )

        if due_followups:
            for fu in due_followups:
                if int(lead.followup_count or 0) >= max_follow_ups:
                    fu.status = "cancelled"
                    fu.reason = "max_follow_ups_reached"
                    continue
                delivery_channel = lead.preferred_channel if lead.preferred_channel in ("email", "whatsapp") else "email"
                fu.channel = delivery_channel
                body = fu.message_draft or _compose_followup_message(lead, fu.context_summary)
                subject = f"Follow-up #{int(lead.followup_count or 0) + 1}: Zoho CRM for {lead.company or lead.name}"
                if delivery_channel == "email":
                    email_res = send_real_email(lead.email, subject, body)
                    if email_res["sent_real_email"]:
                        stats["real_emails_sent"] += 1
                    status_tag = "SENT" if email_res["sent_real_email"] else "LOGGED"
                    subject = f"[{status_tag}] {subject}"
                db.add(
                    SimulatedInbox(
                        lead_id=lead.id,
                        inbox_type=delivery_channel,
                        subject=subject,
                        body=body,
                        created_at=now,
                    )
                )
                fu.status = "sent"
                lead.followup_count = int(lead.followup_count or 0) + 1
                lead.updated_at = now
                stats["sent_followups"] += 1
                stats["actions"].append({"lead_id": lead.id, "action": f"sent_{delivery_channel}_followup_{lead.followup_count}"})
        else:
            has_pending = (
                db.query(FollowUp)
                .filter(FollowUp.lead_id == lead.id, FollowUp.status == "pending")
                .first()
            )
            if not has_pending and lead.stage in ("new", "qualified", "undecided", "returning"):
                last_msg = (
                    db.query(Message)
                    .filter(Message.lead_id == lead.id)
                    .order_by(Message.created_at.desc())
                    .first()
                )
                ctx = (
                    f"Last discussed intent '{last_msg.intent or 'CRM evaluation'}' regarding {lead.recommended_plan or 'Zoho CRM'}."
                    if last_msg
                    else f"Initial outreach follow-up for {lead.recommended_plan or 'Zoho CRM'}."
                )
                idx = min(int(lead.followup_count or 0), len(cadence_hours) - 1)
                delay_hrs = cadence_hours[idx] if cadence_hours else 24
                delivery_channel = lead.preferred_channel if lead.preferred_channel in ("email", "whatsapp") else "email"
                draft = _compose_followup_message(lead, ctx)
                db.add(
                    FollowUp(
                        lead_id=lead.id,
                        scheduled_at=now + timedelta(hours=delay_hrs),
                        channel=delivery_channel,
                        context_summary=ctx,
                        message_draft=draft,
                        status="pending",
                        reason=f"autonomous_cadence_step_{int(lead.followup_count or 0) + 1}",
                        created_at=now,
                    )
                )
                stats["scheduled_new_followups"] += 1
                stats["actions"].append({"lead_id": lead.id, "action": f"scheduled_followup_{delivery_channel}"})

    db.commit()
    return stats
