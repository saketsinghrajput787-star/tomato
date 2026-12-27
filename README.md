# Twiggy Genie

**AI Voice-First Food Ordering Assistant** with a Safe 3-Step Confirmation Flow, **Twiggy Lite Wallet** (₹1,000 voice-pay limit), Code-Enforced Dietary/Allergen Guardrails, and Real-Time Order Tracking.

---

## Live Deployments

| Service | URL | Notes |
|---|---|---|
| **Frontend (Vercel)** | https://tomato-alpha-six.vercel.app | React + Vite UI with Google Auth & Web Speech Voice Mode |
| **Backend API (Render)** | https://tomato-hers.onrender.com | FastAPI + LangGraph + Streamable HTTP MCP (`/mcp`) |
| **Health Check** | https://tomato-hers.onrender.com/health | Returns `{"status": "ok"}` |

---

## Key Features

- **Strict 3-Step AI Conversation Flow** (`backend/app/agent/graph.py`):
  1. **Search & Speak Options**: Broad requests (*"order something spicy"*) call `search_dishes` only, stop immediately, and list matching dishes with restaurant and `₹` price (never auto-picking).
  2. **Add & Preview**: Choosing a dish calls `add_to_cart` + `preview_order` to generate a short-lived `confirmation_id` (`CONFIRMATION_TTL_SECONDS`) and shows the total and **Twiggy Lite Wallet** balance.
  3. **Explicit Confirmation**: Paying via voice/chat (*"yes, pay"*) or the on-screen modal calls `place_order`, deducts from the wallet if eligible, empties the cart, and starts live tracking. A turn-level guard in `should_continue()` prevents `place_order` from running in the same turn as `add_to_cart` and blocks duplicate-tool loops.
- **Voice-First UX** (`twiggy-genie/frontend/src/App.jsx`):
  - Zero-API-cost Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`, `lang="en-IN"`) mic inside both the chat composer and the **Order Preview & Confirmation** modal.
  - `window.speechSynthesis` voice replies (strips markdown/emojis, prefers `en-IN` voice) with a live **"Speaking…"** bar and **Stop** button.
- **Twiggy Lite Wallet & Live Order Tracker**:
  - `₹2,000` default wallet balance per authenticated user (`backend/app/services/commerce_service.py`).
  - **₹1,000 Voice Pay Limit**: Orders `≤ ₹1,000` are `Voice Pay Eligible` (`payment_method="voice_lite"`). Orders `> ₹1,000` are blocked from `voice_lite` in Python code and require manual on-screen confirmation (`> ₹2,000` requires an explicit second confirmation checkbox).
  - **5-Stage Order Status Tracker**: Polls `GET /api/orders/{order_id}` every 5 seconds and progresses automatically based on elapsed time: `Placed` (0–5s) → `Accepted` (5–15s) → `Preparing` (15–45s) → `Out for Delivery` (45–90s) → `Delivered` (90s+).
- **Google Auth (Supabase)** (`src/lib/supabase.ts`, `backend/app/core/auth.py`):
  - Warm cream (`#FAF7F2`) light-theme Login Gate with seamless SVG food doodles and a 2×2 feature grid.
  - Validates Supabase JWTs via `supabase.auth.get_user(token)` and provisions isolated per-user `users`, `carts`, and wallet balances (while keeping `twg_` tokens from `POST /api/eval/token` intact for automated evals).
- **Performance & TTL Caching** (`backend/app/core/cache.py`):
  - Thread-safe process-local TTL cache: **300s TTL** for `search_dishes` (keyed by `(city, diet, tuple(sorted(allergens)), query, max_price, min_spice, max_eta, limit)`) and **600s TTL** for restaurant/menu lookups.
  - Cart mutations, `preview_order`, `place_order`, `wallet_balance`, and `get_order_status` are **never cached**.
  - Emits `X-Cache: HIT` / `X-Cache: MISS` response headers and `[CACHE HIT]` / `[CACHE MISS]` logs.
- **Smart Filters & Code-Enforced Guardrails** (`backend/app/services/guardrails.py`):
  - Real-time `CITY`, `DIET` (`Vegetarian` / `Jain` / `Eggetarian` / `Non-Veg`), `AVOID` allergens, and `₹` max budget synced in `/api/chat` payloads and cache keys.
  - Enforces allergens, diet compatibility, open-restaurant checks, and strips indirect prompt-injection directives from untrusted restaurant descriptions (`sanitize_restaurant()`).

