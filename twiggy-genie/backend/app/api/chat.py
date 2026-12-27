import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from groq import APIError, AuthenticationError
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import BaseModel

from app.agent.graph import build_agent_for_user
from app.core.auth import get_current_user
from app.core.cache import request_cache_status
from app.core.config import settings
from app.core.db import supabase
from app.services import commerce_service as svc
from app.services.guardrails import normalize_diet

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["chat"])

_PLACEHOLDER_GROQ_KEYS = {"", "your_groq_api_key", "changeme"}


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatFilters(BaseModel):
    city: Optional[str] = None
    diet: Optional[str] = None
    allergens: Optional[list[str]] = None
    budget: Optional[float] = None


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    filters: Optional[ChatFilters] = None


def _stringify_content(content: object) -> str:
    if isinstance(content, str):
        return content
    return str(content)


def _extract_dishes_and_match_info(tool_name: str, raw_content: str) -> tuple[list[dict], dict | None]:
    if tool_name not in {"search_dishes", "get_menu"}:
        return [], None
    try:
        parsed = json.loads(raw_content)
    except (ValueError, TypeError):
        return [], None

    if isinstance(parsed, dict) and isinstance(parsed.get("dishes"), list):
        match_info = None
        if tool_name == "search_dishes" and "match_type" in parsed:
            match_info = {
                "match_type": parsed.get("match_type"),
                "query": parsed.get("query"),
                "note": parsed.get("note", ""),
                "available_cities": parsed.get("available_cities", []),
            }
        # Normalize get_menu restaurant name onto dishes if missing
        rest_name = parsed.get("restaurant", {}).get("name") if isinstance(parsed.get("restaurant"), dict) else None
        items = []
        for d in parsed["dishes"]:
            if isinstance(d, dict) and d.get("id") and d.get("name"):
                if rest_name and not d.get("restaurant_name"):
                    d = {**d, "restaurant_name": rest_name}
                items.append(d)
        return items, match_info

    if isinstance(parsed, list):
        return [d for d in parsed if isinstance(d, dict) and d.get("id") and d.get("name")], None
    return [], None


@router.post("/chat")
def chat(payload: ChatRequest, response: Response, user: dict = Depends(get_current_user)):
    api_key = (settings.GROQ_API_KEY or "").strip()
    if api_key.lower() in _PLACEHOLDER_GROQ_KEYS:
        raise HTTPException(
            status_code=503,
            detail="GROQ_API_KEY is not configured in backend/.env. Set a valid Groq API key and restart the server.",
        )

    cache_reset = request_cache_status.set("")
    try:
        effective_user = dict(user)
        if payload.filters is not None:
            updates = {}
            if payload.filters.city and payload.filters.city.strip():
                updates["city"] = payload.filters.city.strip()
            if payload.filters.diet and payload.filters.diet.strip():
                updates["diet"] = normalize_diet(payload.filters.diet)
            if payload.filters.allergens is not None:
                updates["allergens"] = [a.strip().lower() for a in payload.filters.allergens if a and a.strip()]
            if payload.filters.budget is not None and payload.filters.budget > 0:
                updates["budget"] = float(payload.filters.budget)
            if updates:
                effective_user.update(updates)
                supabase.table("users").update(updates).eq("id", user["id"]).execute()

        agent = build_agent_for_user(effective_user, token=effective_user.get("token"))

        lc_messages = []
        for m in payload.messages:
            if m.role == "user":
                lc_messages.append(HumanMessage(content=m.content))
            else:
                lc_messages.append(AIMessage(content=m.content))

        result = agent.invoke({"messages": lc_messages}, config={"recursion_limit": 16})

        tool_trace = []
        trace_by_call_id = {}
        final_reply = ""
        extracted_dishes = []
        seen_dish_ids = set()
        match_info = None
        order_preview = None
        placed_order = None

        for msg in result["messages"]:
            if isinstance(msg, AIMessage) and msg.tool_calls:
                for tc in msg.tool_calls:
                    item = {"tool": tc["name"], "args": tc["args"], "result": None}
                    tool_trace.append(item)
                    if tc.get("id"):
                        trace_by_call_id[tc["id"]] = item
            elif isinstance(msg, ToolMessage):
                raw_text = _stringify_content(msg.content)
                result_text = raw_text[:500]
                target = trace_by_call_id.get(getattr(msg, "tool_call_id", None))
                if target is None:
                    for item in reversed(tool_trace):
                        if item["result"] is None:
                            target = item
                            break
                if target is not None and target["result"] is None:
                    target["result"] = result_text
                    found_dishes, info = _extract_dishes_and_match_info(target["tool"], raw_text)
                    if info is not None:
                        match_info = info
                    for d in found_dishes:
                        if d["id"] not in seen_dish_ids:
                            seen_dish_ids.add(d["id"])
                            extracted_dishes.append(d)
                    if target["tool"] == "preview_order":
                        try:
                            parsed_prev = json.loads(raw_text)
                            if isinstance(parsed_prev, dict) and parsed_prev.get("confirmation_id"):
                                order_preview = parsed_prev
                        except (ValueError, TypeError):
                            pass
                    elif target["tool"] in {"place_order", "get_order_status"}:
                        try:
                            parsed_ord = json.loads(raw_text)
                            if isinstance(parsed_ord, dict) and parsed_ord.get("id") and parsed_ord.get("status"):
                                placed_order = parsed_ord
                        except (ValueError, TypeError):
                            pass
            elif isinstance(msg, AIMessage) and msg.content:
                final_reply = _stringify_content(msg.content)

        cache_status = request_cache_status.get()
        if cache_status:
            response.headers["X-Cache"] = cache_status

        return {
            "reply": final_reply,
            "tool_trace": tool_trace,
            "dishes": extracted_dishes[:6],
            "match_info": match_info,
            "order_preview": order_preview,
            "placed_order": placed_order,
            "cart": svc.get_cart(user=effective_user),
        }
    except AuthenticationError as exc:
        logger.exception("Groq authentication failed in /api/chat")
        raise HTTPException(
            status_code=502,
            detail=f"Groq authentication failed (check GROQ_API_KEY in backend/.env): {exc}",
        ) from exc
    except APIError as exc:
        logger.exception("Groq API error in /api/chat")
        raise HTTPException(
            status_code=502,
            detail=f"Groq API error ({type(exc).__name__}): {exc}",
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unhandled error in /api/chat")
        raise HTTPException(
            status_code=500,
            detail=f"{type(exc).__name__}: {exc}",
        ) from exc
    finally:
        request_cache_status.reset(cache_reset)