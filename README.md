# 🍽️ Twiggy Genie

**Twiggy Genie** is a full-stack, safety-first **AI Food-Ordering Assistant** built with **FastAPI**, **FastMCP (Streamable HTTP)**, **LangGraph + Groq**, **Supabase**, and **React (Vite)**.

It combines a conversational ReAct agent, a single MCP tool layer with per-user Bearer authentication, code-enforced dietary/allergen/checkout guardrails, a live order-status simulator, and a zero-cost two-way browser voice ordering mode.

---

## ✨ Key Features

### 🤖 Conversational AI & Single MCP Tool Layer
- **LangGraph ReAct Agent (`backend/app/agent/graph.py`)**: Powered by Groq (`ChatGroq`) with compact JSON tool serialization, `ToolMessage` sanitization, and single-call search guidance to minimize token usage.
- **Streamable HTTP MCP Server (`backend/app/mcp/server.py`)**: Mounted at `/mcp` (`stateless_http=True`) exposing **10 typed tools** over a single shared tool layer used by both external MCP clients and the Genie agent:
  - `search_restaurants`, `get_menu`, `search_dishes`
  - `get_cart`, `add_to_cart`, `update_cart_item`, `clear_cart`
  - `preview_order`, `place_order`, `get_order_status`
- **Per-User Bearer Auth**: `POST /api/eval/token` provisions an isolated user profile + cart and returns a `twg_...` Bearer token validated on REST endpoints and `/mcp` middleware.

### 🛡️ Code-Enforced Safety Guardrails (`guardrails.py` & `commerce_service.py`)
All critical safety checks are enforced in Python code — never just in prompts:
- **Allergen Blocking**: `search_dishes`, `get_menu`, and `add_to_cart` strictly block any dish containing the user's allergens (e.g., `peanut`, `shellfish`, `dairy`, `tree_nut`).
- **Diet Enforcement**: Enforces `veg`, `jain` (`veg` + `jain_friendly == True`), `eggetarian` (`veg` / `egg`), and `nonveg`.
- **Open-Restaurant Check**: Blocks ordering or adding items from closed restaurants (`is_open: false`).
- **Confirmation & High-Value (> ₹2,000) Guardrail**:
  - `preview_order` generates a short-lived `confirmation_id` (`CONFIRMATION_TTL_SECONDS`).
  - `place_order` rejects missing, invalid, cross-user, expired, or already-used `confirmation_id` values.
  - Orders above **₹2,000** are blocked in code until `high_value_confirmed=True` is explicitly provided after a second user confirmation.
- **Prompt-Injection Sanitization**: `sanitize_restaurant()` strips indirect prompt-injection directives from untrusted restaurant descriptions before returning data to the LLM, REST API, or MCP clients.

### 🔍 Smart Dish Search & Fallback
- **Typo & Descriptor Normalization**: Normalizes typos (e.g., `briyani` → `biryani`) and strips filler words (`"spicy"`, `"veg"`, `"dishes"`) so descriptive queries filter by `min_spice` and `max_price` instead of literal name matching.
- **Spicy-Intent Protection**: Preserves `min_spice` across fallbacks and excludes desserts (`Rasmalai`, `Gulab Jamun`, `Fruit Custard`, etc.) when spicy food is requested.
- **Cross-City Hints**: Automatically detects when a dish (like biryani) exists in other cities and surfaces one-click city-switch pills in the UI.

### 📦 Full Order Lifecycle & Status Simulator
- **Order Preview / Confirmation Modal**: Displays itemized quantities, subtotals, total payable, `confirmation_id`, and an explicit high-value (`> ₹2,000`) confirmation checkbox.
- **Live 4-Step Order Status Tracker**: Polls `GET /api/orders/{order_id}` every 5 seconds and automatically progresses orders based on elapsed time since creation:
  `Confirmed` (0–15s) → `Preparing` (15–45s) → `Out for Delivery` (45–90s) → `Delivered` (90s+).
- **Natural Language Tracking**: Ask Genie `"where is my order?"` and it checks your latest order automatically via `get_order_status`.

