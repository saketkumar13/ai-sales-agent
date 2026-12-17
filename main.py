import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from agent.orchestrator import process_chat_turn, trigger_proactive_outreach
from agent.rag import reindex_knowledge_base
from agent.scorer import compute_hybrid_score, recommend_plan_from_db
from channels.email_service import get_email_config_status, send_real_email
from db.models import (
    Addon,
    CompetitorDoc,
    Escalation,
    EvalRun,
    FollowUp,
    Lead,
    Message,
    Policy,
    Product,
    Report,
    SimulatedInbox,
)
from db.seed import seed_database
from db.session import SessionLocal, get_db, init_db
from evals.benchmark_models import benchmark_gemini_vs_groq
from evals.run_evals import run_eval_suite
from reporting.analytics import compute_bi_metrics
from reporting.report_generator import generate_daily_report
from scheduler.daily_report import start_scheduler, stop_scheduler
from scheduler.followups import run_followup_scheduler

load_dotenv()

UI_DIR = Path(__file__).resolve().parent / "ui"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_database(db)
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(title="Zoho CRM India AI Sales Agent", lifespan=lifespan)
app.mount("/ui", StaticFiles(directory=str(UI_DIR)), name="ui")


class LeadCreate(BaseModel):
    name: str
    email: str
    phone: str | None = None
    company: str = ""
    team_size: int | None = None
    current_tool: str | None = None
    budget_inr: float | None = None
    timeline: str | None = None
    preferred_channel: str = "email"
    trigger_proactive: bool = True
    simulate_gemini_failure: bool = False


class ChatRequest(BaseModel):
    lead_id: int
    message: str
    session_id: str | None = None
    channel: str = "web_chat"
    simulate_gemini_failure: bool = False


class CsatRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)


class ProductPayload(BaseModel):
    code: str
    name: str
    annual_price_inr: float
    monthly_price_inr: float
    user_limit: int | None = None
    key_features: list[str] = []
    ideal_for: str = ""
    active: bool = True


class AddonPayload(BaseModel):
    name: str
    price_inr: float
    billing_unit: str
    description: str = ""
    active: bool = True


class PolicyPayload(BaseModel):
    value: dict


class CompetitorPayload(BaseModel):
    competitor_name: str
    title: str
    content: str


class FlagResolvePayload(BaseModel):
    resolution_note: str = "Knowledge base / policy updated and verified."
    rerun_test_message: str | None = None
    simulate_gemini_failure: bool = False


class TestEmailPayload(BaseModel):
    to_email: str
    subject: str = "Zoho CRM India AI Sales Agent - SMTP Test"
    body: str = "This is a test email from your Zoho CRM India AI Sales Agent."


@app.get("/")
def serve_home():
    return FileResponse(str(UI_DIR / "index.html"))


@app.get("/api/health")
def health_check():
    gemini_set = bool(os.getenv("GEMINI_API_KEY", "").strip()) and os.getenv("GEMINI_API_KEY") != "your_gemini_api_key_here"
    groq_set = bool(os.getenv("GROQ_API_KEY", "").strip()) and os.getenv("GROQ_API_KEY") != "your_groq_api_key_here"
    email_status = get_email_config_status()
    return {
        "status": "ok",
        "gemini_configured": gemini_set,
        "groq_configured": groq_set,
        **email_status,
    }


@app.post("/api/email/test")
def test_real_email(payload: TestEmailPayload):
    return send_real_email(payload.to_email, payload.subject, payload.body)


@app.get("/api/leads")
def list_leads(db: Session = Depends(get_db)):
    leads = db.query(Lead).order_by(Lead.updated_at.desc()).all()
    return [
        {
            "id": l.id,
            "name": l.name,
            "email": l.email,
            "phone": l.phone,
            "company": l.company,
            "team_size": l.team_size,
            "current_tool": l.current_tool,
            "budget_inr": l.budget_inr,
            "timeline": l.timeline,
            "stage": l.stage,
            "qualification_score": l.qualification_score,
            "conversion_probability": l.conversion_probability,
            "recommended_plan": l.recommended_plan,
            "preferred_channel": l.preferred_channel,
            "consent_status": l.consent_status,
            "do_not_contact": l.do_not_contact,
            "csat_rating": l.csat_rating,
            "followup_count": l.followup_count,
            "lost_reason": l.lost_reason,
            "created_at": l.created_at.isoformat(),
            "updated_at": l.updated_at.isoformat(),
        }
        for l in leads
    ]


