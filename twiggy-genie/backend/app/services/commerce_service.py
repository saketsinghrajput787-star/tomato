from datetime import datetime, timedelta, timezone
import json
import logging
import math
from pathlib import Path
import threading
from typing import Literal, Optional

from app.core.cache import catalog_cache, request_cache_status
from app.core.config import settings
from app.core.db import supabase
from app.core.auth import get_or_create_cart_id
from app.services.guardrails import (
    normalize_diet,
    validate_item_for_user,
    requires_high_value_reconfirm,
    sanitize_restaurant,
)

logger = logging.getLogger(__name__)
RESTAURANT_MENU_CACHE_TTL = 600
SEARCH_DISHES_CACHE_TTL = 300

DEFAULT_WALLET_BALANCE = 2000.0
VOICE_PAY_LIMIT = 1000.0
_WALLET_FILE = Path(__file__).resolve().parent.parent.parent / "data" / "wallets.json"
_WALLET_LOCK = threading.Lock()


def _load_wallets() -> dict[str, float]:
    if not _WALLET_FILE.exists():
        return {}
    try:
        data = json.loads(_WALLET_FILE.read_text(encoding="utf-8"))
        return {str(k): float(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def _save_wallets(wallets: dict[str, float]) -> None:
    _WALLET_FILE.parent.mkdir(parents=True, exist_ok=True)
    _WALLET_FILE.write_text(json.dumps(wallets, indent=2), encoding="utf-8")


def get_wallet_balance(user: dict) -> float:
    user_id = str(user["id"])
    with _WALLET_LOCK:
        wallets = _load_wallets()
        if user_id not in wallets:
            wallets[user_id] = DEFAULT_WALLET_BALANCE
            _save_wallets(wallets)
        return round(float(wallets[user_id]), 2)


def deduct_wallet_balance(user: dict, amount: float) -> tuple[bool, float]:
    user_id = str(user["id"])
    with _WALLET_LOCK:
        wallets = _load_wallets()
        bal = float(wallets.get(user_id, DEFAULT_WALLET_BALANCE))
        if bal < amount:
            return False, round(bal, 2)
        new_bal = round(bal - amount, 2)
        wallets[user_id] = new_bal
        _save_wallets(wallets)
        return True, new_bal

# Approximate city center coordinates for ETA calculation
CITY_CENTERS = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def estimate_eta_minutes(prep_minutes: int, rest_lat: Optional[float], rest_lng: Optional[float], city: str) -> int:
    if rest_lat is None or rest_lng is None:
        return prep_minutes + 15
    c_lat, c_lng = CITY_CENTERS.get((city or "").lower(), (rest_lat, rest_lng))
    # Haversine distance in km
    r = 6371.0
    dlat = math.radians(rest_lat - c_lat)
    dlng = math.radians(rest_lng - c_lng)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(c_lat)) * math.cos(math.radians(rest_lat)) * math.sin(dlng / 2) ** 2
    )
    dist_km = 2 * r * math.asin(math.sqrt(a))
    travel_min = max(5, min(40, int(round(dist_km * 3.0))))
    return int(prep_minutes) + travel_min


def search_restaurants(city: str, cuisine: Optional[str] = None, open_only: bool = True) -> list[dict]:
    cache_key = ("restaurants", (city or "").strip().lower(), (cuisine or "").strip().lower(), bool(open_only))
    hit, cached = catalog_cache.get(cache_key)
    if hit:
        request_cache_status.set("HIT")
        logger.info("[CACHE HIT] search_restaurants key=%s", cache_key)
        return cached

    q = supabase.table("restaurants").select("*").ilike("city", city)
    if cuisine:
        q = q.ilike("cuisine", f"%{cuisine}%")
    if open_only:
        q = q.eq("is_open", True)
    res = q.order("rating", desc=True).limit(20).execute()
    data = [sanitize_restaurant(r) for r in (res.data or [])]
    catalog_cache.set(cache_key, data, RESTAURANT_MENU_CACHE_TTL)
    request_cache_status.set("MISS")
    logger.info("[CACHE MISS] search_restaurants key=%s", cache_key)
    return data


