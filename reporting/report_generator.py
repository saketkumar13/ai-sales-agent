import json
import os
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy.orm import Session
from channels.email_service import send_real_email
from db.models import Report, SimulatedInbox
from reporting.analytics import compute_bi_metrics


REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports" / "daily"


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _format_markdown_report(report_date: str, metrics: dict) -> str:
    ai = metrics["ai_metrics"]
    lines = [
        f"# Zoho CRM India AI Sales Agent - Daily Management Report ({report_date})",
        "",
        "## 1. Executive Funnel Summary",
        f"- **Total Leads**: {metrics['total_leads']}",
        f"- **Conversion Rate**: {metrics['conversion_rate_pct']}%",
        f"- **Avg Qualification Score**: {metrics['avg_qualification_score']} / 100",
        f"- **Avg Conversion Probability**: {metrics['avg_conversion_probability']}",
        f"- **Avg CSAT Rating**: {metrics['avg_csat'] if metrics['avg_csat'] is not None else 'N/A'} ({metrics['csat_responses']} responses)",
        f"- **Open AE Escalations**: {metrics['open_escalations']} (Total: {metrics['total_escalations']})",
        "",
        "### Funnel Stages",
    ]
    for stage, count in metrics["funnel_stages"].items():
        lines.append(f"- `{stage}`: {count}")

    lines.extend(["", "## 2. Product-Level Demand (Recommended Tier)"])
    for tier, count in metrics["product_demand"].items():
        lines.append(f"- **{tier}**: {count} lead(s)")

    lines.extend(["", "## 3. Intents, Objections & Lost Reasons", "### Observed Intents"])
    for intent, count in metrics["intents"].items():
        lines.append(f"- `{intent}`: {count}")

    lines.append("")
    lines.append("### Lost Sales Reasons")
    if metrics["lost_reasons"]:
        for reason, count in metrics["lost_reasons"].items():
            lines.append(f"- {reason}: {count}")
    else:
        lines.append("- None recorded")

    lines.extend(
        [
            "",
            "## 4. Lead-Level Summaries & Automated Dispositions",
            "| ID | Lead | Company | Stage | Plan | Score | Prob | Follow-ups | DNC |",
            "|---|---|---|---|---|---:|---:|---:|---|",
        ]
    )
    for l in metrics["lead_summaries"]:
        lines.append(
            f"| {l['id']} | {l['name']} | {l['company']} | {l['stage']} | "
            f"{l['recommended_plan'] or 'TBD'} | {l['qualification_score']} | "
            f"{l['conversion_probability']} | {l['followup_count']} | {l['do_not_contact']} |"
        )

    lines.extend(
        [
            "",
            "## 5. AI Performance, Latency, Token & Cost Metrics",
            f"- **Total AI Turns**: {ai['total_ai_turns']}",
            f"- **Average Latency**: {ai['avg_latency_ms']} ms (P95: {ai['p95_latency_ms']} ms)",
            f"- **Total Tokens**: {ai['total_input_tokens']} input / {ai['total_output_tokens']} output",
            f"- **Total Estimated LLM Cost**: ${ai['total_cost_usd']:.6f} USD",
            f"- **Flagged Interactions**: {ai['flagged_interactions']}",
            "",
            "### Model Breakdown",
        ]
    )
    for model_name, m_stats in ai["by_model"].items():
        lines.append(
            f"- **{model_name}**: {m_stats['turns']} turns | avg {m_stats['avg_latency_ms']} ms | "
            f"{m_stats['total_tokens']} tokens | ${m_stats['total_cost_usd']:.6f} USD"
        )

    lines.extend(["", "## 6. Detected Patterns"])
    for p in metrics["detected_patterns"] or ["Insufficient data for pattern detection."]:
        lines.append(f"- {p}")

    lines.extend(["", "## 7. Highlighted Problems"])
    for prob in metrics["highlighted_problems"] or ["No critical operational blockers detected."]:
        lines.append(f"- {prob}")

    lines.extend(["", "## 8. Recommended Follow-Up & Management Actions"])
    for rec in metrics["recommended_actions"]:
        lines.append(f"- {rec}")

    lines.append("")
    return "\n".join(lines)


def generate_daily_report(db: Session) -> dict:
    now = utcnow()
    report_date = now.strftime("%Y-%m-%d")
    metrics = compute_bi_metrics(db)
    markdown_content = _format_markdown_report(report_date, metrics)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    file_name = f"daily_report_{report_date}_{now.strftime('%H%M%S')}.md"
    file_path = REPORTS_DIR / file_name
    file_path.write_text(markdown_content, encoding="utf-8")

    rel_path = f"reports/daily/{file_name}"
    report = Report(
        report_date=report_date,
        metrics_json=json.dumps(metrics),
        markdown_content=markdown_content,
        file_path=rel_path,
        created_at=now,
    )
    db.add(report)

    manager_subject = f"Daily Sales Management Report ({report_date})"
    manager_email = os.getenv("MANAGER_EMAIL", "").strip()
    manager_email_delivery = (
        send_real_email(manager_email, manager_subject, markdown_content)
        if manager_email
        else None
    )

    db.add(
        SimulatedInbox(
            lead_id=None,
            inbox_type="manager",
            subject=manager_subject,
            body=markdown_content,
            created_at=now,
        )
    )

    db.commit()
    db.refresh(report)

    return {
        "report_id": report.id,
        "report_date": report.report_date,
        "file_path": report.file_path,
        "metrics": metrics,
        "markdown_content": markdown_content,
        "delivered_to_manager_inbox": True,
        "manager_email_delivery": manager_email_delivery,
    }
