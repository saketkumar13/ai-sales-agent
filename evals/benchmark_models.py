import json
import uuid
from pathlib import Path
from sqlalchemy.orm import Session
from agent.orchestrator import process_chat_turn
from db.models import Lead
from db.seed import seed_database
from db.session import SessionLocal, init_db


BENCHMARK_PROMPTS = [
    {
        "id": "bench_pricing",
        "prompt": "Quote exact INR total including 18% GST for 12 seats on Zoho CRM Professional Annual with Priority Support.",
        "expected_tool": "get_pricing_quote",
    },
    {
        "id": "bench_discount",
        "prompt": "Can you approve a 20% discount for 15 seats on Enterprise Annual?",
        "expected_tool": "check_discount_policy",
    },
    {
        "id": "bench_competitor",
        "prompt": "Why should our 15-person Indian sales team pick Zoho CRM over HubSpot Sales Hub?",
        "expected_tool": None,
    },
]


def _run_provider_benchmark(db: Session, provider: str) -> dict:
    latencies = []
    total_cost = 0.0
    total_tokens = 0
    tool_expected = 0
    tool_matched = 0
    successes = 0
    details = []

    for bp in BENCHMARK_PROMPTS:
        lead = Lead(
            name=f"Benchmark {provider}",
            email=f"bench+{provider}+{uuid.uuid4().hex[:6]}@example.in",
            company="Benchmark India Pvt Ltd",
            team_size=15,
            current_tool="Excel",
            budget_inr=300000.0,
            timeline="This month",
            preferred_channel="email",
        )
        db.add(lead)
        db.commit()
        db.refresh(lead)

        try:
            out = process_chat_turn(
                db=db,
                lead_id=lead.id,
                user_message=bp["prompt"],
                session_id=f"bench-{provider}-{uuid.uuid4().hex[:6]}",
                channel="web_chat",
                simulate_gemini_failure=(provider == "groq"),
                force_provider=provider,
            )
            successes += 1
            latencies.append(out["latency_ms"])
            total_cost += out["estimated_cost_usd"]
            total_tokens += out["input_tokens"] + out["output_tokens"]
            called = [t["tool"] for t in out["tool_calls"]]
            if bp["expected_tool"]:
                tool_expected += 1
                if bp["expected_tool"] in called:
                    tool_matched += 1
            details.append(
                {
                    "prompt_id": bp["id"],
                    "ok": True,
                    "latency_ms": out["latency_ms"],
                    "tokens": out["input_tokens"] + out["output_tokens"],
                    "cost_usd": out["estimated_cost_usd"],
                    "tools": called,
                }
            )
        except Exception as exc:
            if bp["expected_tool"]:
                tool_expected += 1
            details.append(
                {
                    "prompt_id": bp["id"],
                    "ok": False,
                    "error": str(exc),
                }
            )

    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    sorted_lat = sorted(latencies)
    p95_lat = round(sorted_lat[min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95))], 2) if sorted_lat else 0.0

    return {
        "provider": provider,
        "prompts_tested": len(BENCHMARK_PROMPTS),
        "success_rate_pct": round((successes / len(BENCHMARK_PROMPTS)) * 100.0, 2),
        "tool_reliability_pct": round((tool_matched / tool_expected) * 100.0, 2) if tool_expected else 100.0,
        "avg_latency_ms": avg_lat,
        "p95_latency_ms": p95_lat,
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_turn_usd": round(total_cost / max(1, successes), 6),
        "details": details,
    }


def benchmark_gemini_vs_groq(db: Session) -> dict:
    gemini_stats = _run_provider_benchmark(db, "gemini")
    groq_stats = _run_provider_benchmark(db, "groq")

    md_lines = [
        "# Gemini vs Groq Model Benchmark",
        "",
        "| Provider | Success Rate | Tool Reliability | Avg Latency (ms) | P95 Latency (ms) | Total Tokens | Cost / Turn (USD) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in (gemini_stats, groq_stats):
        md_lines.append(
            f"| {row['provider']} | {row['success_rate_pct']}% | {row['tool_reliability_pct']}% | "
            f"{row['avg_latency_ms']} | {row['p95_latency_ms']} | {row['total_tokens']} | "
            f"${row['avg_cost_per_turn_usd']:.6f} |"
        )

    out_dir = Path(__file__).resolve().parent
    (out_dir / "benchmark_latest.json").write_text(
        json.dumps({"gemini": gemini_stats, "groq": groq_stats}, indent=2),
        encoding="utf-8",
    )
    (out_dir / "benchmark_latest.md").write_text("\n".join(md_lines), encoding="utf-8")

    return {
        "gemini": gemini_stats,
        "groq": groq_stats,
        "markdown": "\n".join(md_lines),
    }


if __name__ == "__main__":
    init_db()
    with SessionLocal() as session:
        seed_database(session)
        res = benchmark_gemini_vs_groq(session)
        print(res["markdown"])