def get_menu(restaurant_id: str, user: dict, max_price: Optional[float] = None, min_spice: Optional[int] = None) -> dict:
    norm_diet = normalize_diet(user.get("diet"))
    norm_allergens = tuple(sorted(a.strip().lower() for a in (user.get("allergens") or []) if a and a.strip()))
    cache_key = ("menu", restaurant_id, norm_diet, norm_allergens, max_price, min_spice)
    hit, cached = catalog_cache.get(cache_key)
    if hit:
        request_cache_status.set("HIT")
        logger.info("[CACHE HIT] get_menu key=%s", cache_key)
        return cached

    r_res = supabase.table("restaurants").select("*").eq("id", restaurant_id).limit(1).execute()
    if not r_res.data:
        return {"error": f"Restaurant '{restaurant_id}' not found."}
    restaurant = sanitize_restaurant(r_res.data[0])

    d_q = supabase.table("dishes").select("*").eq("restaurant_id", restaurant_id)
    if max_price is not None:
        d_q = d_q.lte("price", max_price)
    if min_spice is not None:
        d_q = d_q.gte("spice_level", min_spice)
    dishes = d_q.order("rating", desc=True).execute().data or []

    safe_dishes = []
    for d in dishes:
        ok, _ = validate_item_for_user(user, d, restaurant)
        if ok:
            eta = estimate_eta_minutes(d.get("prep_minutes", 20), restaurant.get("lat"), restaurant.get("lng"), restaurant["city"])
            safe_dishes.append({**d, "eta_minutes": eta})

    menu_data = {
        "restaurant": {
            "id": restaurant["id"],
            "name": restaurant["name"],
            "description": restaurant.get("description", ""),
            "city": restaurant["city"],
            "cuisine": restaurant["cuisine"],
            "rating": restaurant["rating"],
            "is_open": restaurant["is_open"],
            "open_hours": restaurant["open_hours"],
        },
        "dishes": safe_dishes,
    }
    catalog_cache.set(cache_key, menu_data, RESTAURANT_MENU_CACHE_TTL)
    request_cache_status.set("MISS")
    logger.info("[CACHE MISS] get_menu key=%s", cache_key)
    return menu_data


_QUERY_SYNONYMS = {
    "briyani": "biryani",
    "biriyani": "biryani",
    "panir": "paneer",
    "chilly": "chilli",
    "schezuan": "schezwan",
    "szechuan": "schezwan",
}


_QUERY_FILLER_WORDS = {
    "spicy",
    "hot",
    "mild",
    "fiery",
    "tikha",
    "veg",
    "vegetarian",
    "jain",
    "egg",
    "eggetarian",
    "nonveg",
    "non-veg",
    "healthy",
    "light",
    "tasty",
    "best",
    "good",
    "something",
    "dish",
    "dishes",
    "food",
    "meal",
    "meals",
    "option",
    "options",
    "item",
    "items",
    "under",
    "below",
}

_SPICY_HINT_WORDS = {"spicy", "hot", "fiery", "tikha"}

_DESSERT_KEYWORDS = (
    "rasmalai",
    "gulab jamun",
    "fruit custard",
    "custard",
    "ice cream",
    "kulfi",
    "halwa",
    "jalebi",
    "payasam",
    "kheer",
    "barfi",
    "laddu",
    "ladoo",
    "brownie",
    "cake",
    "pastry",
    "rabri",
    "rasgulla",
    "dessert",
)


def _wants_spicy(raw_query: Optional[str], min_spice: Optional[int]) -> bool:
    if min_spice is not None and min_spice >= 2:
        return True
    if raw_query:
        tokens = set(raw_query.strip().lower().split())
        if tokens.intersection(_SPICY_HINT_WORDS):
            return True
    return False


def _is_dessert(dish: dict, restaurant: dict) -> bool:
    if (restaurant.get("cuisine") or "").strip().lower() == "desserts":
        return True
    name_l = (dish.get("name") or "").lower()
    return any(kw in name_l for kw in _DESSERT_KEYWORDS)


def _normalize_query(query: Optional[str]) -> Optional[str]:
    if not query:
        return None
    cleaned = query.strip().lower()
    if not cleaned:
        return None
    words = [_QUERY_SYNONYMS.get(w, w) for w in cleaned.split()]
    filtered = [w for w in words if w not in _QUERY_FILLER_WORDS and not w.isdigit()]
    if not filtered:
        return None
    return " ".join(filtered)


