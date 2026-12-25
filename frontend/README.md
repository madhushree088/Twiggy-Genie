# Twiggy Genie Frontend

Responsive React frontend for the existing Twiggy Genie FastAPI backend. It uses Vite, React Router, Tailwind CSS, Fetch, and Lucide icons. The UI calls the existing backend contracts and does not implement ordering or dietary decisions in place of backend validation.

## Run locally

1. Start the existing backend using its current setup.
2. Copy `.env.example` to `.env` and set `VITE_API_BASE_URL` if the backend is not at `http://127.0.0.1:8000`.
3. Install and start:

   ```sh
   npm install
   npm run dev
   ```

4. Open the Vite URL. Register or log in with an account. New accounts are sent to food-profile setup; returning users see their saved profile and continue to discovery. The backend stores Argon2 password hashes and only a hash of each bearer token. The token stays in `sessionStorage`, never in the URL.

Run frontend unit tests with `npm test`. Build with `npm run build`; preview the build with `npm run preview`.

## Database setup

The backend uses PostgreSQL. For an existing database, run the table setup script once after updating the backend; it adds missing profile and preference-memory columns without dropping existing data:

```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.create_tables
```

## Deployment (Render + Vercel)

For Render:

- Root directory: `backend`
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn src.main:app --host 0.0.0.0 --port $PORT`
- Python version: 3.13.7, pinned by the repository-root `.python-version`

Configure these backend environment variable names in the Render service settings. `DATABASE_URL` is preferred; alternatively, configure `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, and `DB_NAME`. Render supplies `PORT`.

- `DATABASE_URL`
- `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME` (fallback when `DATABASE_URL` is unset)
- `MCP_SERVER_URL`
- `GROQ_API_KEY`
- `GROQ_MODEL`
- `TOKEN_SECRET`
- `CORS_ORIGINS`

Keep secret values out of source control and documentation. `CORS_ORIGINS` accepts comma-separated, exact frontend origins; add the deployed Vercel origin. Localhost development origins remain allowed. Do not use wildcard origins.

For Vercel:

- Root directory: `frontend`
- Build command: `npm run build`
- Output directory: `dist`
- Frontend environment variable: `VITE_API_BASE_URL` (deployed backend base URL)

The included `vercel.json` rewrites client-side routes to the SPA entry point.

## Authentication and profile routes

- `POST /api/auth/register`, `POST /api/auth/login`
- `GET /api/auth/me`, `POST /api/auth/logout`
- `PUT /api/profile` (requires a valid bearer token)
- `PUT /api/profile/preferences` (requires a valid bearer token)
- `POST /api/eval/token` remains available for competition evaluation

Genie remembers explicitly stated favorite cuisines, favorite dishes, spice preferences, and other food preferences on each user's profile. Users can review and edit these values on the profile page; chat updates them when preferences are clearly shared or corrected. Preference memory is only a recommendation hint and never changes mandatory diet or allergen restrictions.

The browser sends passwords only to the backend over the API; it does not persist passwords or secret keys. Backend authentication is required for account, profile, chat, cart, and order operations.

## Backend routes used

- `GET /api/me`
- `GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}/menu`
- `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}`
- `POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders/{order_id}/track`, `GET /api/orders/{order_id}/track/stream`, `POST /api/orders/{order_id}/cancel`
- `POST /api/agent/chat`, `POST /api/agent/chat/stream`

Restaurant price filters use the backend's integer price bands from 1 through 5. Checkout uses the confirmation ID returned by the backend preview. A separate button press is required to place an order, with an extra checkbox when the backend flags a total above ₹2,000.

## Current API limitations represented in the UI

- There is no order-history route, so the order page shows orders created in the current browser session only.
- The API does not supply dish ratings or a delivery address. The UI does not invent these values.
- Live tracking emits simulator status updates over SSE; it does not provide GPS or driver location.
- Food photography is illustrative. Menu names, prices, labels, allergens, prep times, restaurant data and totals come from the backend.

No Gemini, database, or other service key is used by the frontend. Agent model credentials remain in the existing backend environment.
