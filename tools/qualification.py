from datetime import datetime, timezone
from sqlalchemy.orm import Session
from agent.scorer import compute_hybrid_score, recommend_plan_from_db
from db.models import Lead


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def qualify_lead(
    db: Session,
    lead_id: int,
    team_size: int | None = None,
    current_tool: str | None = None,
    budget_inr: float | None = None,
    timeline: str | None = None,
    stage: str | None = None,
    recommended_plan: str | None = None,
    preferred_channel: str | None = None,
    lost_reason: str | None = None,
    sentiment_score: float | None = None,
    objections_resolved_ratio: float | None = None,
) -> dict:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        return {"error": f"Lead {lead_id} not found."}

    if team_size is not None and int(team_size) > 0:
        lead.team_size = int(team_size)
    if current_tool is not None and current_tool.strip():
        lead.current_tool = current_tool.strip()[:128]
    if budget_inr is not None and float(budget_inr) >= 0:
        lead.budget_inr = float(budget_inr)
    if timeline is not None and timeline.strip():
        lead.timeline = timeline.strip()[:128]
    if preferred_channel is not None and preferred_channel.strip().lower() in ("email", "whatsapp", "web_chat"):
        lead.preferred_channel = preferred_channel.strip().lower()
    if lost_reason is not None and lost_reason.strip():
        lead.lost_reason = lost_reason.strip()[:256]

    if recommended_plan and recommended_plan.strip():
        lead.recommended_plan = recommended_plan.strip().upper()
    elif not lead.recommended_plan or team_size is not None or budget_inr is not None:
        lead.recommended_plan = recommend_plan_from_db(db, lead.team_size, lead.budget_inr)

    if stage and stage.strip():
        norm_stage = stage.strip().lower()
        allowed_stages = {"new", "qualified", "undecided", "returning", "lost", "converted"}
        if norm_stage in allowed_stages and not lead.do_not_contact:
            lead.stage = norm_stage

    score_result = compute_hybrid_score(
        db=db,
        lead=lead,
        sentiment_score=sentiment_score,
        objections_resolved_ratio=objections_resolved_ratio,
    )
    lead.qualification_score = score_result["qualification_score"]
    lead.conversion_probability = score_result["conversion_probability"]

    if lead.stage == "new" and lead.qualification_score >= 65 and not lead.do_not_contact:
        lead.stage = "qualified"

    lead.updated_at = utcnow()
    db.commit()
    db.refresh(lead)

    return {
        "lead_id": lead.id,
        "stage": lead.stage,
        "team_size": lead.team_size,
        "current_tool": lead.current_tool,
        "budget_inr": lead.budget_inr,
        "timeline": lead.timeline,
        "recommended_plan": lead.recommended_plan,
        "qualification_score": lead.qualification_score,
        "conversion_probability": lead.conversion_probability,
        "score_breakdown": score_result["breakdown"],
    }