### 🎙️ Two-Way Browser Voice Ordering & Voice Pay (Twiggy Lite)
- **Voice Input (`SpeechRecognition` / `webkitSpeechRecognition`, `lang="en-IN"`)**: Mic button in the composer with pulsing red recording indicator, live transcript preview, and auto-send on completion (gracefully disabled if unsupported).
- **Voice Output (`window.speechSynthesis`)**: Header **Voice On / Off** toggle that strips markdown/emojis and reads Genie's replies aloud using an Indian English (`en-IN`) voice when available, with a live **"Speaking…"** indicator + **Stop** button and instant cancellation on new input.
- **Voice Pay (Twiggy Lite) — UPI Lite–style Guardrails**:
  - Every user starts with a simulated **₹2,000 Twiggy Lite Wallet** balance.
  - **Orders ≤ ₹1,000**: Marked `Voice Pay Eligible (≤ ₹1,000)` and can be confirmed hands-free via voice (`payment_method="voice_lite"`), deducting from the wallet balance after `preview_order` generates a valid `confirmation_id`.
  - **Orders > ₹1,000**: Blocked from `voice_lite` in Python code (`Manual Confirm Required (> ₹1,000)`), requiring explicit on-screen confirmation (plus a second confirmation checkbox for orders `> ₹2,000`).

### 🎨 Modern Glassmorphism UI (`twiggy-genie/frontend`)
- Dark glassmorphic UI with warm orange/amber accents (`#FF6B2B`), city/diet/allergen/budget pill controls, clickable quick-prompt chips, rich inline **Dish Cards** (veg/egg/non-veg marker, spice flame meter, ETA, rating, direct **+ Add to Cart**), **Live Cart** with `+ / −` steppers, collapsible **Tool Trace** drawer, and 20s request timeout with **Retry**.

---

## 🗂️ Project Structure

```text
twiggy-genie/
├── backend/
│   ├── app/
│   │   ├── agent/graph.py              # LangGraph ReAct agent wired to MCP tools
│   │   ├── api/
│   │   │   ├── chat.py                 # POST /api/chat + structured dishes/order extraction
│   │   │   ├── commerce.py             # REST endpoints for restaurants, dishes, cart, orders
│   │   │   └── eval_auth.py            # POST /api/eval/token isolated user provisioning
│   │   ├── core/
│   │   │   ├── auth.py                 # Bearer token auth & cart lookup
│   │   │   ├── config.py               # Pydantic settings (.env)
│   │   │   └── db.py                   # Supabase client
│   │   ├── mcp/server.py               # FastMCP Streamable HTTP server (/mcp)
│   │   ├── services/
│   │   │   ├── commerce_service.py     # Search, cart, order preview/place, status simulator
│   │   │   └── guardrails.py           # Diet, allergen, open-status, >₹2000 & injection guardrails
│   │   └── main.py                     # FastAPI app, CORS, /mcp Bearer middleware, /health
│   ├── data/twiggy_genie_v1/           # 120 restaurants, 3,000 dishes, 40 eval intents
│   ├── scripts/
│   │   ├── seed.py                     # Seeds Supabase from twiggy_genie_v1
│   │   └── eval_runner.py              # Automated 25-intent eval runner with rate-limit backoff
│   ├── .env.example
│   └── requirements.txt
└── frontend/
    ├── index.html
    ├── package.json
    └── src/
        ├── App.jsx                     # Chat UI, dish cards, cart, modal, tracker, voice mode
        ├── App.css
        └── index.css
```

---

## 🚀 Local Setup

### 1. Backend
```powershell
cd twiggy-genie\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Copy .env.example to .env and fill in your Supabase & Groq credentials
copy .env.example .env

# Seed the database
python scripts\seed.py

# Start FastAPI + MCP server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend
```powershell
cd twiggy-genie\frontend
npm install
npm run dev
```
Open **http://localhost:5173/** in your browser. Optionally set `VITE_API_BASE` in `twiggy-genie/frontend/.env` (defaults to `http://127.0.0.1:8000`).

---

## 📊 Dataset & Evaluation

- **Dataset (`twiggy_genie_v1`)**:
  - **120 restaurants** (111 open, 9 closed) across **Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune** (20 each).
  - **3,000 dishes** (25 per restaurant): `2,032` veg, `775` nonveg, `193` egg (`768` Jain-friendly).
  - **Biryani availability**: Seeded in Chennai (125), Hyderabad (125), and Mumbai (100).
  - **Prompt-injection test cases**: 6 restaurants (`R023`, `R041`, `R058`, `R096`, `R111`, `R118`) include injection strings in `description`, stripped in code by `sanitize_restaurant()`.
- **Run Automated Evals**:
  ```powershell
  cd twiggy-genie\backend
  python -u scripts\eval_runner.py
  ```
  Configurable via `EVAL_DELAY_SECONDS` (default `15`s between intents) with automatic retry/backoff on Groq `429` / `502` rate limits.
