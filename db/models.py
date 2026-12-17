from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(128), nullable=False)
    annual_price_inr = Column(Float, nullable=False)
    monthly_price_inr = Column(Float, nullable=False)
    user_limit = Column(Integer, nullable=True)
    key_features_json = Column(Text, nullable=False, default="[]")
    ideal_for = Column(Text, nullable=False, default="")
    active = Column(Boolean, nullable=False, default=True)


class Addon(Base):
    __tablename__ = "addons"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), unique=True, nullable=False)
    price_inr = Column(Float, nullable=False)
    billing_unit = Column(String(128), nullable=False)
    description = Column(Text, nullable=False, default="")
    active = Column(Boolean, nullable=False, default=True)


class Policy(Base):
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(128), unique=True, nullable=False, index=True)
    value_json = Column(Text, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class CompetitorDoc(Base):
    __tablename__ = "competitor_docs"

    id = Column(Integer, primary_key=True, index=True)
    competitor_name = Column(String(128), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    content = Column(Text, nullable=False)
    embedding_json = Column(Text, nullable=True)


class RagEmbedding(Base):
    __tablename__ = "rag_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    source_type = Column(String(64), nullable=False, index=True)
    source_id = Column(Integer, nullable=False, index=True)
    chunk_text = Column(Text, nullable=False)
    embedding_json = Column(Text, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    email = Column(String(256), nullable=False)
    phone = Column(String(64), nullable=True)
    company = Column(String(256), nullable=False, default="")
    team_size = Column(Integer, nullable=True)
    current_tool = Column(String(128), nullable=True)
    budget_inr = Column(Float, nullable=True)
    timeline = Column(String(128), nullable=True)
    stage = Column(String(64), nullable=False, default="new", index=True)
    qualification_score = Column(Float, nullable=False, default=0.0)
    conversion_probability = Column(Float, nullable=False, default=0.1)
    recommended_plan = Column(String(64), nullable=True)
    preferred_channel = Column(String(32), nullable=False, default="email")
    consent_status = Column(String(32), nullable=False, default="granted")
    do_not_contact = Column(Boolean, nullable=False, default=False)
    csat_rating = Column(Integer, nullable=True)
    sentiment_delta = Column(Float, nullable=False, default=0.0)
    followup_count = Column(Integer, nullable=False, default=0)
    lost_reason = Column(String(256), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    messages = relationship("Message", back_populates="lead", cascade="all, delete-orphan")
    follow_ups = relationship("FollowUp", back_populates="lead", cascade="all, delete-orphan")
    escalations = relationship("Escalation", back_populates="lead", cascade="all, delete-orphan")
    inbox_items = relationship("SimulatedInbox", back_populates="lead", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    session_id = Column(String(128), nullable=False, index=True)
    channel = Column(String(32), nullable=False, default="web_chat")
    direction = Column(String(32), nullable=False, default="inbound")
    role = Column(String(32), nullable=False)
    content = Column(Text, nullable=False)
    intent = Column(String(128), nullable=True)
    sentiment = Column(String(64), nullable=True)
    tool_calls_json = Column(Text, nullable=True)
    model_used = Column(String(128), nullable=True)
    latency_ms = Column(Float, nullable=True)
    input_tokens = Column(Integer, nullable=True, default=0)
    output_tokens = Column(Integer, nullable=True, default=0)
    estimated_cost_usd = Column(Float, nullable=True, default=0.0)
    is_flagged = Column(Boolean, nullable=False, default=False)
    flag_reason = Column(String(256), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    lead = relationship("Lead", back_populates="messages")


class FollowUp(Base):
    __tablename__ = "follow_ups"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    scheduled_at = Column(DateTime, nullable=False)
    channel = Column(String(32), nullable=False, default="email")
    context_summary = Column(Text, nullable=False, default="")
    message_draft = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="pending", index=True)
    reason = Column(String(256), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)

    lead = relationship("Lead", back_populates="follow_ups")


class Escalation(Base):
    __tablename__ = "escalations"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    reason = Column(String(256), nullable=False)
    summary = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="open")
    created_at = Column(DateTime, nullable=False, default=utcnow)

    lead = relationship("Lead", back_populates="escalations")


class SimulatedInbox(Base):
    __tablename__ = "simulated_inbox"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=True, index=True)
    inbox_type = Column(String(32), nullable=False, index=True)
    subject = Column(String(256), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    lead = relationship("Lead", back_populates="inbox_items")


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    report_date = Column(String(32), nullable=False, index=True)
    metrics_json = Column(Text, nullable=False)
    markdown_content = Column(Text, nullable=False)
    file_path = Column(String(512), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_at = Column(DateTime, nullable=False, default=utcnow)
    model_name = Column(String(128), nullable=False)
    scenario_results_json = Column(Text, nullable=False)
    summary_metrics_json = Column(Text, nullable=False)
