import json
from sqlalchemy.orm import Session
from db.models import Addon, Product
from tools.discount_policy import check_discount_policy, load_policy_dict


def get_pricing_quote(
    db: Session,
    tier_code: str,
    seats: int,
    billing_cycle: str = "annual",
    addon_names: list[str] | None = None,
    discount_pct: float = 0.0,
) -> dict:
    code_norm = (tier_code or "STANDARD").strip().upper()
    cycle = (billing_cycle or "annual").strip().lower()
    if cycle not in ("annual", "monthly"):
        cycle = "annual"
    seats_int = max(1, int(seats or 1))

    product = (
        db.query(Product)
        .filter(Product.code == code_norm, Product.active.is_(True))
        .first()
    )
    if not product:
        product = (
            db.query(Product)
            .filter(Product.name.ilike(f"%{tier_code}%"), Product.active.is_(True))
            .first()
        )
    if not product:
        available = [p.code for p in db.query(Product).filter(Product.active.is_(True)).all()]
        return {
            "error": f"Active product tier '{tier_code}' not found.",
            "available_tiers": available,
        }

    if product.user_limit and seats_int > product.user_limit:
        return {
            "error": f"{product.name} supports a maximum of {product.user_limit} users (requested {seats_int} seats).",
            "recommended_upgrade": "STANDARD",
        }

    tax_policy = load_policy_dict(db, "tax_policy", {"gst_rate": 0.18, "currency": "INR"})
    gst_rate = float(tax_policy.get("gst_rate", 0.18))

    unit_monthly_price = (
        float(product.annual_price_inr)
        if cycle == "annual"
        else float(product.monthly_price_inr)
    )
    months_multiplier = 12 if cycle == "annual" else 1
    license_subtotal_inr = round(unit_monthly_price * seats_int * months_multiplier, 2)

    discount_check = check_discount_policy(
        db=db,
        billing_cycle=cycle,
        seats=seats_int,
        requested_discount_pct=float(discount_pct or 0.0),
    )

    applied_discount_pct = (
        float(discount_check["approved_discount_pct"])
        if discount_check["approved"]
        else 0.0
    )

    addon_items = []
    addons_total_inr = 0.0
    if addon_names:
        active_addons = db.query(Addon).filter(Addon.active.is_(True)).all()
        requested_lower = [a.strip().lower() for a in addon_names if a and a.strip()]
        for addon in active_addons:
            if any(req in addon.name.lower() or addon.name.lower() in req for req in requested_lower):
                addon_period_cost = round(float(addon.price_inr) * months_multiplier, 2)
                addons_total_inr += addon_period_cost
                addon_items.append(
                    {
                        "name": addon.name,
                        "unit_price_inr": float(addon.price_inr),
                        "billing_unit": addon.billing_unit,
                        "period_cost_inr": addon_period_cost,
                    }
                )

    discount_amount_inr = round(license_subtotal_inr * (applied_discount_pct / 100.0), 2)
    discounted_license_inr = round(license_subtotal_inr - discount_amount_inr, 2)
    taxable_subtotal_inr = round(discounted_license_inr + addons_total_inr, 2)
    gst_amount_inr = round(taxable_subtotal_inr * gst_rate, 2)
    total_incl_gst_inr = round(taxable_subtotal_inr + gst_amount_inr, 2)

    try:
        features = json.loads(product.key_features_json)
    except Exception:
        features = []

    return {
        "currency": "INR",
        "tier_code": product.code,
        "tier_name": product.name,
        "billing_cycle": cycle,
        "seats": seats_int,
        "months_billed": months_multiplier,
        "per_user_per_month_inr": unit_monthly_price,
        "license_subtotal_excl_gst_inr": license_subtotal_inr,
        "requested_discount_pct": float(discount_pct or 0.0),
        "applied_discount_pct": applied_discount_pct,
        "discount_approved": discount_check["approved"],
        "discount_note": discount_check["reason"],
        "requires_escalation": discount_check["requires_escalation"],
        "discount_amount_inr": discount_amount_inr,
        "addons": addon_items,
        "addons_subtotal_excl_gst_inr": round(addons_total_inr, 2),
        "taxable_subtotal_excl_gst_inr": taxable_subtotal_inr,
        "gst_rate_pct": round(gst_rate * 100, 2),
        "gst_amount_inr": gst_amount_inr,
        "total_incl_gst_inr": total_incl_gst_inr,
        "key_features": features,
    }
