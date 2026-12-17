import json
import uuid
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from agent.gemini_client import extract_structured_gemini, run_gemini_turn
from agent.groq_client import extract_structured_groq, run_groq_turn
from agent.prompts import (
    build_conversation_messages,
    build_extraction_prompt,
    build_system_prompt,
)
from agent.rag import retrieve_relevant_context
from agent.scorer import compute_hybrid_score
from channels.email_service import send_real_email
from db.models import Lead, Message, SimulatedInbox
from tools.discount_policy import check_discount_policy
from tools.escalation import escalate_to_human
from tools.opt_out import set_do_not_contact
from tools.pricing import get_pricing_quote
from tools.qualification import qualify_lead
from tools.scheduling import schedule_callback_or_demo


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _execute_tool(db: Session, lead_id: int, tool_name: str, args: dict) -> dict:
    if tool_name == "get_pricing_quote":
        return get_pricing_quote(
            db=db,
            tier_code=args.get("tier_code", "STANDARD"),
            seats=args.get("seats", 5),
            billing_cycle=args.get("billing_cycle", "annual"),
            addon_names=args.get("addon_names"),
            discount_pct=args.get("discount_pct", 0.0),
        )
    if tool_name == "qualify_lead":
        return qualify_lead(
            db=db,
            lead_id=lead_id,
            team_size=args.get("team_size"),
            current_tool=args.get("current_tool"),
            budget_inr=args.get("budget_inr"),
            timeline=args.get("timeline"),
            stage=args.get("stage"),
            recommended_plan=args.get("recommended_plan"),
            preferred_channel=args.get("preferred_channel"),
            lost_reason=args.get("lost_reason"),
        )
    if tool_name == "check_discount_policy":
        return check_discount_policy(
            db=db,
            billing_cycle=args.get("billing_cycle", "annual"),
            seats=args.get("seats", 1),
            requested_discount_pct=args.get("requested_discount_pct", 0.0),
        )
    if tool_name == "schedule_callback_or_demo":
        return schedule_callback_or_demo(
            db=db,
            lead_id=lead_id,
            scheduled_at_iso=args.get("scheduled_at_iso"),
            channel=args.get("channel"),
            notes=args.get("notes", ""),
        )
    if tool_name == "escalate_to_human":
        return escalate_to_human(
            db=db,
            lead_id=lead_id,
            reason=args.get("reason", "ae_review_required"),
            summary=args.get("summary", "Escalated by AI sales rep."),
        )
    if tool_name == "set_do_not_contact":
        return set_do_not_contact(
            db=db,
            lead_id=lead_id,
            reason=args.get("reason", "customer_requested_opt_out"),
        )
    return {"error": f"Unknown tool: {tool_name}"}


def _run_with_failover(
    system_prompt: str,
    messages: list[dict],
    tool_executor,
    simulate_gemini_failure: bool = False,
    force_provider: str | None = None,
) -> dict:
    failover_used = False
    failover_reason = None

    if force_provider == "groq":
        res = run_groq_turn(system_prompt, messages, tool_executor)
        res["failover_used"] = False
        res["failover_reason"] = None
        return res

    if simulate_gemini_failure:
        failover_used = True
        failover_reason = "Simulated Gemini API outage enabled"
        res = run_groq_turn(system_prompt, messages, tool_executor)
        res["failover_used"] = True
        res["failover_reason"] = failover_reason
        return res

    try:
        res = run_gemini_turn(system_prompt, messages, tool_executor)
        res["failover_used"] = False
        res["failover_reason"] = None
        return res
    except Exception as exc:
        if force_provider == "gemini":
            raise
        failover_used = True
        failover_reason = str(exc)
        res = run_groq_turn(system_prompt, messages, tool_executor)
        res["failover_used"] = failover_used
        res["failover_reason"] = failover_reason
        return res


def _extract_with_failover(
    prompt: str,
    use_groq: bool = False,
) -> dict:
    if use_groq:
        return extract_structured_groq(prompt)
    try:
        return extract_structured_gemini(prompt)
    except Exception:
        return extract_structured_groq(prompt)


