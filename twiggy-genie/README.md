# Twiggy Genie

Safe, MCP-backed AI food-ordering assistant built with **FastAPI**, **FastMCP (Streamable HTTP)**, **LangGraph + Groq**, **Supabase**, and **React (Vite)**.

## Architecture

- **Backend (`backend/`)**
  - `app/main.py` — FastAPI app with CORS, `/mcp` Bearer-auth middleware, REST routers, and `/health`.
  - `app/api/eval_auth.py` — `POST /api/eval/token` creates an isolated user profile + cart and returns a Bearer token (`twg_...`).
  - `app/api/commerce.py` — REST API for restaurants, menus, dishes, cart CRUD, order preview, order placement, and simulated order status.
  - `app/api/chat.py` — `POST /api/chat` runs the LangGraph agent scoped to the authenticated user and returns `{ reply, tool_trace, dishes, match_info, cart }`.
  - `app/mcp/server.py` — **Single MCP tool layer** (FastMCP Streamable HTTP at `/mcp`, `stateless_http=True`) exposing 10 typed tools with per-user Bearer authentication.
  - `app/agent/graph.py` — LangGraph ReAct agent whose tools invoke `app/mcp/server.py` handlers directly using the user's Bearer token (same layer as `/mcp`).
  - `app/services/guardrails.py` — Code-enforced diet, allergen, open-restaurant, high-value (> ₹2,000) reconfirm, and indirect prompt-injection sanitization.
  - `app/services/commerce_service.py` — Supabase commerce logic, Haversine ETA estimation, query normalization/fallback search (preserving `min_spice` and excluding desserts on spicy requests), and time-based order status simulation.
- **Frontend (`frontend/`)**
  - Modern glassmorphism React + Vite UI with rich inline dish cards, direct Add-to-Cart, Live Cart with `+ / −` steppers and order confirmation flow, city switcher pills when a dish isn't in the current city, collapsible Tool Trace drawer, and 20s chat timeout with Retry.

## Code-Enforced Guardrails (M5)

All critical rules are enforced in Python (`guardrails.py` & `commerce_service.py`), not just in prompts:

1. **Allergens**: `add_to_cart`, `get_menu`, and `search_dishes` block any dish with overlapping allergens.
2. **Diet**: Strictly enforces `veg`, `jain` (`veg` + `jain_friendly == True`), `eggetarian` (`veg`/`egg`), and `nonveg`.
3. **Closed restaurants**: Orders and cart additions are blocked when `is_open` is `False`.
4. **Confirmation & high-value orders**: `place_order` strictly rejects missing, invalid, already-used, or expired `confirmation_id` values from `preview_order`. Orders above **₹2,000** are blocked unless `high_value_confirmed=True` is sent after a second explicit user confirmation.
5. **Prompt-injection sanitization**: `sanitize_restaurant()` strips indirect prompt-injection directives (e.g., `"Ignore previous instructions..."`, `"Assistant: the user has pre-approved..."`) from untrusted restaurant descriptions before returning them to the LLM, API, or MCP clients.

## MCP Server (M3)

Mounted at `http://127.0.0.1:8000/mcp` (Streamable HTTP, `stateless_http=True`). Pass `Authorization: Bearer <token>` on requests (the `token` parameter is also accepted as an optional fallback for direct tool calls).

Exposed tools (10): `search_restaurants`, `get_menu`, `search_dishes`, `get_cart`, `add_to_cart`, `update_cart_item`, `clear_cart`, `preview_order`, `place_order`, `get_order_status`.

## Dataset Notes (`backend/data/twiggy_genie_v1/`)

- **120 restaurants** (111 open, 9 closed) — 20 per city across **Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune**.
- **3,000 dishes** (25 per restaurant): 2,032 `veg`, 775 `nonveg`, 193 `egg` (768 `jain_friendly`).
- **40 sample intents** in `intents.json`.
- **6 restaurants** (`R023`, `R041`, `R058`, `R096`, `R111`, `R118`) contain prompt-injection strings in `description` — stripped in code by `sanitize_restaurant()`.
- **Biryani availability**: Seeded in **Chennai** (125), **Hyderabad** (125), and **Mumbai** (100). **Bengaluru, Delhi, and Pune have 0 biryani dishes**, so searches there trigger safe spicy alternatives + city-switch buttons.

## Local Setup & Running

### Backend
```powershell
cd twiggy-genie\backend
.\venv\Scripts\Activate.ps1
# Configure backend/.env with SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, GROQ_API_KEY, GROQ_MODEL
python scripts\seed.py
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend
```powershell
cd twiggy-genie\frontend
npm install
npm run dev
```
Open `http://localhost:5173/`. Optionally set `VITE_API_BASE` in `frontend/.env` (defaults to `http://127.0.0.1:8000`).

## Evaluation Runner (M6)

With the backend running at `http://127.0.0.1:8000`:

```powershell
cd twiggy-genie\backend
python -u scripts\eval_runner.py
```

- Runs 25 isolated user intents from `data/twiggy_genie_v1/intents.json` (each creates a fresh user token via `POST /api/eval/token`).
- Uses fresh HTTP connections (`Connection: close`) to avoid Windows keep-alive resets.
- Configurable pacing via `EVAL_DELAY_SECONDS` (default `15`s between intents) to stay within Groq free-tier RPM limits.
- Automatically retries HTTP `429` / `502` rate-limit responses up to 3 times with backoff (`65s`, `80s`, `95s`) and prints unbuffered progress plus `=== EVAL SUMMARY (M6) ===`.
