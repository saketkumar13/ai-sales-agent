import json
from pathlib import Path
from sqlalchemy.orm import Session
from db.models import (
    Addon,
    CompetitorDoc,
    Escalation,
    FollowUp,
    Lead,
    Message,
    Policy,
    Product,
    RagEmbedding,
    Report,
    SimulatedInbox,
)
from db.session import SessionLocal, init_db


SEED_FILE = Path(__file__).resolve().parent / "seed_data.json"


def seed_database(db: Session, force: bool = False):
    if not force and db.query(Product).count() > 0:
        return {"seeded": False, "reason": "already_populated"}

    with open(SEED_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    if force:
        db.query(RagEmbedding).delete()
        db.query(Report).delete()
        db.query(SimulatedInbox).delete()
        db.query(Escalation).delete()
        db.query(FollowUp).delete()
        db.query(Message).delete()
        db.query(Lead).delete()
        db.query(CompetitorDoc).delete()
        db.query(Policy).delete()
        db.query(Addon).delete()
        db.query(Product).delete()
        db.commit()

    for item in data["products"]:
        db.add(
            Product(
                code=item["code"],
                name=item["name"],
                annual_price_inr=item["annual_price_inr"],
                monthly_price_inr=item["monthly_price_inr"],
                user_limit=item["user_limit"],
                key_features_json=json.dumps(item["key_features"]),
                ideal_for=item["ideal_for"],
                active=item.get("active", True),
            )
        )

    for item in data["addons"]:
        db.add(
            Addon(
                name=item["name"],
                price_inr=item["price_inr"],
                billing_unit=item["billing_unit"],
                description=item["description"],
                active=item.get("active", True),
            )
        )

    for item in data["policies"]:
        db.add(
            Policy(
                key=item["key"],
                value_json=json.dumps(item["value"]),
            )
        )

    for item in data["competitor_docs"]:
        db.add(
            CompetitorDoc(
                competitor_name=item["competitor_name"],
                title=item["title"],
                content=item["content"],
                embedding_json=None,
            )
        )

    db.commit()
    return {
        "seeded": True,
        "products": len(data["products"]),
        "addons": len(data["addons"]),
        "policies": len(data["policies"]),
        "competitor_docs": len(data["competitor_docs"]),
    }


if __name__ == "__main__":
    init_db()
    with SessionLocal() as session:
        result = seed_database(session)
        print(result)
