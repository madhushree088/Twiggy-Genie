# Twiggy Genie

**Twiggy Genie** is a food-ordering web application with a conversational assistant. Users can discover restaurants and menus, save food preferences, manage a cart, preview and confirm orders, and track or cancel eligible orders. The assistant uses a LangGraph workflow and authenticated MCP tools to work with the same restaurant, cart, and order data as the web API.

> Twiggy Genie is a project/demo application. The bundled restaurant and dish catalogue is loaded into PostgreSQL; order tracking advances through simulated statuses and does not provide courier GPS tracking.

## Problem statement

Choosing food involves balancing location, cuisine, budget, dietary needs, and allergens across restaurant discovery, menu browsing, and checkout. Twiggy Genie brings those steps together in one interface and provides a conversational way to explore the same application data. Safety-critical checks, cart totals, and order confirmation remain enforced by the backend rather than being left to the language model or browser.

## Key features

- User registration, login, logout, profile setup, and per-user cart and order isolation.
- Restaurant search by city, cuisine, vegetarian availability, price band, and rating.
- Restaurant menus with dish prices, dietary category, Jain-friendly flag, spice level, allergens, preparation time, and rating where provided by the catalogue.
- Time-based recommendations in Genie show real catalogue dishes for the current `Asia/Kolkata` meal slot and apply the signed-in user’s dietary and allergen profile.
- Group ordering lets a host invite authenticated participants to build a shared cart; each participant manages their own items, and the host submits or cancels the group.
- Cart add, quantity update, remove, and backend-calculated totals.
- Order preview with an expiring confirmation ID, explicit placement, and an extra confirmation for totals over ₹2,000.
- Order history, simulated status progression, server-sent event (SSE) tracking, and cancellation while an order is eligible.
- Twiggy Genie chat in English, Hindi, and Hinglish, with streaming responses, MCP tool activity, and browser speech input/output support.
- Per-profile soft preference memory for favorite cuisines/dishes, spice preference, and other food preferences.
- Responsive React UI, browser-persisted appearance/voice settings, optional browser alerts for order-status changes, and a shared cart quantity badge.

## Bonus Features

- **Time-based food recommendations — Implemented.** Genie suggests real menu dishes for breakfast, lunch, evening snacks, or dinner based on India time, while respecting the user’s dietary and allergen restrictions.
- **Group ordering — Implemented.** A host can invite authenticated participants to a shared order. Participants add and manage their own dishes; only the host can submit or cancel it.

## Application Screenshots

| | |
|---|---|
| ![Welcome Page](docs/screenshots/01-welcome.png)<br>**Welcome Page** | ![Login](docs/screenshots/02-login.png)<br>**Login** |
| ![User Registration](docs/screenshots/03-registration.png)<br>**User Registration** | ![Food Preferences](docs/screenshots/04-preferences.png)<br>**Food Preferences** |
| ![Restaurant Discovery](docs/screenshots/05-restaurants.png)<br>**Restaurant Discovery** | ![Restaurant Menu](docs/screenshots/06-restaurant-menu.png)<br>**Restaurant Menu** |
| ![AI Genie Assistant](docs/screenshots/07-genie-assistant.png)<br>**AI Genie Assistant** | ![Shopping Cart](docs/screenshots/08-shopping-cart.png)<br>**Shopping Cart** |
| ![Order Tracking](docs/screenshots/09-order-tracking.png)<br>**Order Tracking** | ![User Profile](docs/screenshots/10-user-profile.png)<br>**User Profile** |
| ![Time-Based Food Recommendations](docs/screenshots/11-time-based-food.png)<br>**Time-Based Food Recommendations** | ![Group Ordering](docs/screenshots/12-group-ordering.png)<br>**Group Ordering** |

## Technology stack

