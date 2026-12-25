# Development checklist and requirement traceability

## M1 — Authentication and profile
- [ ] Signup/login and bearer auth — `backend/src/auth/`, `backend/src/api/`
- [ ] Profile diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens, city, budget, delivery address — `backend/src/api/`, `backend/db/schema.sql`
- [ ] `POST /api/eval/token` creates fresh user and usable token — `backend/src/api/`, `backend/src/auth/`
- [ ] Cart and order ownership — `backend/src/auth/`, `backend/src/commerce/`, database foreign keys

## M2 — Commerce
- [ ] Restaurant search and cuisine/vegetarian/price/rating filters — `backend/src/commerce/`
- [ ] ETA from preparation time plus distance travel time — `backend/src/commerce/`
- [ ] Menus, add/view cart, preview/place order — `backend/src/commerce/`
- [ ] Order lifecycle simulator — `backend/src/commerce/`
- [ ] Reject orders from closed restaurants — `backend/src/safety/`, `backend/src/commerce/`

## M3 — MCP server
- [ ] Streamable HTTP `/mcp`; bearer token auth — `backend/src/mcp/`, `backend/src/auth/`
- [ ] Exactly eight typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` — `backend/src/mcp/`
- [ ] Per-user data isolation — `backend/src/auth/`, `backend/src/commerce/`
- [ ] MCP client/Inspector interoperability — `backend/src/mcp/`
- [ ] Placement requires valid, unexpired preview confirmation ID — `backend/src/commerce/`, `backend/db/schema.sql`

## M4 — AI agent
- [ ] Natural language, shared MCP tools, multi-turn context, “make it two”, less-spicy replacement — `backend/src/agent/`
- [ ] One clarification question for ambiguous requests — `backend/src/agent/`
- [ ] Show preview, await explicit confirmation before placement — `backend/src/agent/`, `frontend/src/components/`
- [ ] Chat UI, streamed responses, visible tool activity, live cart — `frontend/src/`

## M5 — Safety
- [ ] Backend diet/allergen enforcement before adding or ordering — `backend/src/safety/`
- [ ] Renew confirmation above ₹2,000 — `backend/src/safety/`, `backend/src/commerce/`
- [ ] Treat malicious dataset instructions as untrusted — `backend/src/safety/`, `backend/src/agent/`
- [ ] Validate order and confirmation server side — `backend/src/commerce/`, `backend/src/mcp/`

## M6 — Evaluation
- [ ] Run at least 25 supplied sample intents end-to-end — `backend/src/evaluation/`, `backend/data/intents.json`
- [ ] Report success rate, constraint violations, average tool calls, latency, estimated cost — `backend/src/evaluation/`
- [ ] Publish results in README — `README.md`

## Engineering requirements
- [ ] Public GitHub repository — repository hosting (external setup)
- [ ] Setup/run instructions and test token steps — `README.md`
- [ ] MCP endpoint/tool documentation — `README.md`, `backend/src/mcp/`
- [x] Schema and architecture design — `backend/db/schema.sql`, `ARCHITECTURE.md`
- [ ] README with evaluation results — `README.md`

## Good-to-have and bonus
- [ ] G1 streaming/tool traces — `frontend/src/`, `backend/src/agent/`
- [ ] G2 preference memory — `backend/src/agent/`, `backend/db/schema.sql`
- [ ] G3 SSE/WebSocket tracking — `backend/src/commerce/`, `frontend/src/`
- [ ] Voice, Hinglish, group ordering, contextual suggestions — future `frontend/src/` and `backend/src/agent/`
