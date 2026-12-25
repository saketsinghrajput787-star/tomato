import secrets
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.db import supabase

router = APIRouter(prefix="/api/eval", tags=["eval-auth"])


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: float = Field(gt=0)


class EvalTokenResponse(BaseModel):
    token: str


@router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(payload: EvalTokenRequest):
    token = f"twg_{secrets.token_urlsafe(24)}"

    user_res = (
        supabase.table("users")
        .insert(
            {
                "token": token,
                "diet": payload.diet,
                "allergens": [a.strip().lower() for a in payload.allergens if a.strip()],
                "city": payload.city,
                "budget": payload.budget,
            }
        )
        .execute()
    )

    if not user_res.data:
        raise HTTPException(status_code=500, detail="Failed to create eval user")

    user_id = user_res.data[0]["id"]

    # Create an isolated empty cart for this user
    supabase.table("carts").insert({"user_id": user_id}).execute()

    return EvalTokenResponse(token=token)