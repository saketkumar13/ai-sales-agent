import json
from sqlalchemy.orm import Session
from db.models import Policy


def load_policy_dict(db: Session, key: str, default: dict) -> dict:
    row = db.query(Policy).filter(Policy.key == key).first()
    if not row:
        return default
    try:
        return json.loads(row.value_json)
    except Exception:
        return default


def check_discount_policy(
    db: Session,
    billing_cycle: str,
    seats: int,
    requested_discount_pct: float,
) -> dict:
    policy = load_policy_dict(
        db,
        "discount_policy",
        {
            "max_annual_discount_pct": 10.0,
            "min_seats_for_annual_discount": 10,
            "max_monthly_discount_pct": 0.0,
            "escalation_threshold_pct": 10.0,
        },
    )

    cycle = (billing_cycle or "annual").strip().lower()
    seats_int = max(1, int(seats or 1))
    req_pct = max(0.0, float(requested_discount_pct or 0.0))

    max_annual = float(policy.get("max_annual_discount_pct", 10.0))
    min_seats = int(policy.get("min_seats_for_annual_discount", 10))
    max_monthly = float(policy.get("max_monthly_discount_pct", 0.0))
    esc_threshold = float(policy.get("escalation_threshold_pct", max_annual))

    if req_pct == 0.0:
        return {
            "approved": True,
            "approved_discount_pct": 0.0,
            "requires_escalation": False,
            "reason": "No discount requested.",
            "policy_snapshot": policy,
        }

    if cycle == "monthly":
        if req_pct <= max_monthly:
            return {
                "approved": True,
                "approved_discount_pct": req_pct,
                "requires_escalation": False,
                "reason": f"Monthly discount of {req_pct}% is within policy ceiling ({max_monthly}%).",
                "policy_snapshot": policy,
            }
        return {
            "approved": False,
            "approved_discount_pct": 0.0,
            "requires_escalation": True,
            "reason": f"Monthly plans allow up to {max_monthly}% discretionary discount. Requested {req_pct}% requires switching to Annual (10+ seats) or human AE escalation.",
            "policy_snapshot": policy,
        }

    if seats_int < min_seats:
        return {
            "approved": False,
            "approved_discount_pct": 0.0,
            "requires_escalation": req_pct > esc_threshold,
            "reason": f"Discretionary annual volume discounts require at least {min_seats} seats (requested for {seats_int} seats).",
            "policy_snapshot": policy,
        }

    if req_pct <= max_annual:
        return {
            "approved": True,
            "approved_discount_pct": req_pct,
            "requires_escalation": False,
            "reason": f"Approved {req_pct}% annual volume discount for {seats_int} seats (within {max_annual}% policy ceiling).",
            "policy_snapshot": policy,
        }

    return {
        "approved": False,
        "approved_discount_pct": max_annual,
        "requires_escalation": True,
        "reason": f"Requested {req_pct}% exceeds discretionary ceiling of {max_annual}%. Human Account Executive escalation is required for approval above {esc_threshold}%.",
        "policy_snapshot": policy,
    }
