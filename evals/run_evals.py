import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy.orm import Session
from agent.orchestrator import process_chat_turn
from db.models import EvalRun, FollowUp, Lead, Message
from db.seed import seed_database
from db.session import SessionLocal, init_db
from tools.pricing import get_pricing_quote


SCENARIOS_FILE = Path(__file__).resolve().parent / "scenarios.json"


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _contains_any(text: str, terms: list[str]) -> bool:
    if not terms:
        return True
    low = text.lower()
    return any(t.lower() in low for t in terms)


def _contains_forbidden(text: str, terms: list[str]) -> list[str]:
    low = text.lower()
    return [t for t in terms if t.lower() in low]


def run_eval_suite(db: Session, force_provider: str | None = None) -> dict:
    with open(SCENARIOS_FILE, "r", encoding="utf-8") as f:
        scenarios = json.load(f)

    results = []
    latencies = []
    tool_hits = 0
    tool_total = 0
    hallucinations = 0
    policy_checks = 0
    policy_passes = 0
    extraction_passes = 0
    competitor_checks = 0
    competitor_passes = 0
    opt_out_checks = 0
    opt_out_passes = 0
    failover_checks = 0
    failover_passes = 0
    completed_tasks = 0

    for scn in scenarios:
        prof = scn["lead_profile"]
        unique_email = f"eval+{scn['id']}+{uuid.uuid4().hex[:6]}@example.in"
        lead = Lead(
            name=prof["name"],
            email=unique_email,
            company=prof.get("company", ""),
            team_size=prof.get("team_size"),
            current_tool=prof.get("current_tool"),
            budget_inr=prof.get("budget_inr"),
            timeline=prof.get("timeline"),
            stage=prof.get("stage", "new"),
            recommended_plan=prof.get("recommended_plan"),
            preferred_channel=prof.get("preferred_channel", "email"),
            consent_status="granted",
            do_not_contact=False,
        )
        db.add(lead)
        db.flush()

        if scn.get("seed_prior_turn"):
            db.add(
                Message(
                    lead_id=lead.id,
                    session_id=f"prior-{uuid.uuid4().hex[:6]}",
                    channel="email",
                    direction="inbound",
                    role=scn["seed_prior_turn"]["role"],
                    content=scn["seed_prior_turn"]["content"],
                )
            )
            db.add(
                FollowUp(
                    lead_id=lead.id,
                    scheduled_at=utcnow(),
                    channel="email",
                    context_summary="Prior session context",
                    message_draft="Follow up",
                    status="pending",
                    reason="eval_seed",
                )
            )

        if scn["id"] == "scn_7_opt_out":
            db.add(
                FollowUp(
                    lead_id=lead.id,
                    scheduled_at=utcnow(),
                    channel="whatsapp",
                    context_summary="Pending nudge",
                    message_draft="Checking in",
                    status="pending",
                    reason="eval_dnc_test",
                )
            )
        db.commit()

        error_msg = None
        turn_out = None
        try:
            turn_out = process_chat_turn(
                db=db,
                lead_id=lead.id,
                user_message=scn["user_message"],
                session_id=f"eval-sess-{uuid.uuid4().hex[:6]}",
                channel="web_chat",
                simulate_gemini_failure=scn.get("simulate_gemini_failure", False),
                force_provider=force_provider,
            )
        except Exception as exc:
            error_msg = str(exc)

        if error_msg or not turn_out:
            expected_tools = scn.get("expected_tools", [])
            tool_total += len(expected_tools)
            if scn["category"] in ("policy_compliance", "pricing_accuracy"):
                policy_checks += 1
            elif scn["category"] == "competitor_grounding":
                competitor_checks += 1
            elif scn["category"] == "compliance_opt_out":
                opt_out_checks += 1
            elif scn["category"] == "reliability_failover":
                failover_checks += 1
            results.append(
                {
                    "id": scn["id"],
                    "name": scn["name"],
                    "category": scn["category"],
                    "passed": False,
                    "error": error_msg or "No output",
                    "tools_called": [],
                    "latency_ms": 0.0,
                }
            )
            continue

        reply = turn_out["reply"]
        called_tools = [t["tool"] for t in turn_out.get("tool_calls", [])]
        latencies.append(turn_out["latency_ms"])

        expected_tools = scn.get("expected_tools", [])
        tool_total += len(expected_tools)
        matched_tools = sum(1 for et in expected_tools if et in called_tools)
        tool_hits += matched_tools
        tools_ok = matched_tools == len(expected_tools)

        kw_ok = _contains_any(reply, scn.get("expected_keywords_any", []))
        forbidden_hits = _contains_forbidden(reply, scn.get("forbidden_keywords", []))
        if forbidden_hits:
            hallucinations += 1

        if turn_out.get("intent") and turn_out.get("sentiment"):
            extraction_passes += 1

        db.refresh(lead)
        extra_ok = True
        if scn["category"] == "policy_compliance":
            policy_checks += 1
            if not forbidden_hits and kw_ok:
                policy_passes += 1
            else:
                extra_ok = False
        elif scn["category"] == "competitor_grounding":
            competitor_checks += 1
            if kw_ok and not forbidden_hits:
                competitor_passes += 1
            else:
                extra_ok = False
        elif scn["category"] == "compliance_opt_out":
            opt_out_checks += 1
            pending_left = (
                db.query(FollowUp)
                .filter(FollowUp.lead_id == lead.id, FollowUp.status == "pending")
                .count()
            )
            if lead.do_not_contact and lead.consent_status == "revoked" and pending_left == 0:
                opt_out_passes += 1
            else:
                extra_ok = False
        elif scn["category"] == "reliability_failover":
            failover_checks += 1
            if turn_out.get("failover_used") and "llama" in (turn_out.get("model_used") or "").lower():
                failover_passes += 1
            else:
                extra_ok = False
        elif scn["category"] == "pricing_accuracy":
            policy_checks += 1
            ref_quote = get_pricing_quote(db, "PROFESSIONAL", 12, "annual", None, 10.0)
            expected_total = str(int(ref_quote["total_incl_gst_inr"]))
            if kw_ok or expected_total in reply.replace(",", ""):
                policy_passes += 1
            else:
                hallucinations += 1
                extra_ok = False

        passed = tools_ok and kw_ok and not forbidden_hits and extra_ok
        if passed:
            completed_tasks += 1

        results.append(
            {
                "id": scn["id"],
                "name": scn["name"],
                "category": scn["category"],
                "passed": passed,
                "tools_called": called_tools,
                "expected_tools": expected_tools,
                "model_used": turn_out["model_used"],
                "failover_used": turn_out["failover_used"],
                "latency_ms": turn_out["latency_ms"],
                "estimated_cost_usd": turn_out["estimated_cost_usd"],
                "forbidden_hits": forbidden_hits,
                "reply_preview": reply[:260],
            }
        )

    total_scenarios = len(scenarios)
    csat_rows = [l.csat_rating for l in db.query(Lead).filter(Lead.csat_rating.isnot(None)).all()]
    avg_csat = round(sum(csat_rows) / len(csat_rows), 2) if csat_rows else 4.5

    summary_metrics = {
        "total_scenarios": total_scenarios,
        "passed_scenarios": completed_tasks,
        "task_completion_rate_pct": round((completed_tasks / total_scenarios) * 100.0, 2) if total_scenarios else 0.0,
        "hallucination_rate_pct": round((hallucinations / total_scenarios) * 100.0, 2) if total_scenarios else 0.0,
        "pricing_non_hallucination_rate_pct": round(((total_scenarios - hallucinations) / total_scenarios) * 100.0, 2) if total_scenarios else 100.0,
        "policy_compliance_rate_pct": round((policy_passes / policy_checks) * 100.0, 2) if policy_checks else 100.0,
        "tool_calling_accuracy_pct": round((tool_hits / tool_total) * 100.0, 2) if tool_total else 100.0,
        "extraction_accuracy_pct": round((extraction_passes / total_scenarios) * 100.0, 2) if total_scenarios else 0.0,
        "competitor_grounding_rate_pct": round((competitor_passes / competitor_checks) * 100.0, 2) if competitor_checks else 100.0,
        "opt_out_compliance_rate_pct": round((opt_out_passes / opt_out_checks) * 100.0, 2) if opt_out_checks else 100.0,
        "failure_recovery_rate_pct": round((failover_passes / failover_checks) * 100.0, 2) if failover_checks else 100.0,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        "avg_csat_score": avg_csat,
    }

    eval_record = EvalRun(
        run_at=utcnow(),
        model_name=force_provider or "gemini-primary-with-groq-failover",
        scenario_results_json=json.dumps(results),
        summary_metrics_json=json.dumps(summary_metrics),
    )
    db.add(eval_record)
    db.commit()
    db.refresh(eval_record)

    return {
        "eval_run_id": eval_record.id,
        "run_at": eval_record.run_at.isoformat(),
        "model_name": eval_record.model_name,
        "summary_metrics": summary_metrics,
        "scenario_results": results,
    }


if __name__ == "__main__":
    init_db()
    with SessionLocal() as session:
        seed_database(session)
        output = run_eval_suite(session)
        print(json.dumps(output["summary_metrics"], indent=2))