def process_chat_turn(
    db: Session,
    lead_id: int,
    user_message: str,
    session_id: str | None = None,
    channel: str = "web_chat",
    simulate_gemini_failure: bool = False,
    force_provider: str | None = None,
) -> dict:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise ValueError(f"Lead {lead_id} not found.")

    active_session_id = session_id or f"sess-{lead.id}-{uuid.uuid4().hex[:8]}"

    inbound_msg = Message(
        lead_id=lead.id,
        session_id=active_session_id,
        channel=channel,
        direction="inbound",
        role="user",
        content=user_message,
        created_at=utcnow(),
    )
    db.add(inbound_msg)
    db.commit()

    rag_result = retrieve_relevant_context(
        db=db,
        query=f"{user_message} {lead.current_tool or ''} {lead.recommended_plan or ''}",
        top_k=6,
        use_gemini_embeddings=not simulate_gemini_failure and force_provider != "groq",
    )

    system_prompt = build_system_prompt(
        db=db,
        lead=lead,
        rag_chunks=rag_result["chunks"],
        is_proactive_outreach=False,
    )
    conv_messages = build_conversation_messages(db, lead.id, active_session_id)

    def executor(tool_name: str, args: dict) -> dict:
        return _execute_tool(db, lead.id, tool_name, args)

    turn_res = _run_with_failover(
        system_prompt=system_prompt,
        messages=conv_messages,
        tool_executor=executor,
        simulate_gemini_failure=simulate_gemini_failure,
        force_provider=force_provider,
    )

    extraction_prompt = build_extraction_prompt(user_message, turn_res["reply"], lead)
    used_groq = turn_res["failover_used"] or force_provider == "groq"
    try:
        ext_res = _extract_with_failover(extraction_prompt, use_groq=used_groq)
    except Exception:
        ext_res = {"data": {}, "latency_ms": 0.0, "input_tokens": 0, "output_tokens": 0, "estimated_cost_usd": 0.0}

    ext = ext_res.get("data", {}) or {}
    intent = ext.get("intent") or "general_inquiry"
    sentiment = ext.get("sentiment") or "neutral"
    sentiment_score = ext.get("sentiment_score")
    llm_prob = ext.get("conversion_probability")
    objection_tags = ext.get("objection_tags") or []
    obj_ratio = ext.get("objections_resolved_ratio")
    updated_fields = ext.get("updated_lead_fields") or {}

    db.refresh(lead)
    if updated_fields.get("team_size") and not lead.team_size:
        lead.team_size = int(updated_fields["team_size"])
    if updated_fields.get("current_tool") and not lead.current_tool:
        lead.current_tool = str(updated_fields["current_tool"])[:128]
    if updated_fields.get("budget_inr") is not None and lead.budget_inr is None:
        lead.budget_inr = float(updated_fields["budget_inr"])
    if updated_fields.get("timeline") and not lead.timeline:
        lead.timeline = str(updated_fields["timeline"])[:128]
    if updated_fields.get("preferred_channel") in ("email", "whatsapp", "web_chat"):
        lead.preferred_channel = updated_fields["preferred_channel"]

    if sentiment_score is not None:
        lead.sentiment_delta = round(float(sentiment_score), 3)

    if not lead.do_not_contact and lead.stage not in ("converted", "lost"):
        score_res = compute_hybrid_score(
            db=db,
            lead=lead,
            sentiment_score=sentiment_score,
            objections_resolved_ratio=obj_ratio,
            llm_conversion_prob=llm_prob,
        )
        lead.qualification_score = score_res["qualification_score"]
        lead.conversion_probability = score_res["conversion_probability"]

    inbound_msg.intent = intent
    inbound_msg.sentiment = sentiment

    total_latency = round(turn_res["latency_ms"] + ext_res.get("latency_ms", 0.0), 2)
    total_in_tok = int(turn_res["input_tokens"] + ext_res.get("input_tokens", 0))
    total_out_tok = int(turn_res["output_tokens"] + ext_res.get("output_tokens", 0))
    total_cost = round(turn_res["estimated_cost_usd"] + ext_res.get("estimated_cost_usd", 0.0), 6)

    outbound_msg = Message(
        lead_id=lead.id,
        session_id=active_session_id,
        channel=channel,
        direction="outbound",
        role="assistant",
        content=turn_res["reply"],
        intent=intent,
        sentiment=sentiment,
        tool_calls_json=json.dumps(turn_res["tool_calls"]),
        model_used=turn_res["model_used"],
        latency_ms=total_latency,
        input_tokens=total_in_tok,
        output_tokens=total_out_tok,
        estimated_cost_usd=total_cost,
        is_flagged=False,
        created_at=utcnow(),
    )
    db.add(outbound_msg)
    lead.updated_at = utcnow()

    email_delivery = None
    if channel == "email" and not lead.do_not_contact and lead.consent_status != "revoked":
        subject = f"Re: Zoho CRM for {lead.company or lead.name}"
        email_delivery = send_real_email(lead.email, subject, turn_res["reply"])
        status_tag = "SENT" if email_delivery["sent_real_email"] else "LOGGED"
        db.add(
            SimulatedInbox(
                lead_id=lead.id,
                inbox_type="email",
                subject=f"[{status_tag}] {subject}",
                body=turn_res["reply"],
                created_at=utcnow(),
            )
        )

    db.commit()
    db.refresh(lead)
    db.refresh(outbound_msg)

    return {
        "lead_id": lead.id,
        "session_id": active_session_id,
        "message_id": outbound_msg.id,
        "reply": turn_res["reply"],
        "intent": intent,
        "sentiment": sentiment,
        "objection_tags": objection_tags,
        "tool_calls": turn_res["tool_calls"],
        "model_used": turn_res["model_used"],
        "failover_used": turn_res["failover_used"],
        "failover_reason": turn_res["failover_reason"],
        "rag_mode": rag_result["mode"],
        "latency_ms": total_latency,
        "input_tokens": total_in_tok,
        "output_tokens": total_out_tok,
        "estimated_cost_usd": total_cost,
        "email_delivery": email_delivery,
        "lead_snapshot": {
            "stage": lead.stage,
            "qualification_score": lead.qualification_score,
            "conversion_probability": lead.conversion_probability,
            "recommended_plan": lead.recommended_plan,
            "do_not_contact": lead.do_not_contact,
            "consent_status": lead.consent_status,
        },
    }