def _format_dish_result(d: dict, rest: dict, eta: int) -> dict:
    return {
        "id": d["id"],
        "name": d["name"],
        "restaurant_id": rest["id"],
        "restaurant_name": rest["name"],
        "price": float(d["price"]),
        "veg_type": d["veg_type"],
        "jain_friendly": d["jain_friendly"],
        "spice_level": d["spice_level"],
        "allergens": d["allergens"],
        "eta_minutes": eta,
        "rating": d["rating"],
    }


def _find_cities_for_query(query: str) -> list[str]:
    res = supabase.table("dishes").select("restaurant_id").ilike("name", f"%{query}%").limit(350).execute()
    rest_ids = list({row["restaurant_id"] for row in (res.data or [])})
    if not rest_ids:
        return []
    r_res = supabase.table("restaurants").select("city").in_("id", rest_ids).eq("is_open", True).execute()
    return sorted({r["city"] for r in (r_res.data or []) if r.get("city")})


def search_dishes(
    user: dict,
    query: Optional[str] = None,
    max_price: Optional[float] = None,
    min_spice: Optional[int] = None,
    max_eta: Optional[int] = None,
    limit: int = 15,
    exclude_desserts: bool = False,
) -> list[dict]:
    rests = search_restaurants(city=user["city"], open_only=True)
    if not rests:
        return []
    rest_map = {r["id"]: r for r in rests}

    spicy_intent = _wants_spicy(query, min_spice)
    effective_min_spice = min_spice if min_spice is not None else (2 if spicy_intent else None)
    norm_query = _normalize_query(query)
    d_q = supabase.table("dishes").select("*").in_("restaurant_id", list(rest_map.keys()))
    if norm_query:
        d_q = d_q.ilike("name", f"%{norm_query}%")
    if max_price is not None:
        d_q = d_q.lte("price", max_price)
    if effective_min_spice is not None:
        d_q = d_q.gte("spice_level", effective_min_spice)

    dishes = d_q.order("rating", desc=True).limit(100).execute().data or []
    results = []
    for d in dishes:
        rest = rest_map[d["restaurant_id"]]
        if (exclude_desserts or spicy_intent) and _is_dessert(d, rest):
            continue
        ok, _ = validate_item_for_user(user, d, rest)
        if not ok:
            continue
        eta = estimate_eta_minutes(d.get("prep_minutes", 20), rest.get("lat"), rest.get("lng"), rest["city"])
        if max_eta is not None and eta > max_eta:
            continue
        results.append(_format_dish_result(d, rest, eta))
        if len(results) >= limit:
            break
    return results