| Area | Technologies |
|---|---|
| Frontend | React 19, React Router 7, Vite 6, Tailwind CSS 3, Lucide icons |
| Backend | Python 3.13.7, FastAPI, Pydantic, SQLAlchemy, Uvicorn |
| Database | PostgreSQL with Psycopg |
| AI workflow | LangGraph, LangChain Groq, Groq chat model |
| Tool protocol | MCP Python SDK 2.4.x, Streamable HTTP |
| Authentication | Bearer tokens, `pwdlib` password hashing, SHA-256 token hashes |
| Testing | pytest, Node.js built-in test runner, Playwright |
| Deployment | Vercel frontend, Render-compatible FastAPI backend, PostgreSQL service |

## System architecture

```mermaid
flowchart LR
    Browser["Browser<br/>React SPA"]
    Vercel["Vercel<br/>static frontend"]
    API["FastAPI application<br/>REST + SSE + /mcp"]
    DB["PostgreSQL"]
    Agent["LangGraph agent"]
    Groq["Groq chat model"]
    Gateway["Remote MCP gateway<br/>Streamable HTTP + Bearer"]
    MCP["Twiggy MCP server<br/>8 authenticated tools"]

    Browser --> Vercel
    Browser -->|"HTTPS API calls / SSE"| API
    API -->|"SQLAlchemy"| DB
    API --> Agent
    Agent -->|"model requests"| Groq
    Agent --> Gateway
    Gateway -->|"/mcp"| MCP
    MCP -->|"shared commerce services"| DB
```

The MCP server is mounted in the FastAPI application. `MCP_SERVER_URL` configures the agent gateway’s Streamable HTTP connection to that endpoint. In production it must point to the deployed backend’s `/mcp` URL.

## Project structure

```text
.
├── .python-version
├── run-final-tests.ps1
├── backend/
│   ├── data/                  # Bundled restaurant, dish, and evaluation JSON/CSV data
│   ├── scripts/               # Database setup, isolated-test, and evaluation scripts
│   ├── src/
│   │   ├── agent/             # LangGraph workflow, Groq provider, MCP gateway
│   │   ├── auth.py
│   │   ├── commerce.py        # Cart and order REST services/routes
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── main.py            # FastAPI application and API routes
│   │   ├── mcp_server.py      # MCP tool definitions
│   │   ├── models.py          # SQLAlchemy database models
│   │   ├── preference_memory.py
│   │   ├── schemas.py
│   │   ├── security.py
│   │   └── seed.py
│   ├── tests/                 # pytest unit, API, agent, MCP, and integration tests
│   ├── requirements.txt
│   └── db/schema.sql
└── frontend/
    ├── e2e/                   # Playwright browser journeys
    ├── src/
    │   ├── components/        # App shell, branding, mascot, shared UI
    │   ├── lib/                # API, session, settings, voice, and tested utilities
    │   ├── pages/              # Auth, discovery, menu, chat, cart, orders, profile
    │   ├── App.jsx
    │   ├── main.jsx
    │   └── styles.css
    ├── vercel.json            # React Router SPA rewrite
    ├── vite.config.js
    └── package.json
```

## Frontend and backend architecture

### Frontend

`frontend/src/main.jsx` mounts the React application with `BrowserRouter`, `SessionProvider`, and `SettingsProvider`. `App.jsx` selects the public welcome/authentication routes or authenticated application routes. Authenticated pages render inside the shared `AppShell`, which owns the current cart snapshot and passes cart refresh/update functions to pages through React Router outlet context.

The frontend calls the existing FastAPI contracts through `frontend/src/lib/api.js`. The bearer token is kept in `sessionStorage`; appearance, voice, language, and notification preferences are stored in `localStorage`. Chat thread identity and visible chat history use browser session storage. Browser voice features rely on Web Speech APIs and therefore depend on browser support and microphone permissions.

### Backend API

FastAPI serves authentication, profile, restaurant, time-recommendation, chat, health, cart, group-order, and order endpoints. Cart and order endpoints use the authenticated user from the bearer token and call shared commerce logic used by MCP tools. Group-order endpoints require authentication and group membership for shared-cart access; item updates and removal are restricted to the item owner, while submission and cancellation are restricted to the host.