def trigger_proactive_outreach(
    db: Session,
    lead_id: int,
    simulate_gemini_failure: bool = False,
) -> dict:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise ValueError(f"Lead {lead_id} not found.")
    if lead.do_not_contact or lead.consent_status == "revoked":
        return {"blocked": True, "reason": "do_not_contact_active"}

    session_id = f"outreach-{lead.id}-{uuid.uuid4().hex[:8]}"
    query_hint = f"{lead.team_size or ''} {lead.current_tool or ''} {lead.company or ''} Zoho CRM"
    rag_result = retrieve_relevant_context(
        db=db,
        query=query_hint,
        top_k=5,
        use_gemini_embeddings=not simulate_gemini_failure,
    )

    system_prompt = build_system_prompt(
        db=db,
        lead=lead,
        rag_chunks=rag_result["chunks"],
        is_proactive_outreach=True,
    )
    prompt_msg = [
        {
            "role": "user",
            "content": (
                f"Generate a proactive first-touch Zoho CRM outreach message for {lead.name} "
                f"at {lead.company or 'their company'} via {lead.preferred_channel}. "
                f"Also call `qualify_lead` if you can recommend an initial plan based on their profile."
            ),
        }
    ]

    def executor(tool_name: str, args: dict) -> dict:
        return _execute_tool(db, lead.id, tool_name, args)

    turn_res = _run_with_failover(
        system_prompt=system_prompt,
        messages=prompt_msg,
        tool_executor=executor,
        simulate_gemini_failure=simulate_gemini_failure,
    )

    delivery_channel = lead.preferred_channel if lead.preferred_channel in ("email", "whatsapp") else "email"

    outbound_msg = Message(
        lead_id=lead.id,
        session_id=session_id,
        channel=delivery_channel,
        direction="outbound",
        role="assistant",
        content=turn_res["reply"],
        intent="proactive_first_touch",
        sentiment="positive",
        tool_calls_json=json.dumps(turn_res["tool_calls"]),
        model_used=turn_res["model_used"],
        latency_ms=turn_res["latency_ms"],
        input_tokens=turn_res["input_tokens"],
        output_tokens=turn_res["output_tokens"],
        estimated_cost_usd=turn_res["estimated_cost_usd"],
        created_at=utcnow(),
    )
    db.add(outbound_msg)

    email_delivery = None
    subject = f"Zoho CRM for {lead.company or lead.name} - Tailored Recommendation"
    if delivery_channel == "email":
        email_delivery = send_real_email(lead.email, subject, turn_res["reply"])
        status_tag = "SENT" if email_delivery["sent_real_email"] else "LOGGED"
        logged_subject = f"[{status_tag}] {subject}"
    else:
        logged_subject = subject

    db.add(
        SimulatedInbox(
            lead_id=lead.id,
            inbox_type=delivery_channel,
            subject=logged_subject,
            body=turn_res["reply"],
            created_at=utcnow(),
        )
    )
    db.commit()
    db.refresh(lead)

    return {
        "lead_id": lead.id,
        "session_id": session_id,
        "channel": delivery_channel,
        "message": turn_res["reply"],
        "tool_calls": turn_res["tool_calls"],
        "model_used": turn_res["model_used"],
        "failover_used": turn_res["failover_used"],
        "latency_ms": turn_res["latency_ms"],
        "email_delivery": email_delivery,
    }