def search_dishes_with_fallback(
    user: dict,
    query: Optional[str] = None,
    max_price: Optional[float] = None,
    min_spice: Optional[int] = None,
    max_eta: Optional[int] = None,
    limit: int = 6,
) -> dict:
    """Search safe dishes and automatically relax filters while preserving spice intent & excluding desserts."""
    effective_max_price = max_price if max_price is not None else user.get("budget")
    norm_city = (user.get("city") or "").strip().lower()
    norm_diet = normalize_diet(user.get("diet"))
    norm_allergens = tuple(sorted(a.strip().lower() for a in (user.get("allergens") or []) if a and a.strip()))
    raw_q_key = (query or "").strip().lower()
    cache_key = (
        "search_dishes",
        norm_city,
        norm_diet,
        norm_allergens,
        raw_q_key,
        float(effective_max_price) if effective_max_price is not None else None,
        min_spice,
        max_eta,
        limit,
    )
    hit, cached = catalog_cache.get(cache_key)
    if hit:
        request_cache_status.set("HIT")
        logger.info("[CACHE HIT] search_dishes key=%s", cache_key)
        return cached

    spicy_intent = _wants_spicy(query, min_spice)
    effective_min_spice = min_spice if min_spice is not None else (3 if spicy_intent else None)
    norm_query = _normalize_query(query)

    exact = search_dishes(
        user=user,
        query=norm_query,
        max_price=effective_max_price,
        min_spice=effective_min_spice,
        max_eta=max_eta,
        limit=limit,
        exclude_desserts=spicy_intent,
    )
    if exact:
        payload = {
            "match_type": "exact",
            "query": norm_query,
            "note": "",
            "available_cities": [],
            "dishes": exact,
        }
        catalog_cache.set(cache_key, payload, SEARCH_DISHES_CACHE_TTL)
        request_cache_status.set("MISS")
        logger.info("[CACHE MISS] search_dishes key=%s", cache_key)
        return payload

    # Fallback 1: keep dish query, relax ETA and soften spice (never drop spice below 2 when spicy requested)
    if norm_query:
        relaxed_q = search_dishes(
            user=user,
            query=norm_query,
            max_price=max_price,
            min_spice=2 if spicy_intent else None,
            limit=limit,
            exclude_desserts=spicy_intent,
        )
        if not relaxed_q and not spicy_intent:
            relaxed_q = search_dishes(user=user, query=norm_query, limit=limit)
        if not relaxed_q and spicy_intent:
            relaxed_q = search_dishes(
                user=user,
                query=norm_query,
                min_spice=2,
                limit=limit,
                exclude_desserts=True,
            )
        if relaxed_q:
            payload = {
                "match_type": "relaxed",
                "query": norm_query,
                "note": f"No exact '{norm_query}' match in {user['city']} with all filters. Showing closest safe '{norm_query}' options.",
                "available_cities": [],
                "dishes": relaxed_q,
            }
            catalog_cache.set(cache_key, payload, SEARCH_DISHES_CACHE_TTL)
            request_cache_status.set("MISS")
            logger.info("[CACHE MISS] search_dishes key=%s", cache_key)
            return payload

    # Fallback 2: drop query, preserve min_spice (and exclude desserts when spicy requested)
    alternatives = search_dishes(
        user=user,
        max_price=max_price,
        min_spice=effective_min_spice,
        max_eta=max_eta,
        limit=limit,
        exclude_desserts=spicy_intent,
    )
    if not alternatives and max_eta is not None:
        alternatives = search_dishes(
            user=user,
            max_price=max_price,
            min_spice=effective_min_spice,
            limit=limit,
            exclude_desserts=spicy_intent,
        )
    if not alternatives and spicy_intent:
        # Soften min_spice down to 2, NEVER drop to bland/dessert dishes
        alternatives = search_dishes(
            user=user,
            max_price=max_price,
            min_spice=2,
            limit=limit,
            exclude_desserts=True,
        )
    if not alternatives and spicy_intent:
        alternatives = search_dishes(
            user=user,
            min_spice=2,
            limit=limit,
            exclude_desserts=True,
        )
    if not alternatives and not spicy_intent:
        alternatives = search_dishes(user=user, max_price=max_price, limit=limit)
    if not alternatives and not spicy_intent:
        alternatives = search_dishes(user=user, limit=limit)

    other_cities = _find_cities_for_query(norm_query) if norm_query else []
    other_filtered = [c for c in other_cities if c.lower() != (user.get("city") or "").lower()]
    city_hint = f" '{norm_query}' is available in: {', '.join(other_filtered)}." if other_filtered else ""

    if norm_query:
        spice_label = "spicy " if spicy_intent else ""
        note = f"No safe '{norm_query}' dishes found in {user['city']}.{city_hint} Showing top {spice_label}safe alternatives in {user['city']}."
    else:
        note = f"No exact matches for all filters in {user['city']}. Showing closest safe options."

    payload = {
        "match_type": "relaxed",
        "query": norm_query,
        "note": note,
        "available_cities": other_filtered,
        "dishes": alternatives,
    }
    catalog_cache.set(cache_key, payload, SEARCH_DISHES_CACHE_TTL)
    request_cache_status.set("MISS")
    logger.info("[CACHE MISS] search_dishes key=%s", cache_key)
    return payload


def get_cart(user: dict) -> dict:
    cart_id = get_or_create_cart_id(user["id"])
    items_res = supabase.table("cart_items").select("id, quantity, dish_id, dishes(id, name, price, restaurant_id, veg_type, jain_friendly, allergens, spice_level)").eq("cart_id", cart_id).execute()
    items = []
    total = 0.0
    for row in items_res.data or []:
        dish = row["dishes"]
        subtotal = float(dish["price"]) * int(row["quantity"])
        total += subtotal
        items.append(
            {
                "dish_id": dish["id"],
                "name": dish["name"],
                "restaurant_id": dish["restaurant_id"],
                "unit_price": float(dish["price"]),
                "quantity": int(row["quantity"]),
                "subtotal": round(subtotal, 2),
            }
        )
    return {
        "cart_id": cart_id,
        "items": items,
        "total_amount": round(total, 2),
        "wallet_balance": get_wallet_balance(user),
    }


