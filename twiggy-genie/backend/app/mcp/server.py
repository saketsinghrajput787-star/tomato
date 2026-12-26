from contextvars import ContextVar
from typing import Literal, Optional
from mcp.server.fastmcp import FastMCP

from app.core.auth import get_user_by_token
from app.services import commerce_service as svc

mcp = FastMCP("Twiggy Genie MCP Server", stateless_http=True)

# Populated by HTTP middleware in app/main.py from `Authorization: Bearer <token>` on /mcp requests
current_bearer_token: ContextVar[str] = ContextVar("current_bearer_token", default="")


def _auth(token: Optional[str] = None) -> dict:
    resolved = (token or current_bearer_token.get() or "").strip()
    return get_user_by_token(resolved)


@mcp.tool()
def search_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    token: Optional[str] = None,
) -> list[dict]:
    """Search open restaurants in a city (defaults to user's city), optionally filtered by cuisine."""
    user = _auth(token)
    return svc.search_restaurants(city=city or user["city"], cuisine=cuisine, open_only=True)[:8]


@mcp.tool()
def get_menu(
    restaurant_id: str,
    max_price: Optional[float] = None,
    min_spice: Optional[int] = None,
    token: Optional[str] = None,
) -> dict:
    """Get safe menu items for a restaurant filtered by the user's diet and allergens."""
    user = _auth(token)
    menu = svc.get_menu(restaurant_id=restaurant_id, user=user, max_price=max_price, min_spice=min_spice)
    if isinstance(menu.get("dishes"), list):
        menu["dishes"] = menu["dishes"][:12]
    return menu


@mcp.tool()
def search_dishes(
    query: Optional[str] = None,
    max_price: Optional[float] = None,
    min_spice: Optional[int] = None,
    max_eta: Optional[int] = None,
    token: Optional[str] = None,
) -> dict:
    """Search safe dishes in the user's city matching price, spice level (1-5), and max delivery ETA, with automatic relaxed fallback and city hints."""
    user = _auth(token)
    return svc.search_dishes_with_fallback(
        user=user,
        query=query,
        max_price=max_price,
        min_spice=min_spice,
        max_eta=max_eta,
        limit=6,
    )


@mcp.tool()
def get_cart(token: Optional[str] = None) -> dict:
    """Retrieve the user's current shopping cart."""
    user = _auth(token)
    return svc.get_cart(user=user)


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1, token: Optional[str] = None) -> dict:
    """Add a dish to the cart. Blocked in code if it violates diet, allergens, or restaurant is closed."""
    user = _auth(token)
    return svc.add_to_cart(user=user, dish_id=dish_id, quantity=quantity)


@mcp.tool()
def update_cart_item(dish_id: str, quantity: int, token: Optional[str] = None) -> dict:
    """Update quantity of a dish in the cart (set quantity to 0 to remove)."""
    user = _auth(token)
    return svc.update_cart_item(user=user, dish_id=dish_id, quantity=quantity)


@mcp.tool()
def clear_cart(token: Optional[str] = None) -> dict:
    """Remove all items from the user's cart."""
    user = _auth(token)
    return svc.clear_cart(user=user)


@mcp.tool()
def preview_order(token: Optional[str] = None) -> dict:
    """Preview the current cart and generate a short-lived confirmation_id required to place the order."""
    user = _auth(token)
    return svc.preview_order(user=user)


@mcp.tool()
def place_order(
    confirmation_id: str,
    high_value_confirmed: bool = False,
    payment_method: Literal["voice_lite", "manual_confirm"] = "manual_confirm",
    token: Optional[str] = None,
) -> dict:
    """Place an order using a valid, unexpired confirmation_id from preview_order. Use payment_method='voice_lite' only when voice_pay_eligible is True (total <= ₹1,000 and sufficient wallet balance)."""
    user = _auth(token)
    return svc.place_order(
        user=user,
        confirmation_id=confirmation_id,
        high_value_confirmed=high_value_confirmed,
        payment_method=payment_method,
    )


@mcp.tool()
def get_order_status(order_id: Optional[str] = None, token: Optional[str] = None) -> dict:
    """Check the live simulated delivery status of an order (defaults to the user's most recent order if order_id is omitted)."""
    user = _auth(token)
    return svc.get_order_status(user=user, order_id=order_id)
