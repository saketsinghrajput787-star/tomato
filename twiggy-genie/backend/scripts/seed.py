import json
from pathlib import Path
import sys

# Allow importing app.* when run as a script
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.db import supabase

DATA_DIR = ROOT / "data" / "twiggy_genie_v1"


def chunked(items: list, size: int = 200):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def seed_restaurants():
    with open(DATA_DIR / "restaurants.json", "r", encoding="utf-8") as f:
        restaurants = json.load(f)

    rows = [
        {
            "id": r["id"],
            "name": r["name"],
            "city": r["city"],
            "cuisine": r.get("cuisine"),
            "description": r.get("description", ""),
            "lat": r.get("lat"),
            "lng": r.get("lng"),
            "rating": r.get("rating"),
            "open_hours": r.get("open_hours"),
            "is_open": bool(r.get("is_open", True)),
            "price_band": r.get("price_band"),
        }
        for r in restaurants
    ]

    for batch in chunked(rows, 100):
        supabase.table("restaurants").upsert(batch, on_conflict="id").execute()
    print(f"Seeded {len(rows)} restaurants.")


def seed_dishes():
    with open(DATA_DIR / "dishes.json", "r", encoding="utf-8") as f:
        dishes = json.load(f)

    rows = [
        {
            "id": d["id"],
            "restaurant_id": d["restaurant_id"],
            "name": d["name"],
            "veg_type": d["veg_type"],
            "is_veg": d["veg_type"] == "veg",
            "is_eggetarian": d["veg_type"] in ("veg", "egg"),
            "is_jain": bool(d.get("jain_friendly", False)),
            "jain_friendly": bool(d.get("jain_friendly", False)),
            "spice_level": int(d.get("spice_level", 1)),
            "allergens": d.get("allergens") or [],
            "price": float(d["price"]),
            "prep_minutes": int(d.get("prep_minutes", 20)),
            "prep_time_min": int(d.get("prep_minutes", 20)),
            "rating": d.get("rating"),
        }
        for d in dishes
    ]

    for batch in chunked(rows, 250):
        supabase.table("dishes").upsert(batch, on_conflict="id").execute()
    print(f"Seeded {len(rows)} dishes.")


if __name__ == "__main__":
    seed_restaurants()
    seed_dishes()
    print("Database seeding complete!")