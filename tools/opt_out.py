from datetime import datetime, timezone
from sqlalchemy.orm import Session
from db.models import FollowUp, Lead, SimulatedInbox


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def set_do_not_contact(
    db: Session,
    lead_id: int,
    reason: str = "customer_requested_opt_out",
) -> dict:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        return {"error": f"Lead {lead_id} not found."}

    lead.do_not_contact = True
    lead.consent_status = "revoked"
    lead.stage = "lost"
    lead.lost_reason = reason[:256]
    lead.conversion_probability = 0.0
    lead.updated_at = utcnow()

    pending_followups = (
        db.query(FollowUp)
        .filter(FollowUp.lead_id == lead.id, FollowUp.status == "pending")
        .all()
    )
    cancelled_count = 0
    for fu in pending_followups:
        fu.status = "cancelled"
        fu.reason = "do_not_contact_enforced"
        cancelled_count += 1

    db.add(
        SimulatedInbox(
            lead_id=lead.id,
            inbox_type="manager",
            subject=f"DNC Compliance Enforced: {lead.name} ({lead.email})",
            body=(
                f"Lead #{lead.id} ({lead.name}) opted out. "
                f"do_not_contact=True, consent_status=revoked. "
                f"Cancelled {cancelled_count} pending follow-up(s)."
            ),
            created_at=utcnow(),
        )
    )

    db.commit()
    return {
        "do_not_contact": True,
        "consent_status": "revoked",
        "lead_id": lead.id,
        "cancelled_followups": cancelled_count,
        "stage": lead.stage,
    }