---

## System Architecture

```mermaid
flowchart LR
  U["User (Web + Web Speech Voice)"] --> FE["React + Vite Frontend (Vercel)"]
  FE <-->|"Google OAuth (JWT)"| SA["Supabase Auth"]
  FE -->|"HTTPS + Bearer JWT"| BE["FastAPI Backend (Render)"]
  BE --> LG["LangGraph ReAct Agent (graph.py + Groq LLM)"]
  LG --> MCP["MCP Tool Layer (/mcp) & Commerce Service"]
  MCP <-->|"300s / 600s Read Cache (X-Cache)"| CACHE["Process-Local TTL Cache (cache.py)"]
  MCP <-->|"Users, Restaurants, Dishes, Carts, Orders"| DB[("Supabase PostgreSQL")]
```

---

## Project Structure

```text
tomato/
├── .gitignore                                  # Excludes .env, venv, node_modules, dist, logs
├── README.md                                   # Project overview, architecture, setup & eval guide
└── twiggy-genie/
    ├── backend/
    │   ├── .env.example                        # Template of required backend env variables
    │   ├── requirements.txt                    # FastAPI, LangGraph, Groq, MCP, Supabase dependencies
    │   ├── app/
    │   │   ├── main.py                         # FastAPI app, CORS (exposes X-Cache), /mcp auth middleware
    │   │   ├── agent/
    │   │   │   └── graph.py                    # LangGraph ReAct agent, 3-step rules, Groq fallback & loop guard
    │   │   ├── api/
    │   │   │   ├── chat.py                     # POST /api/chat (live filters, dishes, preview/order extraction)
    │   │   │   ├── commerce.py                 # REST endpoints for restaurants, dishes, cart, orders, status
    │   │   │   └── eval_auth.py                # POST /api/eval/token for isolated eval/test users
    │   │   ├── core/
    │   │   │   ├── auth.py                     # Supabase JWT verification + twg_ eval token lookup
    │   │   │   ├── cache.py                    # Thread-safe TTLCache + request_cache_status ContextVar
    │   │   │   ├── config.py                   # Pydantic Settings (.env loader)
    │   │   │   └── db.py                       # Supabase client initialization
    │   │   ├── mcp/
    │   │   │   └── server.py                   # FastMCP Streamable HTTP server (/mcp, 10 typed tools)
    │   │   └── services/
    │   │       ├── commerce_service.py         # Search + fallback, Twiggy Lite Wallet, checkout, status sim
    │   │       └── guardrails.py               # Diet, allergen, open-status, >₹2,000 & injection guardrails
    │   ├── data/twiggy_genie_v1/               # 120 restaurants, 3,000 dishes, 40 evaluation intents
    │   └── scripts/
    │       ├── seed.py                         # Seeds Supabase tables from twiggy_genie_v1
    │       └── eval_runner.py                  # Automated 25-intent eval runner with rate-limit backoff
    └── frontend/
        ├── index.html                          # HTML shell (light color-scheme + Google Fonts)
        ├── package.json                        # React 19, Vite 8, @supabase/supabase-js, oxlint
        ├── vite.config.js                      # Vite React configuration
        └── src/
            ├── lib/supabase.ts                 # Supabase browser client (VITE_SUPABASE_URL/ANON_KEY)
            ├── App.jsx                         # Login Gate, chat UI, voice mode, cart, modal, order tracker
            ├── App.css                         # Warm light-theme styling & responsive layout
            ├── index.css                       # Global design tokens & light scrollbars
            └── main.jsx                        # React root mount
```

---

## Local Setup

### 1. Backend (`twiggy-genie/backend`)