| Area | Endpoints |
|---|---|
| Health | `GET /health/database` |
| Authentication | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` |
| Profile | `PUT /api/profile`, `PUT /api/profile/preferences`, `GET /api/me` |
| Restaurants | `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}/menu` |
| Time recommendations | `GET /api/recommendations/time` |
| Cart | `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}` |
| Group orders | `POST /api/groups`, `GET /api/groups`, `POST /api/groups/join`, `GET /api/groups/{group_id}`, `POST /api/groups/{group_id}/items`, `PATCH /api/groups/{group_id}/items/{item_id}`, `DELETE /api/groups/{group_id}/items/{item_id}`, `POST /api/groups/{group_id}/submit`, `POST /api/groups/{group_id}/cancel` |
| Orders | `POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{order_id}/track`, `GET /api/orders/{order_id}/track/stream`, `POST /api/orders/{order_id}/cancel` |
| AI chat | `POST /api/agent/chat`, `POST /api/agent/chat/stream` |
| Evaluation account | `POST /api/eval/token` |
| MCP | Streamable HTTP at `/mcp` |

Restaurant price filters are integer price bands from 1 (lowest) to 5 (highest), not currency amounts. `/health/database` executes a database query; it is not a general readiness check for the Groq provider.

`GET /api/recommendations/time` requires a bearer token and a completed food profile. Group-order routes also require a bearer token. `POST /api/groups/join` accepts the invitation token in the request body; subsequent reads and item actions are limited to group members. Only the host can submit or cancel an open group.

## AI usage and safeguards

- **Groq LLM:** supports conversational food discovery and ordering requests. It proposes the next step and can request available tools.
- **LangGraph:** manages the agent workflow, tool calls, and conversation turns, including the separate order-confirmation step.
- **MCP:** provides authenticated restaurant search, menu lookup, cart, and order tools. The server exposes exactly the eight tools listed above and forwards the signed-in user's bearer token.
- **Backend validation:** checks dietary restrictions, allergens, current prices, cart and order ownership, and order confirmation. The LLM does not independently authorize orders; backend validation enforces these important rules.

`backend/src/agent/graph.py` defines a LangGraph state machine with model, MCP-tools, and order-confirmation nodes. The workflow lists available MCP tools, checks that the server exposes the expected eight tool names, and routes model tool calls through the remote MCP gateway. Named dish requests use a profile-city-scoped `get_menu` query before Genie reports availability; result variants include restaurant and price. The backend can stream graph activity and tool traces to the frontend using SSE. Groq is configured by `GROQ_API_KEY`; the configured model can be selected with `GROQ_MODEL`.

Conversation checkpointing uses LangGraph’s in-memory `MemorySaver`; it is not durable database-backed chat history. Thread identifiers are scoped with the authenticated user ID. The browser separately stores the visible transcript for its current session.

## MCP architecture and available tools

The MCP server is defined in `backend/src/mcp_server.py` and mounted by `backend/src/main.py` at `/mcp`. `RemoteMCPGateway` connects using the official MCP Python SDK’s Streamable HTTP client and forwards the caller’s bearer token. Each tool resolves the user from that token and uses the same commerce functions and ownership checks as the REST API.

| Tool | Purpose |
|---|---|
| `search_restaurants` | Search the catalogue by city, cuisine, vegetarian availability, price band, and rating. |
| `get_menu` | Retrieve a restaurant’s menu, or search open menus in the authenticated user's city with `dish_query`; results honor profile dietary/allergen restrictions and include dish variants, restaurants, and prices. |
| `add_to_cart` | Add a dish or use the supported replacement behavior for a cart line. |
| `view_cart` | Read the authenticated user’s cart. |
| `preview_order` | Validate the cart and create a time-limited confirmation. |
| `place_order` | Place the order using a valid confirmation ID and required confirmation flags. |
| `track_order` | Retrieve the status/lifecycle for an owned order. |
| `cancel_order` | Cancel an owned order if its current status permits cancellation. |

## Database design and main entities

The SQLAlchemy models in `backend/src/models.py` use PostgreSQL UUID, array, and JSONB columns.

- **User, Profile, ApiToken:** account identity, mandatory food profile, saved soft preferences, and hashed bearer-token records.
- **Restaurant, Dish:** bundled restaurant catalogue and menu data, including cuisine, price band, dietary category, allergens, and menu metadata.
- **Cart, CartItem:** one active cart per user, with one row per dish and a positive quantity.
- **Order, OrderItem:** placed order, owner, totals, delivery address snapshot, and purchased line items.
- **OrderConfirmation:** user/cart binding, cart snapshot, total, expiry time, and one-time consumption state used during checkout.
- **GroupOrder:** host, hashed invitation token, open/submitted/cancelled status, and link to the standard submitted order.
- **GroupOrderParticipant:** group membership keyed by group and user. **GroupOrderItem:** each participant’s dish and quantity, constrained to a group participant; dish and restaurant details and current prices come from the existing catalogue.

`backend/src/db.py` creates missing tables and applies the included additive column updates. There is no Alembic migration history in this repository. The idempotent `backend/src/seed.py` loads `restaurants.json` and `dishes.json` using upserts.

Time recommendations use the server’s `Asia/Kolkata` clock and read dishes joined to restaurants in the user’s profile city. The existing backend diet and allergen policy filters results. Group items refer to existing `Dish` and `Restaurant` records. Submission revalidates availability and each participant’s profile, then creates normal `Cart`, `Order`, and `OrderItem` records owned by the host.

## Authentication and security

- Passwords are hashed using `pwdlib`; raw passwords are not stored.
- Bearer tokens are randomly generated, returned to the client once, and stored in PostgreSQL as SHA-256 hashes. Logout revokes the token record.
- User-specific profile, cart, preference, and order operations derive ownership from the authenticated token.
- MCP calls also require the bearer token; order tools require ownership and valid checkout confirmations.
- FastAPI CORS accepts exact configured origins through `CORS_ORIGINS` and retains the local Vite origins. It does not enable credentialed CORS; the frontend sends bearer authorization headers.
- MCP Streamable HTTP host validation keeps DNS-rebinding protection enabled and allows the configured Render service hostname plus loopback development hosts. Do not replace this with a wildcard.
- Use HTTPS and strong, private deployment credentials. The `TOKEN_SECRET` setting is read by the configuration module; current bearer-token issuance uses opaque random tokens and SHA-256 hashes rather than JWT signing.

## Order lifecycle and cart management

1. A user adds dishes to their authenticated active cart. The server enforces quantity limits and validates dietary/allergen restrictions.
2. `POST /api/orders/preview` validates current cart contents and issues an expiring confirmation ID with a cart snapshot and calculated total.
3. The user explicitly confirms placement. The server verifies ownership, expiry, one-time use, unchanged cart contents, and any high-value confirmation requirement.
4. The backend creates the order and order items, marks the cart ordered, and makes the order available in the owner’s history.
5. The tracking endpoint advances through the application’s simulated status lifecycle. The SSE endpoint streams those status updates; it does not report driver location. Cancellation is allowed only for eligible early order statuses.

The sidebar count is calculated from the sum of cart line quantities. Cart API responses update shared frontend state after adds, quantity changes, and removals; checkout and successful AI cart/order actions refresh that state.

## Local installation and setup (Windows)

### Prerequisites

- Windows PowerShell
- Python 3.13.x (the repository pin is in `.python-version`)
- Node.js and npm
- A running PostgreSQL instance and a database created for Twiggy Genie
- A Groq API key for AI chat and live M6 evaluation

### Backend environment and database

From the repository root:

```powershell
Set-Location D:\Twiggy_Genie\backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `backend/.env` with your local PostgreSQL connection and, when using AI chat, your Groq key. Do not commit `.env`.

