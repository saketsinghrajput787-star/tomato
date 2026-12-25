from fastapi import Header, HTTPException
from app.core.db import supabase


def get_user_by_token(token: str) -> dict:
    if not token:
        raise HTTPException(status_code=401, detail="Missing authentication token.")
    res = supabase.table("users").select("*").eq("token", token).limit(1).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="Invalid authentication token.")
    return res.data[0]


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