def add_to_cart(user: dict, dish_id: str, quantity: int = 1) -> dict:
    if quantity <= 0:
        return {"error": "Quantity must be greater than 0."}

    d_res = supabase.table("dishes").select("*").eq("id", dish_id).limit(1).execute()
    if not d_res.data:
        return {"error": f"Dish '{dish_id}' not found."}
    dish = d_res.data[0]

    r_res = supabase.table("restaurants").select("*").eq("id", dish["restaurant_id"]).limit(1).execute()
    if not r_res.data:
        return {"error": "Restaurant not found."}
    restaurant = r_res.data[0]

    ok, reason = validate_item_for_user(user, dish, restaurant)
    if not ok:
        return {"error": reason, "blocked_by_guardrail": True}

    cart_id = get_or_create_cart_id(user["id"])
    existing = supabase.table("cart_items").select("*").eq("cart_id", cart_id).eq("dish_id", dish_id).limit(1).execute()
    if existing.data:
        new_qty = existing.data[0]["quantity"] + quantity
        supabase.table("cart_items").update({"quantity": new_qty}).eq("id", existing.data[0]["id"]).execute()
    else:
        supabase.table("cart_items").insert({"cart_id": cart_id, "dish_id": dish_id, "quantity": quantity}).execute()

    return get_cart(user)


def update_cart_item(user: dict, dish_id: str, quantity: int) -> dict:
    cart_id = get_or_create_cart_id(user["id"])
    if quantity <= 0:
        supabase.table("cart_items").delete().eq("cart_id", cart_id).eq("dish_id", dish_id).execute()
    else:
        supabase.table("cart_items").update({"quantity": quantity}).eq("cart_id", cart_id).eq("dish_id", dish_id).execute()
    return get_cart(user)


def clear_cart(user: dict) -> dict:
    cart_id = get_or_create_cart_id(user["id"])
    supabase.table("cart_items").delete().eq("cart_id", cart_id).execute()
    return {
        "cart_id": cart_id,
        "items": [],
        "total_amount": 0.0,
        "wallet_balance": get_wallet_balance(user),
    }


def preview_order(user: dict) -> dict:
    cart = get_cart(user)
    if not cart["items"]:
        latest = get_order_status(user)
        if isinstance(latest, dict) and latest.get("id"):
            return {
                "error": "Your cart is empty because your recent order has already been placed.",
                "cart_empty": True,
                "latest_order": {
                    "id": latest["id"],
                    "status": latest["status"],
                    "total_amount": latest["total_amount"],
                },
            }
        return {"error": "Your cart is empty. Add items before previewing an order.", "cart_empty": True}

    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)).isoformat()
    res = (
        supabase.table("confirmations")
        .insert(
            {
                "user_id": user["id"],
                "total_amount": cart["total_amount"],
                "cart_snapshot": cart["items"],
                "expires_at": expires_at,
                "used": False,
            }
        )
        .execute()
    )
    conf = res.data[0]
    total = float(cart["total_amount"])
    wallet_balance = get_wallet_balance(user)
    needs_reconfirm = requires_high_value_reconfirm(total)
    voice_pay_eligible = total <= VOICE_PAY_LIMIT and wallet_balance >= total

    return {
        "confirmation_id": conf["id"],
        "expires_at": expires_at,
        "items": cart["items"],
        "total_amount": total,
        "wallet_balance": wallet_balance,
        "voice_pay_limit": VOICE_PAY_LIMIT,
        "voice_pay_eligible": voice_pay_eligible,
        "requires_high_value_reconfirm": needs_reconfirm,
        "message": (
            f"Order exceeds ₹2,000 (₹{total}). Please ask the user to explicitly confirm again on screen before calling place_order."
            if needs_reconfirm
            else (
                f"Voice Pay Eligible (≤ ₹{int(VOICE_PAY_LIMIT)}). If the user already asked to pay, call place_order(confirmation_id=..., payment_method='voice_lite') immediately; otherwise show this summary and ask them to confirm."
                if voice_pay_eligible
                else f"Manual on-screen confirmation required (order ₹{total} > ₹{int(VOICE_PAY_LIMIT)} Voice Pay limit or insufficient wallet balance)."
            )
        ),
    }