The target PostgreSQL database must already exist. From the `backend` directory, create the tables and seed the catalogue:

```powershell
python -m scripts.create_tables
python -m src.seed
```

### Frontend environment

In a second PowerShell window:

```powershell
Set-Location D:\Twiggy_Genie\frontend
npm ci
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

The frontend defaults to `http://127.0.0.1:8000` for its API base URL. Set `VITE_API_BASE_URL` in `frontend/.env` if your backend runs elsewhere.

## Environment variables

Use placeholder values only in templates and documentation. Replace each placeholder in your private deployment/local environment; never commit actual credentials.

Environment example files are `backend/.env.example` and `frontend/.env.example`. Copy the appropriate example to a private `.env` file for local setup; keep real credentials and connection details out of the repository.

### Backend (`backend/.env`)

```dotenv
DATABASE_URL=<postgresql+psycopg-connection-url>
MCP_SERVER_URL=<backend-base-url>/mcp
GROQ_API_KEY=<your-groq-api-key>
GROQ_MODEL=<groq-model-name>
TOKEN_SECRET=<random-secret-placeholder>
CORS_ORIGINS=<comma-separated-exact-frontend-origins>
```

- `DATABASE_URL` is the preferred database setting. Alternatively, configure `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, and `DB_NAME`.
- For local development, `MCP_SERVER_URL` defaults to `http://127.0.0.1:8000/mcp`. For deployment, set it to the backend’s deployed `/mcp` URL.
- `GROQ_API_KEY` is needed for model-backed chat. `GROQ_MODEL` is optional; the code default is `openai/gpt-oss-120b`.
- `CORS_ORIGINS` is a comma-separated exact-origin allowlist. Localhost development origins are retained automatically; wildcard origins are rejected.
- `TOKEN_SECRET` is currently read by configuration, but the current opaque bearer-token implementation does not use it for token signing.