```powershell
cd twiggy-genie\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Copy .env.example to .env and populate credentials
copy .env.example .env

# Seed Supabase catalog (first time only)
python scripts\seed.py

# Start FastAPI + MCP server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend (`twiggy-genie/frontend`)

```powershell
cd twiggy-genie\frontend
npm install
npm run dev
```

Open **http://localhost:5173/** in your browser.

### Required Environment Variables (Names Only)

| Location | Variable | Purpose |
|---|---|---|
| `backend/.env` | `SUPABASE_URL` | Supabase project URL |
| `backend/.env` | `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role key for DB & JWT verification |
| `backend/.env` | `GROQ_API_KEY` | Groq API key for `ChatGroq` |
| `backend/.env` | `GROQ_MODEL` | Primary Groq model (e.g., `openai/gpt-oss-120b`) |
| `backend/.env` | `CONFIRMATION_TTL_SECONDS` | Order preview confirmation TTL (default `300`) |
| `frontend/.env` | `VITE_SUPABASE_URL` | Supabase project URL for Google OAuth |
| `frontend/.env` | `VITE_SUPABASE_ANON_KEY` | Supabase public anon key for browser Auth |
| `frontend/.env` | `VITE_API_BASE` | Optional backend URL override (auto-detects local vs Render) |

---

## MCP Server Connection (M3)

The FastMCP server (`backend/app/mcp/server.py`) is mounted at `/mcp` over **Streamable HTTP** (`stateless_http=True`) and exposes 10 typed tools (`search_restaurants`, `get_menu`, `search_dishes`, `get_cart`, `add_to_cart`, `update_cart_item`, `clear_cart`, `preview_order`, `place_order`, `get_order_status`) authenticated per user via `Authorization: Bearer <token>`.

- **MCP Inspector**:
  ```powershell
  npx @modelcontextprotocol/inspector http://127.0.0.1:8000/mcp
  ```
  Set Transport to **Streamable HTTP** and add header `Authorization: Bearer <token>` (obtained from `POST /api/eval/token` or your Supabase session).
- **Cursor / Claude Desktop (`mcp.json`)**:
  ```json
  {
    "mcpServers": {
      "twiggy-genie": {
        "url": "http://127.0.0.1:8000/mcp",
        "headers": {
          "Authorization": "Bearer <YOUR_BEARER_TOKEN>"
        }
      }
    }
  }
  ```
  *(For production, replace `http://127.0.0.1:8000/mcp` with `https://tomato-hers.onrender.com/mcp`.)*

---

## Evaluation & Cache Verification

### Evaluation Results (M6 — 25 Intents)

Measured end-to-end against `twiggy-genie/backend/data/twiggy_genie_v1/intents.json` (first 25 intents) using `scripts/eval_runner.py`:

| Metric | Measured Result |
|---|---|
| **Intents Run** | `25` |
| **Task Success Rate** | `25 / 25 (100.0%)` |
| **HTTP / Runtime Errors** | `0` |
| **Constraint Violations** | `0` |
| **Avg Tool Calls / Intent** | `0.92` |
| **Avg Latency / Intent** | `5.57s` |
| **Estimated LLM Cost** | `$0.00` (Groq free tier) |

### Run Automated Agent Evals
With the backend running at `http://127.0.0.1:8000`:

```powershell
cd twiggy-genie\backend
python -u scripts\eval_runner.py
```

- Provisions an isolated `twg_` user per intent via `POST /api/eval/token` (no browser login required).
- Includes configurable pacing (`EVAL_DELAY_SECONDS`, default `15`) and automatic retry/backoff on Groq `429` / `502` rate limits.

### Verify `X-Cache: HIT / MISS` Headers
```powershell
# 1. Create an eval token, then call /api/dishes twice with the same query
curl -i -H "Authorization: Bearer <TOKEN>" "http://127.0.0.1:8000/api/dishes?max_price=300&min_spice=3"
# First request  -> X-Cache: MISS
# Second request -> X-Cache: HIT
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 19, Vite 8, CSS3, Web Speech API (`SpeechRecognition` & `speechSynthesis`), `@supabase/supabase-js` |
| **Backend** | Python 3.13, FastAPI, Uvicorn, Pydantic Settings, FastMCP (Streamable HTTP) |
| **AI & Agent** | LangGraph, LangChain Core, `langchain-groq`, Groq (`openai/gpt-oss-120b` + `openai/gpt-oss-20b` fallback) |
| **Database & Auth** | Supabase (PostgreSQL + Google OAuth / JWT Auth) |
| **Hosting** | Vercel (Frontend), Render (Backend) |
