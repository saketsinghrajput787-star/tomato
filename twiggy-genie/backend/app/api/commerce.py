from typing import Literal, Optional
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from app.core.auth import get_current_user
from app.core.cache import request_cache_status
from app.services import commerce_service as svc

router = APIRouter(prefix="/api", tags=["commerce"])


class AddCartRequest(BaseModel):
    dish_id: str
    quantity: int = 1


class UpdateCartRequest(BaseModel):
    quantity: int


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False
    payment_method: Literal["voice_lite", "manual_confirm"] = "manual_confirm"


@router.get("/restaurants")
def list_restaurants(response: Response, city: Optional[str] = None, cuisine: Optional[str] = None, user: dict = Depends(get_current_user)):
    reset = request_cache_status.set("")
    try:
        data = svc.search_restaurants(city=city or user["city"], cuisine=cuisine, open_only=True)
        status = request_cache_status.get()
        if status:
            response.headers["X-Cache"] = status
        return data
    finally:
        request_cache_status.reset(reset)


@router.get("/restaurants/{restaurant_id}/menu")
def restaurant_menu(response: Response, restaurant_id: str, max_price: Optional[float] = None, min_spice: Optional[int] = None, user: dict = Depends(get_current_user)):
    reset = request_cache_status.set("")
    try:
        data = svc.get_menu(restaurant_id=restaurant_id, user=user, max_price=max_price, min_spice=min_spice)
        status = request_cache_status.get()
        if status:
            response.headers["X-Cache"] = status
        return data
    finally:
        request_cache_status.reset(reset)


@router.get("/dishes")
def find_dishes(response: Response, query: Optional[str] = None, max_price: Optional[float] = None, min_spice: Optional[int] = None, max_eta: Optional[int] = None, user: dict = Depends(get_current_user)):
    reset = request_cache_status.set("")
    try:
        res = svc.search_dishes_with_fallback(user=user, query=query, max_price=max_price, min_spice=min_spice, max_eta=max_eta, limit=15)
        status = request_cache_status.get()
        if status:
            response.headers["X-Cache"] = status
        return res.get("dishes", [])
    finally:
        request_cache_status.reset(reset)


@router.get("/cart")
def read_cart(user: dict = Depends(get_current_user)):
    return svc.get_cart(user=user)


@router.post("/cart/items")
def add_item(payload: AddCartRequest, user: dict = Depends(get_current_user)):
    return svc.add_to_cart(user=user, dish_id=payload.dish_id, quantity=payload.quantity)


@router.patch("/cart/items/{dish_id}")
def update_item(dish_id: str, payload: UpdateCartRequest, user: dict = Depends(get_current_user)):
    return svc.update_cart_item(user=user, dish_id=dish_id, quantity=payload.quantity)


@router.delete("/cart")
def empty_cart(user: dict = Depends(get_current_user)):
    return svc.clear_cart(user=user)


@router.post("/orders/preview")
def preview(user: dict = Depends(get_current_user)):
    return svc.preview_order(user=user)


@router.post("/orders")
def place(payload: PlaceOrderRequest, user: dict = Depends(get_current_user)):
    return svc.place_order(
        user=user,
        confirmation_id=payload.confirmation_id,
        high_value_confirmed=payload.high_value_confirmed,
        payment_method=payload.payment_method,
    )


@router.get("/orders/{order_id}")
def order_status(order_id: str, user: dict = Depends(get_current_user)):
    return svc.get_order_status(user=user, order_id=order_id)