### Database fallback variables

If `DATABASE_URL` is not set, the backend builds a PostgreSQL URL from:

```dotenv
DB_USER=<database-user>
DB_PASSWORD=<database-password>
DB_HOST=<database-host>
DB_PORT=<database-port>
DB_NAME=<database-name>
```

### Frontend (`frontend/.env`)

```dotenv
VITE_API_BASE_URL=<backend-base-url>
```

Vite embeds `VITE_*` values during the frontend build; do not put backend secrets in frontend variables.

## Run the application

Start the backend from a PowerShell window:

```powershell
Set-Location D:\Twiggy_Genie\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn src.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in another window:

```powershell
Set-Location D:\Twiggy_Genie\frontend
npm run dev
```

Open the Vite address printed by the dev server (configured locally for `http://127.0.0.1:5173`). The database health endpoint is `http://127.0.0.1:8000/health/database`; the MCP endpoint is `http://127.0.0.1:8000/mcp`.

## Automated tests

Frontend unit tests and production build:

```powershell
Set-Location D:\Twiggy_Genie\frontend
npm test
npm run build
```

Backend pytest suite:

```powershell
Set-Location D:\Twiggy_Genie\backend
.\.venv\Scripts\python.exe -m pytest
```

The backend integration tests use the configured PostgreSQL database. Prefer the repository test runner with a **dedicated non-production PostgreSQL test database**; it creates a unique guarded schema, runs backend tests, frontend tests/build, and Playwright journeys, then removes only its generated schema:

```powershell
Set-Location D:\Twiggy_Genie
.\run-final-tests.ps1 -SkipM6Evaluation
```

The test database user needs permission to create and drop schemas. The runner does not need live Groq calls when `-SkipM6Evaluation` is supplied. Without that switch, it may run the separate 25-intent M6 evaluation when `GROQ_API_KEY` is configured; those are live provider requests and may encounter provider rate limits. The Playwright suite uses Chrome and the runner starts the isolated API/frontend services for it.

## Feature status and latest verification