@app.post("/api/leads")
def create_lead(payload: LeadCreate, db: Session = Depends(get_db)):
    rec_plan = recommend_plan_from_db(db, payload.team_size, payload.budget_inr)
    lead = Lead(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        company=payload.company,
        team_size=payload.team_size,
        current_tool=payload.current_tool,
        budget_inr=payload.budget_inr,
        timeline=payload.timeline,
        stage="new",
        recommended_plan=rec_plan,
        preferred_channel=payload.preferred_channel if payload.preferred_channel in ("email", "whatsapp") else "email",
        consent_status="granted",
        do_not_contact=False,
    )
    db.add(lead)
    db.flush()
    score_res = compute_hybrid_score(db, lead)
    lead.qualification_score = score_res["qualification_score"]
    lead.conversion_probability = score_res["conversion_probability"]
    db.commit()
    db.refresh(lead)

    outreach = None
    outreach_error = None
    if payload.trigger_proactive:
        try:
            outreach = trigger_proactive_outreach(
                db=db,
                lead_id=lead.id,
                simulate_gemini_failure=payload.simulate_gemini_failure,
            )
        except Exception as exc:
            outreach_error = str(exc)

    db.refresh(lead)
    return {
        "lead": {
            "id": lead.id,
            "name": lead.name,
            "email": lead.email,
            "company": lead.company,
            "stage": lead.stage,
            "qualification_score": lead.qualification_score,
            "conversion_probability": lead.conversion_probability,
            "recommended_plan": lead.recommended_plan,
            "preferred_channel": lead.preferred_channel,
        },
        "proactive_outreach": outreach,
        "proactive_error": outreach_error,
    }


