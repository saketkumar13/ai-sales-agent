from collections import Counter
from sqlalchemy.orm import Session
from db.models import Escalation, FollowUp, Lead, Message


def compute_bi_metrics(db: Session) -> dict:
    leads = db.query(Lead).all()
    messages = db.query(Message).all()
    followups = db.query(FollowUp).all()
    escalations = db.query(Escalation).all()

    total_leads = len(leads)
    stage_counts = Counter(l.stage for l in leads)
    plan_demand = Counter((l.recommended_plan or "UNASSIGNED") for l in leads)
    lost_reasons = Counter(l.lost_reason for l in leads if l.lost_reason)

    converted_count = stage_counts.get("converted", 0)
    conversion_rate_pct = round((converted_count / total_leads) * 100.0, 2) if total_leads else 0.0
    avg_qual_score = round(sum(l.qualification_score for l in leads) / total_leads, 2) if total_leads else 0.0
    avg_conv_prob = round(sum(l.conversion_probability for l in leads) / total_leads, 3) if total_leads else 0.0

    csat_values = [l.csat_rating for l in leads if l.csat_rating is not None]
    avg_csat = round(sum(csat_values) / len(csat_values), 2) if csat_values else None

    intents = Counter(m.intent for m in messages if m.intent)
    sentiments = Counter(m.sentiment for m in messages if m.sentiment)

    objection_intents = {
        k: v
        for k, v in intents.items()
        if any(tag in k.lower() for tag in ["objection", "competitor", "discount", "budget", "opt_out"])
    }

    ai_messages = [m for m in messages if m.role == "assistant" and m.model_used]
    latencies = [float(m.latency_ms) for m in ai_messages if m.latency_ms is not None]
    avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    sorted_lat = sorted(latencies)
    p95_latency_ms = (
        round(sorted_lat[min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95))], 2)
        if sorted_lat
        else 0.0
    )

    total_input_tokens = sum(int(m.input_tokens or 0) for m in ai_messages)
    total_output_tokens = sum(int(m.output_tokens or 0) for m in ai_messages)
    total_cost_usd = round(sum(float(m.estimated_cost_usd or 0.0) for m in ai_messages), 6)

    model_breakdown = {}
    for m in ai_messages:
        key = m.model_used or "unknown"
        if key not in model_breakdown:
            model_breakdown[key] = {
                "turns": 0,
                "avg_latency_ms": 0.0,
                "total_tokens": 0,
                "total_cost_usd": 0.0,
                "_lat_sum": 0.0,
            }
        entry = model_breakdown[key]
        entry["turns"] += 1
        entry["_lat_sum"] += float(m.latency_ms or 0.0)
        entry["total_tokens"] += int(m.input_tokens or 0) + int(m.output_tokens or 0)
        entry["total_cost_usd"] = round(entry["total_cost_usd"] + float(m.estimated_cost_usd or 0.0), 6)

    for key, entry in model_breakdown.items():
        entry["avg_latency_ms"] = round(entry["_lat_sum"] / entry["turns"], 2) if entry["turns"] else 0.0
        del entry["_lat_sum"]

    flagged_count = sum(1 for m in messages if m.is_flagged)
    followup_status_counts = Counter(f.status for f in followups)

    lead_summaries = []
    for l in leads:
        est_arr = 0.0
        if l.budget_inr:
            est_arr = float(l.budget_inr)
        lead_summaries.append(
            {
                "id": l.id,
                "name": l.name,
                "company": l.company,
                "stage": l.stage,
                "team_size": l.team_size,
                "recommended_plan": l.recommended_plan,
                "qualification_score": l.qualification_score,
                "conversion_probability": l.conversion_probability,
                "preferred_channel": l.preferred_channel,
                "followup_count": l.followup_count,
                "do_not_contact": l.do_not_contact,
                "csat_rating": l.csat_rating,
                "lost_reason": l.lost_reason,
                "estimated_budget_inr": est_arr,
            }
        )

    patterns = []
    if plan_demand:
        top_plan, top_cnt = plan_demand.most_common(1)[0]
        patterns.append(f"Highest tier demand is {top_plan} ({top_cnt} leads).")
    if objection_intents:
        top_obj, obj_cnt = max(objection_intents.items(), key=lambda x: x[1])
        patterns.append(f"Most frequent friction signal: {top_obj} ({obj_cnt} occurrences).")
    if stage_counts.get("undecided", 0) > 0:
        patterns.append(f"{stage_counts['undecided']} lead(s) currently in undecided comparison stage.")

    problems = []
    if flagged_count > 0:
        problems.append(f"{flagged_count} AI message(s) flagged for review/policy alignment.")
    open_escalations = [e for e in escalations if e.status == "open"]
    if open_escalations:
        problems.append(f"{len(open_escalations)} open human AE escalation(s) awaiting response.")
    if lost_reasons:
        top_lost, l_cnt = lost_reasons.most_common(1)[0]
        problems.append(f"Primary lost-deal driver: '{top_lost}' ({l_cnt} deal(s)).")

    recommendations = []
    if open_escalations:
        recommendations.append("Assign senior AE within 4 hours to open high-value/exception escalations.")
    if stage_counts.get("qualified", 0) > 0:
        recommendations.append("Prioritize demo booking outreach for qualified leads via preferred WhatsApp/Email channels.")
    if flagged_count > 0:
        recommendations.append("Audit flagged interaction queue and refine competitor/policy KB chunks.")
    if not recommendations:
        recommendations.append("Continue autonomous follow-up cadence and monitor conversion velocity.")

    return {
        "total_leads": total_leads,
        "funnel_stages": dict(stage_counts),
        "conversion_rate_pct": conversion_rate_pct,
        "avg_qualification_score": avg_qual_score,
        "avg_conversion_probability": avg_conv_prob,
        "avg_csat": avg_csat,
        "csat_responses": len(csat_values),
        "product_demand": dict(plan_demand),
        "intents": dict(intents),
        "objections": objection_intents,
        "sentiments": dict(sentiments),
        "lost_reasons": dict(lost_reasons),
        "followup_statuses": dict(followup_status_counts),
        "open_escalations": len(open_escalations),
        "total_escalations": len(escalations),
        "ai_metrics": {
            "total_ai_turns": len(ai_messages),
            "avg_latency_ms": avg_latency_ms,
            "p95_latency_ms": p95_latency_ms,
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
            "total_cost_usd": total_cost_usd,
            "flagged_interactions": flagged_count,
            "by_model": model_breakdown,
        },
        "lead_summaries": lead_summaries,
        "detected_patterns": patterns,
        "highlighted_problems": problems,
        "recommended_actions": recommendations,
    }