| Feature | Implementation status | Verification status |
|---|---|---|
| Account registration, login, profile, and user-isolated cart | Implemented | Backend suite passed; production account flows were not all rechecked in this verification. |
| Restaurant and dish search, including dietary and allergen filtering | Implemented | Backend suite passed; production Masala Dosa search and selection manually verified. |
| Cart addition, current price, and duplicate prevention | Implemented | Backend suite passed; production Masala Dosa cart addition, displayed price, and duplicate prevention manually verified. |
| Order preview and explicit confirmation | Implemented | Backend suite passed; no final order is placed without confirmation. |
| Group ordering | Implemented | Focused PostgreSQL group-order integration journey passed (details below). |
| Voice input and spoken replies | Implemented where browser APIs are supported | Automated frontend tests passed; not verified across every browser, device, or microphone. |
| Order tracking | Implemented with simulated status progression | Backend/frontend tests passed; live courier GPS tracking is not provided. |
| Weather-based recommendations | Not implemented | Not verified. |

Latest automated results: **149 backend tests passed**, **20 frontend tests passed**, and the **frontend production build passed**. These automated backend results are not a claim that all 149 tests ran against production. A manual production check verified Masala Dosa search, selection, cart addition, the correct current price, and duplicate prevention.

The focused group-order PostgreSQL API integration journey also passed. It was included in the previous focused set of 12 backend checks; its command was:

```powershell
Set-Location D:\Twiggy_Genie\backend
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\test_group_orders.py tests\test_recommendations.py tests\test_final_integration.py::test_group_order_invites_shared_items_ownership_status_and_existing_checkout
```

Frontend verification used `npm test` and `npm run build` from `frontend`. The group-order integration test uses fresh QA accounts and removes only records associated with those accounts.

## Deployment architecture

### Backend (Render-compatible)

- Service root directory: `backend`
- Runtime: Python 3.13.7 (repository pin: `.python-version`; configure the service runtime version as required by the host)
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn src.main:app --host 0.0.0.0 --port $PORT`
- Configure PostgreSQL, `GROQ_API_KEY`, `MCP_SERVER_URL`, and exact `CORS_ORIGINS` for the deployed services.
- Run `python -m scripts.create_tables` and `python -m src.seed` against the intended database as a controlled setup/deployment step. Table creation does not seed the catalogue automatically.
- `MCP_SERVER_URL` should point to the deployed backend’s `/mcp` endpoint. The current MCP host allowlist contains the Render service hostname in `backend/src/main.py`; update it deliberately if the service hostname changes.

### Frontend (Vercel)

- Project root directory: `frontend`
- Build command: `npm run build`
- Output directory: `dist`
- Build environment: `VITE_API_BASE_URL=<deployed-backend-base-url>`
- `frontend/vercel.json` rewrites client-side routes to `/index.html`.

The frontend communicates with the backend over HTTPS. Configure the deployed frontend’s exact origin in backend `CORS_ORIGINS`; do not use `*`.

## Live demo and repository

- **Live demo:** [twiggy-genie-three-gamma.vercel.app](https://twiggy-genie-three-gamma.vercel.app)
- **GitHub repository:** [madhushree088/Twiggy-Genie](https://github.com/madhushree088/Twiggy-Genie)

### Evaluator account

No public evaluator credentials are documented here. Evaluators can create an account using **Create account** in the live demo, complete the food profile, then log in with that account. Do not use another person's account or share private credentials.

## Future improvements

These are potential enhancements, not claims about current functionality:

- Add versioned database migrations and a reviewed production migration workflow.
- Persist conversation history durably across devices and backend restarts.
- Integrate a real delivery provider for courier location and verified delivery estimates.
- Make MCP deployment host/origin allowlists configurable for custom domains while retaining exact-host validation.
- Add broader browser/device coverage for voice and accessibility behavior.

## Author and project information

- **Project:** Twiggy Genie
- **Repository owner:** [madhushree088](https://github.com/madhushree088)
- **Project repository:** [madhushree088/Twiggy-Genie](https://github.com/madhushree088/Twiggy-Genie)
- **Demo:** [Twiggy Genie on Vercel](https://twiggy-genie-three-gamma.vercel.app)
