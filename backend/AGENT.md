# Genie AI agent

The authenticated conversation endpoint is `POST /api/agent/chat` with JSON `{ "message": "...", "thread_id": "..." }`. It uses the bearer token to load the caller's stored diet, allergen, city, and budget profile. The same bearer token is forwarded to the existing remote MCP server over Streamable HTTP. Set `MCP_SERVER_URL`, `GOOGLE_API_KEY`, and optionally `GENAI_MODEL` in `backend/.env` before starting the backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

Create a test user and bearer token with a profile:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token `
  -ContentType 'application/json' `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":1000}'
```

Use the returned token as `Authorization: Bearer <token>`. Keep the same `thread_id` for follow-up turns. Thread memory is in process and is namespaced by authenticated user ID; it resets when the backend restarts. User dietary and allergy preferences are loaded from PostgreSQL on every request. Catalog descriptions are removed from model context, while the commerce API remains the enforcement point for diet and allergens.

Every checkout starts with `preview_order`. The agent stops, shows the total, and only places it after a later explicit yes/no turn. MCP and commerce validate the confirmation ID, expiry, cart snapshot, ownership, and high value flag. The add-to-cart MCP tool also accepts `replace_dish_id` to replace an item while preserving exactly eight MCP tools.

## Evaluation

With PostgreSQL, the MCP server, and Gemini configured, run at least 25 dataset intents:

```powershell
cd backend
 $env:GOOGLE_API_KEY = '...'
 .\.venv\Scripts\python.exe scripts/evaluate_agent.py --intents 25
```

The script creates profile-specific evaluation tokens through `/api/eval/token`, calls the agent endpoint, prints success/violations/tool-count/latency metrics, and writes `data/evaluation_results.json`. Provider usage details are not returned by the chat endpoint, so estimated cost is `null` until model-specific token pricing and usage accounting are wired in.
