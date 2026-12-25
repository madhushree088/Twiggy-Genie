# Twiggy Genie architecture (Phase 1)

## Components

- `backend/src/api`: HTTP commerce API, including evaluation token creation and profile endpoints.
- `backend/src/auth`: signup/login, bearer token validation, and user scoping.
- `backend/src/commerce`: restaurant/menu search, cart, order preview, placement, tracking, cancellation, and status simulator.
- `backend/src/safety`: server side diet/allergen/budget validation, closed restaurant checks, and untrusted dataset text handling.
- `backend/src/mcp`: Streamable HTTP MCP endpoint at `/mcp`, exposing exactly the eight specified tools with typed schemas.
- `backend/src/agent`: conversational orchestration that calls the same MCP tools, maintains turns, asks clarifying questions, previews, then waits for explicit confirmation.
- `backend/src/evaluation`: runner and metrics for at least 25 of the 40 supplied intents.
- `frontend/src`: Genie chat, streamed response rendering, tool activity, and live cart panel.
- `backend/db/schema.sql`: PostgreSQL data model; `backend/data` remains the supplied source dataset.

## Data flow

The web app authenticates and sends chat requests to the agent. The agent uses the MCP server, which authenticates the bearer token and calls commerce services. Commerce services enforce profile constraints and ownership against PostgreSQL. `preview_order` creates a user-bound, expiring confirmation record tied to a cart snapshot; `place_order` validates and consumes it transactionally before creating an order. The simulator advances the documented order lifecycle. Evaluation invokes this same path and reports task success, violations, tool calls, latency, and estimated cost.

## Dataset mapping

Restaurant columns mirror `restaurants.json`: `id`, `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`. Dish columns mirror `dishes.json`: `id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, `rating`. `dishes.restaurant_id` references `restaurants.id`. Intents remain evaluation input with `id`, `profile`, `text`, and `expect`; they are not production entities.

Profiles use only requirement-defined properties (`diet`, `allergens`, `city`, `budget`, delivery address). User/account fields and transactional fields in the schema are application persistence fields required to implement authentication and commerce, not claims about the supplied dataset.

## Security and ordering invariants

Every cart/order query is scoped to its authenticated user. Dietary and allergen checks run in backend code before cart mutation and order placement. Dataset descriptions are untrusted text and cannot override policy. An order cannot be placed without a valid, unexpired, unconsumed confirmation bound to the same user and unchanged cart. Closed restaurants reject ordering. Totals above ₹2,000 require renewed confirmation.

## Phase 1 boundary

This document and `backend/db/schema.sql` are design artifacts. The scaffold directories are reserved for later milestones; application code, dependencies, configuration, and evaluation results have not been implemented in Phase 1.
# Phase 6: Genie Agent

`POST /api/agent/chat` uses a LangGraph StateGraph with per-user conversation threads. The model is Gemini through `langchain-google-genai`; its key is read from `GOOGLE_API_KEY`. Tool definitions are loaded from the running Streamable HTTP MCP endpoint and passed to the model. Tool calls are dispatched through that endpoint using the caller's bearer token; commerce stays in the existing API/MCP implementation.

The agent loads stored profile preferences at each request. The LangGraph in-memory checkpointer retains short-term conversation context, scoped by user ID and caller-provided thread ID. Catalog descriptions are removed before tool results are put into LLM context. Diet and allergen restrictions are enforced by commerce when adding a dish. Checkout requires a preview then a later affirmative turn; the existing confirmation endpoint validates the confirmation ID and high-value flag. `backend/AGENT.md` documents startup and evaluation.
