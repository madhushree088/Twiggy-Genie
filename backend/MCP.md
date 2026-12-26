# Twiggy Genie MCP server

The backend serves the MCP Streamable HTTP endpoint at `http://127.0.0.1:8000/mcp`. It uses the official MCP Python SDK (`mcp` 2.4.x). The MCP server exposes these authenticated tools:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

`get_menu` preserves the existing `restaurant_id` menu lookup. To search dishes directly, pass `dish_query`; results are scoped to the authenticated user's profile city, include only open restaurants, apply diet and allergen rules, and return exact variants with restaurant names and prices. An optional `restaurant_id` may narrow the dish search by restaurant name or ID.

All tool calls require the existing Twiggy Genie bearer token in the `Authorization` header. The token selects the authenticated user for each operation; cart and order access uses the same ownership checks as the REST APIs. `place_order` accepts only an unexpired, unused confirmation ID from that user's `preview_order` result.

## Start the backend

From the `backend` directory, install requirements and run FastAPI:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn src.main:app --reload --host 127.0.0.1 --port 8000
```

The backend loads `DATABASE_URL` from `backend/.env`. Create it from `.env.example` and set the local PostgreSQL connection details first.

## Obtain a test bearer token

In another PowerShell terminal:

```powershell
$body = @{ diet = "veg"; allergens = @(); city = "Bengaluru"; budget = 500 } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/eval/token" -ContentType "application/json" -Body $body).token
```

The token endpoint creates a fresh user and profile. Treat the returned token as a secret.

## Connect MCP Inspector

Start the Inspector with `npx @modelcontextprotocol/inspector`, connect to `http://127.0.0.1:8000/mcp` using Streamable HTTP, and set this request header:

```text
Authorization: Bearer <token>
```

Use the `$token` value from the PowerShell request above. The Inspector can discover the eight tools and invoke them using their generated input and output schemas.