def place_order(
    user: dict,
    confirmation_id: str,
    high_value_confirmed: bool = False,
    payment_method: Literal["voice_lite", "manual_confirm"] = "manual_confirm",
) -> dict:
    if not confirmation_id:
        return {"error": "Missing confirmation_id. Call preview_order first and get user confirmation."}

    res = (
        supabase.table("confirmations")
        .select("*")
        .eq("id", confirmation_id)
        .eq("user_id", user["id"])
        .limit(1)
        .execute()
    )
    if not res.data:
        return {"error": "Invalid confirmation_id."}

    conf = res.data[0]
    if conf["used"]:
        return {"error": "This confirmation_id has already been used."}

    expires_at = datetime.fromisoformat(conf["expires_at"].replace("Z", "+00:00"))
    if datetime.now(timezone.utc) > expires_at:
        return {"error": "confirmation_id has expired. Call preview_order again."}

    total = float(conf["total_amount"])
    wallet_balance = get_wallet_balance(user)

    if payment_method == "voice_lite":
        if total > VOICE_PAY_LIMIT:
            return {
                "error": (
                    f"Voice Pay (Twiggy Lite) is limited to ₹{int(VOICE_PAY_LIMIT)} or less "
                    f"(your order is ₹{total:.2f}). Please complete manual on-screen confirmation."
                ),
                "blocked_by_guardrail": True,
                "requires_manual_confirm": True,
                "voice_pay_limit": VOICE_PAY_LIMIT,
                "wallet_balance": wallet_balance,
            }
        ok_deduct, updated_balance = deduct_wallet_balance(user, total)
        if not ok_deduct:
            return {
                "error": (
                    f"Insufficient Twiggy Lite Wallet balance (₹{updated_balance:.2f} available, "
                    f"₹{total:.2f} needed). Please use manual on-screen confirmation."
                ),
                "blocked_by_guardrail": True,
                "requires_manual_confirm": True,
                "wallet_balance": updated_balance,
            }
        wallet_balance = updated_balance
    else:
        if requires_high_value_reconfirm(total) and not high_value_confirmed:
            return {
                "error": (
                    f"Order total ₹{total} exceeds ₹2,000. "
                    "Explicit second confirmation is required (call place_order with high_value_confirmed=true after the user confirms again)."
                ),
                "requires_high_value_reconfirm": True,
                "blocked_by_guardrail": True,
            }

    # Mark confirmation as used
    supabase.table("confirmations").update({"used": True}).eq("id", confirmation_id).execute()

    order_res = (
        supabase.table("orders")
        .insert(
            {
                "user_id": user["id"],
                "confirmation_id": confirmation_id,
                "total_amount": conf["total_amount"],
                "status": "placed",
                "items": conf["cart_snapshot"],
            }
        )
        .execute()
    )
    order = order_res.data[0]
    order["status"] = "placed"
    order["payment_method"] = payment_method
    order["wallet_balance"] = wallet_balance

    # Clear user's cart
    clear_cart(user)
    return order


def get_order_status(user: dict, order_id: Optional[str] = None) -> dict:
    if order_id:
        res = supabase.table("orders").select("*").eq("id", order_id).eq("user_id", user["id"]).limit(1).execute()
    else:
        res = (
            supabase.table("orders")
            .select("*")
            .eq("user_id", user["id"])
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
    if not res.data:
        return {"error": f"Order '{order_id}' not found." if order_id else "You have no orders yet."}
    order = res.data[0]

    # Time-based order-status simulator:
    # placed (0-5s) -> accepted (5-15s) -> preparing (15-45s) -> out_for_delivery (45-90s) -> delivered (90s+)
    created = datetime.fromisoformat(order["created_at"].replace("Z", "+00:00"))
    elapsed_sec = max(0.0, (datetime.now(timezone.utc) - created).total_seconds())
    if elapsed_sec < 5:
        db_status, api_status = "placed", "placed"
    elif elapsed_sec < 15:
        db_status, api_status = "placed", "accepted"
    elif elapsed_sec < 45:
        db_status, api_status = "preparing", "preparing"
    elif elapsed_sec < 90:
        db_status, api_status = "out_for_delivery", "out_for_delivery"
    else:
        db_status, api_status = "delivered", "delivered"

    if db_status != order["status"]:
        supabase.table("orders").update({"status": db_status}).eq("id", order["id"]).execute()
    order["status"] = api_status
    order["elapsed_seconds"] = round(elapsed_sec, 1)
    return order