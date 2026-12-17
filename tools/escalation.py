import os
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from channels.email_service import send_real_email
from db.models import Escalation, Lead, SimulatedInbox


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def escalate_to_human(
    db: Session,
    lead_id: int,
    reason: str,
    summary: str,
) -> dict:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        return {"error": f"Lead {lead_id} not found."}

    escalation = Escalation(
        lead_id=lead.id,
        reason=reason[:256],
        summary=summary,
        status="open",
        created_at=utcnow(),
    )
    db.add(escalation)

    lead_label = f"{lead.name} ({lead.company or 'Prospect'})"
    subject = f"Human AE Escalation: {lead_label} - {reason}"
    body = (
        f"Lead ID: {lead.id}\n"
        f"Contact: {lead.name} | {lead.email} | {lead.phone or 'N/A'}\n"
        f"Team Size: {lead.team_size or 'Unknown'} | Stage: {lead.stage}\n"
        f"Recommended Plan: {lead.recommended_plan or 'TBD'}\n"
        f"Reason: {reason}\n\n"
        f"Context Summary:\n{summary}"
    )
    manager_email = os.getenv("MANAGER_EMAIL", "").strip()
    manager_email_delivery = send_real_email(manager_email, subject, body) if manager_email else None

    inbox_item = SimulatedInbox(
        lead_id=lead.id,
        inbox_type="manager",
        subject=subject,
        body=body,
        created_at=utcnow(),
    )
    db.add(inbox_item)
    lead.updated_at = utcnow()
    db.commit()
    db.refresh(escalation)

    return {
        "escalated": True,
        "escalation_id": escalation.id,
        "lead_id": lead.id,
        "reason": escalation.reason,
        "status": escalation.status,
        "manager_inbox_notified": True,
        "manager_email_delivery": manager_email_delivery,
    }
