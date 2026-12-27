import logging
from fastapi import Header, HTTPException
from app.core.db import supabase

logger = logging.getLogger(__name__)


def _ensure_supabase_user_row(user_id: str) -> dict:
    """Look up or provision a users + carts row for a Supabase Auth user."""
    res = supabase.table("users").select("*").eq("id", user_id).limit(1).execute()
    if res.data:
        return res.data[0]

    created = (
        supabase.table("users")
        .insert(
            {
                "id": user_id,
                "token": f"supa_{user_id}",
                "diet": "veg",
                "allergens": [],
                "city": "Bengaluru",
                "budget": 400,
            }
        )
        .execute()
    )
    if not created.data:
        raise HTTPException(status_code=500, detail="Failed to provision authenticated user profile.")

    user_row = created.data[0]
    get_or_create_cart_id(user_row["id"])
    return user_row


def get_user_by_token(token: str) -> dict:
    if not token:
        raise HTTPException(status_code=401, detail="Missing authentication token.")

    # 1. Fast path for isolated eval / guest tokens (used by eval_runner.py)
    if token.startswith("twg_"):
        res = supabase.table("users").select("*").eq("token", token).limit(1).execute()
        if not res.data:
            raise HTTPException(status_code=401, detail="Invalid authentication token.")
        return res.data[0]

    # 2. Supabase Auth JWT validation
    try:
        auth_res = supabase.auth.get_user(token)
    except Exception as exc:
        logger.warning("Supabase JWT verification failed: %s", exc)
        raise HTTPException(status_code=401, detail="Invalid or expired session token.") from exc

    auth_user = getattr(auth_res, "user", None)
    if not auth_user or not getattr(auth_user, "id", None):
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")

    user_row = _ensure_supabase_user_row(str(auth_user.id))
    # Preserve the raw bearer JWT on the user dict so MCP tool calls use the same token
    return {**user_row, "token": token}


def get_current_user(authorization: str = Header(default="")) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authorization header must use Bearer token.")
    token = authorization.removeprefix("Bearer ").strip()
    return get_user_by_token(token)


def get_or_create_cart_id(user_id: str) -> str:
    res = supabase.table("carts").select("id").eq("user_id", user_id).limit(1).execute()
    if res.data:
        return res.data[0]["id"]
    created = supabase.table("carts").insert({"user_id": user_id}).execute()
    return created.data[0]["id"]
