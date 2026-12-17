from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from db.models import FollowUp, Lead, SimulatedInbox


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def schedule_callback_or_demo(
    db: Session,
    lead_id: int,
    scheduled_at_iso: str | None = None,
    channel: str | None = None,
    notes: str = "",
) -> dict:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        return {"error": f"Lead {lead_id} not found."}

    if lead.do_not_contact or lead.consent_status == "revoked":
        return {
            "scheduled": False,
            "blocked": True,
            "reason": "Cannot schedule callback/demo: lead has opted out (do_not_contact=true).",
        }

    if scheduled_at_iso:
        try:
            scheduled_dt = datetime.fromisoformat(scheduled_at_iso.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            scheduled_dt = utcnow() + timedelta(days=1)
    else:
        scheduled_dt = utcnow() + timedelta(days=1)

    delivery_channel = (channel or lead.preferred_channel or "email").strip().lower()
    if delivery_channel not in ("email", "whatsapp"):
        delivery_channel = "email"

    lead.stage = "converted"
    lead.conversion_probability = max(float(lead.conversion_probability or 0.0), 0.92)
    lead.qualification_score = max(float(lead.qualification_score or 0.0), 85.0)
    lead.updated_at = utcnow()

    pending_followups = (
        db.query(FollowUp)
        .filter(FollowUp.lead_id == lead.id, FollowUp.status == "pending")
        .all()
    )
    for fu in pending_followups:
        fu.status = "completed"
        fu.reason = "converted_to_demo"

    confirmation_text = (
        f"Hi {lead.name}, your Zoho CRM demo & onboarding callback is confirmed for "
        f"{scheduled_dt.strftime('%Y-%m-%d %H:%M')} UTC. "
        f"Plan focus: {lead.recommended_plan or 'Zoho CRM'}. {notes}".strip()
    )

    followup_record = FollowUp(
        lead_id=lead.id,
        scheduled_at=scheduled_dt,
        channel=delivery_channel,
        context_summary=notes or f"Demo scheduled for {lead.recommended_plan or 'Zoho CRM'}",
        message_draft=confirmation_text,
        status="confirmed",
        reason="demo_or_callback_booked",
        created_at=utcnow(),
    )
    db.add(followup_record)

    db.add(
        SimulatedInbox(
            lead_id=lead.id,
            inbox_type=delivery_channel,
            subject=f"Confirmed: Zoho CRM Demo for {lead.company or lead.name}",
            body=confirmation_text,
            created_at=utcnow(),
        )
    )

    db.add(
        SimulatedInbox(
            lead_id=lead.id,
            inbox_type="manager",
            subject=f"Conversion Event: Demo Scheduled - {lead.name} ({lead.company or 'SMB'})",
            body=(
                f"Lead #{lead.id} ({lead.name}, {lead.email}) booked a demo/callback via {delivery_channel}.\n"
                f"Seats: {lead.team_size or 'TBD'} | Recommended Plan: {lead.recommended_plan or 'TBD'}\n"
                f"Notes: {notes or 'N/A'}"
            ),
            created_at=utcnow(),
        )
    )

    db.commit()
    db.refresh(followup_record)

    return {
        "scheduled": True,
        "conversion_recorded": True,
        "followup_id": followup_record.id,
        "lead_id": lead.id,
        "stage": lead.stage,
        "scheduled_at": scheduled_dt.isoformat(),
        "channel": delivery_channel,
        "confirmation_sent_to_inbox": delivery_channel,
    }
