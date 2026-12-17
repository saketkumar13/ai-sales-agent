from sqlalchemy.orm import Session
from db.models import Lead, Product


def recommend_plan_from_db(
    db: Session,
    team_size: int | None,
    budget_inr: float | None,
) -> str:
    products = (
        db.query(Product)
        .filter(Product.active.is_(True))
        .order_by(Product.annual_price_inr.asc())
        .all()
    )
    if not products:
        return "STANDARD"

    seats = int(team_size) if team_size and team_size > 0 else 5

    for p in products:
        if p.user_limit and seats <= p.user_limit and (budget_inr is None or budget_inr == 0):
            return p.code

    eligible = [p for p in products if not p.user_limit or seats <= p.user_limit]
    if not eligible:
        eligible = products

    if budget_inr and budget_inr > 0:
        affordable = [
            p for p in eligible if (p.annual_price_inr * seats * 12) <= budget_inr
        ]
        if affordable:
            return affordable[-1].code

    if seats <= 3:
        return eligible[0].code
    if seats <= 10:
        for p in eligible:
            if p.code == "STANDARD":
                return p.code
    if seats <= 25:
        for p in eligible:
            if p.code == "PROFESSIONAL":
                return p.code
    for p in eligible:
        if p.code == "ENTERPRISE":
            return p.code
    return eligible[-1].code


def compute_hybrid_score(
    db: Session,
    lead: Lead,
    sentiment_score: float | None = None,
    objections_resolved_ratio: float | None = None,
    llm_conversion_prob: float | None = None,
) -> dict:
    seats = lead.team_size or 0
    if seats >= 25:
        team_pts = 25.0
    elif seats >= 10:
        team_pts = 20.0
    elif seats >= 4:
        team_pts = 14.0
    elif seats >= 1:
        team_pts = 8.0
    else:
        team_pts = 5.0

    budget_pts = 10.0
    if lead.budget_inr is not None and lead.budget_inr > 0:
        rec_code = lead.recommended_plan or recommend_plan_from_db(db, lead.team_size, lead.budget_inr)
        prod = db.query(Product).filter(Product.code == rec_code, Product.active.is_(True)).first()
        est_annual = (prod.annual_price_inr * max(seats, 1) * 12) if prod else (1400 * max(seats, 1) * 12)
        if est_annual == 0 or lead.budget_inr >= est_annual * 0.9:
            budget_pts = 25.0
        elif lead.budget_inr >= est_annual * 0.65:
            budget_pts = 16.0
        else:
            budget_pts = 6.0

    tl = (lead.timeline or "").lower()
    if any(k in tl for k in ["immediate", "today", "this week", "urgent", "now", "1 week", "2 week"]):
        timeline_pts = 20.0
    elif any(k in tl for k in ["month", "30 day", "soon", "q1", "q2", "q3", "q4"]):
        timeline_pts = 15.0
    elif any(k in tl for k in ["quarter", "next"]):
        timeline_pts = 10.0
    elif any(k in tl for k in ["6+", "year", "later", "exploring"]):
        timeline_pts = 4.0
    else:
        timeline_pts = 8.0

    s_val = sentiment_score if sentiment_score is not None else float(lead.sentiment_delta or 0.0)
    s_clamped = max(-1.0, min(1.0, float(s_val)))
    sentiment_pts = round(((s_clamped + 1.0) / 2.0) * 15.0, 2)

    obj_ratio = 0.6 if objections_resolved_ratio is None else max(0.0, min(1.0, float(objections_resolved_ratio)))
    objection_pts = round(obj_ratio * 15.0, 2)

    total_score = round(min(100.0, max(0.0, team_pts + budget_pts + timeline_pts + sentiment_pts + objection_pts)), 2)

    formula_prob = round(min(0.98, max(0.02, total_score / 100.0)), 4)
    if llm_conversion_prob is not None:
        llm_clamped = max(0.0, min(1.0, float(llm_conversion_prob)))
        blended_prob = round(0.6 * formula_prob + 0.4 * llm_clamped, 4)
    else:
        blended_prob = formula_prob

    if lead.stage == "converted":
        blended_prob = max(blended_prob, 0.92)
    elif lead.stage == "lost" or lead.do_not_contact:
        blended_prob = min(blended_prob, 0.05)

    return {
        "qualification_score": total_score,
        "conversion_probability": blended_prob,
        "breakdown": {
            "team_size_pts": team_pts,
            "budget_fit_pts": budget_pts,
            "timeline_pts": timeline_pts,
            "sentiment_pts": sentiment_pts,
            "objections_resolved_pts": objection_pts,
            "formula_probability": formula_prob,
            "llm_probability": llm_conversion_prob,
        },
    }