@app.get("/api/leads/{lead_id}")
def get_lead_detail(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    msgs = (
        db.query(Message)
        .filter(Message.lead_id == lead.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    fus = (
        db.query(FollowUp)
        .filter(FollowUp.lead_id == lead.id)
        .order_by(FollowUp.created_at.desc())
        .all()
    )
    escs = (
        db.query(Escalation)
        .filter(Escalation.lead_id == lead.id)
        .order_by(Escalation.created_at.desc())
        .all()
    )

    return {
        "lead": {
            "id": lead.id,
            "name": lead.name,
            "email": lead.email,
            "phone": lead.phone,
            "company": lead.company,
            "team_size": lead.team_size,
            "current_tool": lead.current_tool,
            "budget_inr": lead.budget_inr,
            "timeline": lead.timeline,
            "stage": lead.stage,
            "qualification_score": lead.qualification_score,
            "conversion_probability": lead.conversion_probability,
            "recommended_plan": lead.recommended_plan,
            "preferred_channel": lead.preferred_channel,
            "consent_status": lead.consent_status,
            "do_not_contact": lead.do_not_contact,
            "csat_rating": lead.csat_rating,
            "sentiment_delta": lead.sentiment_delta,
            "followup_count": lead.followup_count,
            "lost_reason": lead.lost_reason,
        },
        "messages": [
            {
                "id": m.id,
                "session_id": m.session_id,
                "channel": m.channel,
                "direction": m.direction,
                "role": m.role,
                "content": m.content,
                "intent": m.intent,
                "sentiment": m.sentiment,
                "tool_calls": json.loads(m.tool_calls_json or "[]"),
                "model_used": m.model_used,
                "latency_ms": m.latency_ms,
                "input_tokens": m.input_tokens,
                "output_tokens": m.output_tokens,
                "estimated_cost_usd": m.estimated_cost_usd,
                "is_flagged": m.is_flagged,
                "flag_reason": m.flag_reason,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
        "follow_ups": [
            {
                "id": f.id,
                "scheduled_at": f.scheduled_at.isoformat(),
                "channel": f.channel,
                "context_summary": f.context_summary,
                "status": f.status,
                "reason": f.reason,
            }
            for f in fus
        ],
        "escalations": [
            {
                "id": e.id,
                "reason": e.reason,
                "summary": e.summary,
                "status": e.status,
                "created_at": e.created_at.isoformat(),
            }
            for e in escs
        ],
    }


@app.post("/api/leads/{lead_id}/proactive")
def trigger_proactive_for_lead(
    lead_id: int,
    simulate_gemini_failure: bool = False,
    db: Session = Depends(get_db),
):
    try:
        return trigger_proactive_outreach(db, lead_id, simulate_gemini_failure=simulate_gemini_failure)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/chat")
def chat_endpoint(payload: ChatRequest, db: Session = Depends(get_db)):
    try:
        return process_chat_turn(
            db=db,
            lead_id=payload.lead_id,
            user_message=payload.message,
            session_id=payload.session_id,
            channel=payload.channel,
            simulate_gemini_failure=payload.simulate_gemini_failure,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/leads/{lead_id}/csat")
def submit_csat(lead_id: int, payload: CsatRequest, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    lead.csat_rating = payload.rating
    db.commit()
    return {"lead_id": lead.id, "csat_rating": lead.csat_rating}


@app.get("/api/inbox")
def list_inbox(inbox_type: str | None = None, db: Session = Depends(get_db)):
    q = db.query(SimulatedInbox)
    if inbox_type and inbox_type in ("email", "whatsapp", "manager"):
        q = q.filter(SimulatedInbox.inbox_type == inbox_type)
    items = q.order_by(SimulatedInbox.created_at.desc(), SimulatedInbox.id.desc()).limit(100).all()
    return [
        {
            "id": i.id,
            "lead_id": i.lead_id,
            "inbox_type": i.inbox_type,
            "subject": i.subject,
            "body": i.body,
            "created_at": i.created_at.isoformat(),
        }
        for i in items
    ]


@app.get("/api/products")
def list_products(db: Session = Depends(get_db)):
    items = db.query(Product).order_by(Product.annual_price_inr.asc()).all()
    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "annual_price_inr": p.annual_price_inr,
            "monthly_price_inr": p.monthly_price_inr,
            "user_limit": p.user_limit,
            "key_features": json.loads(p.key_features_json or "[]"),
            "ideal_for": p.ideal_for,
            "active": p.active,
        }
        for p in items
    ]


@app.post("/api/products")
def create_product(payload: ProductPayload, db: Session = Depends(get_db)):
    prod = Product(
        code=payload.code.strip().upper(),
        name=payload.name,
        annual_price_inr=payload.annual_price_inr,
        monthly_price_inr=payload.monthly_price_inr,
        user_limit=payload.user_limit,
        key_features_json=json.dumps(payload.key_features),
        ideal_for=payload.ideal_for,
        active=payload.active,
    )
    db.add(prod)
    db.commit()
    db.refresh(prod)
    reindex_knowledge_base(db, compute_embeddings=False)
    return {"id": prod.id, "code": prod.code}


@app.put("/api/products/{product_id}")
def update_product(product_id: int, payload: ProductPayload, db: Session = Depends(get_db)):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    prod.code = payload.code.strip().upper()
    prod.name = payload.name
    prod.annual_price_inr = payload.annual_price_inr
    prod.monthly_price_inr = payload.monthly_price_inr
    prod.user_limit = payload.user_limit
    prod.key_features_json = json.dumps(payload.key_features)
    prod.ideal_for = payload.ideal_for
    prod.active = payload.active
    db.commit()
    reindex_knowledge_base(db, compute_embeddings=False)
    return {"updated": True, "id": prod.id}


@app.get("/api/addons")
def list_addons(db: Session = Depends(get_db)):
    items = db.query(Addon).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "price_inr": a.price_inr,
            "billing_unit": a.billing_unit,
            "description": a.description,
            "active": a.active,
        }
        for a in items
    ]


@app.post("/api/addons")
def create_addon(payload: AddonPayload, db: Session = Depends(get_db)):
    addon = Addon(
        name=payload.name,
        price_inr=payload.price_inr,
        billing_unit=payload.billing_unit,
        description=payload.description,
        active=payload.active,
    )
    db.add(addon)
    db.commit()
    db.refresh(addon)
    reindex_knowledge_base(db, compute_embeddings=False)
    return {"id": addon.id}


@app.put("/api/addons/{addon_id}")
def update_addon(addon_id: int, payload: AddonPayload, db: Session = Depends(get_db)):
    addon = db.query(Addon).filter(Addon.id == addon_id).first()
    if not addon:
        raise HTTPException(status_code=404, detail="Addon not found")
    addon.name = payload.name
    addon.price_inr = payload.price_inr
    addon.billing_unit = payload.billing_unit
    addon.description = payload.description
    addon.active = payload.active
    db.commit()
    reindex_knowledge_base(db, compute_embeddings=False)
    return {"updated": True, "id": addon.id}


@app.get("/api/policies")
def list_policies(db: Session = Depends(get_db)):
    items = db.query(Policy).all()
    return [
        {
            "id": p.id,
            "key": p.key,
            "value": json.loads(p.value_json),
            "updated_at": p.updated_at.isoformat(),
        }
        for p in items
    ]


@app.put("/api/policies/{policy_key}")
def update_policy(policy_key: str, payload: PolicyPayload, db: Session = Depends(get_db)):
    pol = db.query(Policy).filter(Policy.key == policy_key).first()
    if not pol:
        pol = Policy(key=policy_key, value_json=json.dumps(payload.value))
        db.add(pol)
    else:
        pol.value_json = json.dumps(payload.value)
    db.commit()
    reindex_knowledge_base(db, compute_embeddings=False)
    return {"updated": True, "key": policy_key}


@app.get("/api/competitors")
def list_competitors(db: Session = Depends(get_db)):
    items = db.query(CompetitorDoc).all()
    return [
        {
            "id": c.id,
            "competitor_name": c.competitor_name,
            "title": c.title,
            "content": c.content,
            "has_embedding": bool(c.embedding_json),
        }
        for c in items
    ]


@app.post("/api/competitors")
def create_competitor(payload: CompetitorPayload, db: Session = Depends(get_db)):
    doc = CompetitorDoc(
        competitor_name=payload.competitor_name,
        title=payload.title,
        content=payload.content,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    reindex_knowledge_base(db, compute_embeddings=True)
    return {"id": doc.id}


@app.put("/api/competitors/{doc_id}")
def update_competitor(doc_id: int, payload: CompetitorPayload, db: Session = Depends(get_db)):
    doc = db.query(CompetitorDoc).filter(CompetitorDoc.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Competitor doc not found")
    doc.competitor_name = payload.competitor_name
    doc.title = payload.title
    doc.content = payload.content
    db.commit()
    reindex_knowledge_base(db, compute_embeddings=True)
    return {"updated": True, "id": doc.id}


@app.post("/api/rag/reindex")
def reindex_rag(db: Session = Depends(get_db)):
    count = reindex_knowledge_base(db, compute_embeddings=True)
    return {"reindexed_chunks": count}


@app.get("/api/analytics")
def get_analytics(db: Session = Depends(get_db)):
    return compute_bi_metrics(db)


@app.post("/api/scheduler/run")
def run_scheduler_now(db: Session = Depends(get_db)):
    return run_followup_scheduler(db)


@app.post("/api/reports/run")
def run_daily_report_now(db: Session = Depends(get_db)):
    return generate_daily_report(db)


@app.get("/api/reports")
def list_reports(db: Session = Depends(get_db)):
    items = db.query(Report).order_by(Report.created_at.desc(), Report.id.desc()).limit(20).all()
    return [
        {
            "id": r.id,
            "report_date": r.report_date,
            "file_path": r.file_path,
            "metrics": json.loads(r.metrics_json),
            "markdown_content": r.markdown_content,
            "created_at": r.created_at.isoformat(),
        }
        for r in items
    ]


@app.get("/api/evals/runs")
def list_eval_runs(db: Session = Depends(get_db)):
    runs = db.query(EvalRun).order_by(EvalRun.run_at.desc(), EvalRun.id.desc()).limit(10).all()
    return [
        {
            "id": r.id,
            "run_at": r.run_at.isoformat(),
            "model_name": r.model_name,
            "summary_metrics": json.loads(r.summary_metrics_json),
            "scenario_results": json.loads(r.scenario_results_json),
        }
        for r in runs
    ]


@app.post("/api/evals/run")
def execute_evals(db: Session = Depends(get_db)):
    try:
        return run_eval_suite(db)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/evals/benchmark")
def execute_benchmark(db: Session = Depends(get_db)):
    try:
        return benchmark_gemini_vs_groq(db)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/flagged")
def list_flagged_messages(db: Session = Depends(get_db)):
    msgs = (
        db.query(Message)
        .filter(Message.is_flagged.is_(True))
        .order_by(Message.created_at.desc())
        .all()
    )
    out = []
    for m in msgs:
        lead = db.query(Lead).filter(Lead.id == m.lead_id).first()
        out.append(
            {
                "id": m.id,
                "lead_id": m.lead_id,
                "lead_name": lead.name if lead else "Unknown",
                "company": lead.company if lead else "",
                "content": m.content,
                "flag_reason": m.flag_reason,
                "model_used": m.model_used,
                "created_at": m.created_at.isoformat(),
            }
        )
    return out


@app.post("/api/flagged/{message_id}/resolve")
def resolve_flagged_message(
    message_id: int,
    payload: FlagResolvePayload,
    db: Session = Depends(get_db),
):
    msg = db.query(Message).filter(Message.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    rerun_result = None
    if payload.rerun_test_message:
        rerun_result = process_chat_turn(
            db=db,
            lead_id=msg.lead_id,
            user_message=payload.rerun_test_message,
            session_id=f"flag-rerun-{msg.id}",
            channel="web_chat",
            simulate_gemini_failure=payload.simulate_gemini_failure,
        )

    msg.is_flagged = False
    msg.flag_reason = f"RESOLVED: {payload.resolution_note}"
    db.commit()

    return {
        "resolved": True,
        "message_id": msg.id,
        "resolution_note": payload.resolution_note,
        "rerun_result": rerun_result,
    }


@app.get("/api/unit-economics")
def get_unit_economics(db: Session = Depends(get_db)):
    metrics = compute_bi_metrics(db)
    ai = metrics["ai_metrics"]
    turns = max(1, ai["total_ai_turns"])
    cost_per_turn = ai["total_cost_usd"] / turns
    avg_turns_per_lead = 5
    cost_per_lead = cost_per_turn * avg_turns_per_lead
    conv_rate = max(0.05, metrics["conversion_rate_pct"] / 100.0)
    cost_per_conversion = cost_per_lead / conv_rate
    monthly_1000_leads_usd = cost_per_lead * 1000.0
    inr_per_usd = 84.0
    return {
        "observed_ai_turns": ai["total_ai_turns"],
        "observed_total_cost_usd": ai["total_cost_usd"],
        "cost_per_interaction_usd": round(cost_per_turn, 6),
        "cost_per_interaction_inr": round(cost_per_turn * inr_per_usd, 4),
        "avg_turns_per_lead_assumption": avg_turns_per_lead,
        "cost_per_lead_usd": round(cost_per_lead, 5),
        "cost_per_conversion_usd": round(cost_per_conversion, 4),
        "cost_per_conversion_inr": round(cost_per_conversion * inr_per_usd, 2),
        "monthly_cost_per_1000_leads_usd": round(monthly_1000_leads_usd, 2),
        "monthly_cost_per_1000_leads_inr": round(monthly_1000_leads_usd * inr_per_usd, 2),
        "estimated_avg_deal_arr_inr": 201600,
    }
