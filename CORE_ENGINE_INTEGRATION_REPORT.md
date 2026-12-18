# PART PULSE core-engine integration report

Prepared on the `core-engine` branch before any shared API, database schema, dependency, or frontend changes. This report describes the current starter Flask API and the existing testing frontend; it does not claim that engine-only helpers are already integrated into routes.

## Integration summary

- The existing React/Vite frontend remains unchanged and is retained as a testing interface.
- `backend/app.py` imports `plans` from `backend/engine.py`. Its current routes call the existing engine APIs for search, order validation, and return replanning.
- No shared API routes, API contract, database schema/migrations, dependency manifests, or frontend files were modified.
- The engine has no persistent machine/BOM/discovery/approval/recovery-case tables. SQLite reservation helpers require the documented target `parts` and `reservations` tables, which the starter app does not create.
- Search results preserve the original `plans` and `hidden` top-level keys, the original plan keys, and unverified source record keys. New planner response fields are additive. Private values in potential-source records are redacted; this intentionally changes those values to avoid disclosing counts, specs, price, or evidence.

## Existing testing frontend API usage

The current testing UI is `frontend/src/main.jsx`. All requests use same-origin `/api/` paths and Flask cookie sessions.

| Endpoint | Request | Current response / frontend use |
|---|---|---|
| `POST /api/login` | JSON `{ "name": string, "password": string }` | `{ "user": string }`; establishes session. |
| `POST /api/register` | JSON `{ "name": string, "password": string }` | `{ "message": string }`; creates pending demo account. |
| `POST /api/logout` | No fields required; UI sends `{}` | `{ "ok": true }`; clears session. |
| `GET /api/dashboard` | No body | `{ user, inventory: [], orders: [], ranking: [], pending: [] }`; frontend renders account inventory, orders, acceptance-count ranking, and admin pending approvals. |
| `POST /api/approve` | JSON `{ "name": string }` | `{ "ok": true }`; demo admin approval. |
| `POST /api/search` | JSON `{ "part": string, "rate"?: number, "excluded"?: number[] }` | `{ plans, hidden, primary, backups, baseline, rejected, no_safe_plan }`. Each plan retains `{ kind, source, replacement, hours, cost }` and may include compatibility, cost breakdown, approval requirements, donor protection, and savings evidence. Frontend consumes `plans` and `hidden`. |
| `POST /api/confirm` | JSON `{ "id": number, "evidence": string }` | `{ "ok": true }`; demo owner evidence confirmation. |
| `POST /api/order` | JSON `{ "part": string, "source": number, "replacement": number \| null, "engineer_approved": boolean }` | `{ "id": number }`; frontend submits the selected search plan. |
| `POST /api/order/<id>/status` | JSON `{ "status": "dispatched" \| "delivered" \| "accepted" \| "return requested" }` | Usually `{ "ok": true }`; on a return request, `{ "recovery": <search result>, "refund": "demo review pending" }`. |
| `GET /api/order/<id>/chat` | No body | JSON array of `{ id, order_id, sender, body }`. |
| `POST /api/order/<id>/chat` | JSON `{ "body": string }` | JSON array of messages after insert. |

These are existing starter routes, not new target routes. Authentication, authorization, error responses, and state transitions remain those currently implemented in `backend/app.py`.

## Engine features connected to this frontend

1. **Direct and conditional rescue search:** `POST /api/search` calls `plans(...)`; current seeded examples are `BR6205`, `BELT-A`, and potential `PUMP-X`.
2. **Compatibility:** search applies the engine's default required model (`part`). The UI does not currently collect required technical specs or show detailed mismatch/unknown explanations.
3. **Hidden-source discovery:** search returns unverified matching rows under `hidden`; the UI displays company/machine context and labels them as not yet available. The engine's verified machine/BOM discovery and discovery-response helpers are not called by current routes.
4. **Donor protection and rescue chains:** search may return `conditional chain` entries. The UI offers the same selection control as direct plans. The current order route does not persist separate donor/replacement approvals and does not use the engine's dispatch gate.
5. **Reservations:** no reservation endpoint is connected. The existing order route directly decrements JSON stock. The `reserve_plan`, `expire_reservations`, and `cancel_reservations` helpers are engine-only and require the target schema.
6. **Alternative recovery:** a return request calls `plans` excluding the failed source and displays returned plans. There is no separate delivery/inspection failure event, refund workflow, notification, or persisted recovery case.
7. **Identification:** no current frontend route or screen calls `identify_candidates`/`identify_from_text`; there is no image upload or OCR route.

## Testing-frontend functionality to preserve or consciously transfer

The final marketplace frontend should check for equivalents to these currently available testing workflows; this report does not imply they are missing from the application branch:

- Demo sign-in/registration and logout.
- Private dashboard inventory, order list, ranking display, and admin approval queue.
- Emergency part search with downtime rate and direct/conditional plan selection.
- Explicit engineer-approval confirmation before the UI enables order submission.
- Inventory passport fields and owner evidence confirmation for potential inventory.
- Seller dispatch/delivery and buyer acceptance/return actions.
- Return-triggered alternative search that excludes the failed source.
- Buyer/seller order chat with polling and message entry.

The current UI is a testing/demo surface, not a production integration template. In particular, its single engineer checkbox is not a substitute for persisted, independent company approvals.

## Database schema and dependencies

- **Current demo database:** `users`, `stock(id, data JSON)`, `orders`, `messages`, and `ratings`, created by `backend/app.py`.
- **Target schema:** documented in `DATABASE_SCHEMA.md`; not migrated. It includes `machines`, `bom_components`, `parts`, `discovery_requests`, `recovery_cases`, `plans`, `approvals`, `reservations`, and linked `orders`.
- **Reservation helper contract:** `parts(id, quantity, reserve)` and `reservations(id, plan_id, part_id, quantity, expires_at, status)`. Integrate only after schema/migration ownership and transaction behavior are coordinated.
- **Declared backend dependency:** Flask only (`backend/requirements.txt`). Core engine additions use Python standard-library modules.
- **OCR/fuzzy dependencies:** no `pytesseract`, Tesseract executable, or RapidFuzz was detected in the current environment. Pillow is present locally but is not declared as a backend dependency. Image OCR must not be reported as available until the OCR runtime and upload route are implemented and tested.
- **Frontend dependencies:** React, React DOM, and Vite are declared in `frontend/package.json`. No frontend files or manifests were changed for this task.

## API/schema integration conflicts and decisions needed

1. Coordinate whether the application will consume the engine's additive `/api/search` fields or adapt them in `app.py`; keep `plans` and `hidden` stable.
2. Decide the private-data policy for potential-source results. The engine retains record keys for UI compatibility but redacts private values; frontend must not depend on hidden `qty`, `reserve`, `specs`, `price`, or `evidence`.
3. The current `orders` table cannot represent independent linked orders or replenishment fulfillment. Coordinate target migration ownership before implementing rescue-chain lifecycle persistence.
4. The current JSON-stock order path bypasses reservation helpers and dispatch approvals. Do not claim double-booking protection or chain safety at the API boundary until that route is migrated and tested.
5. Agree on the API shape for structured identification/spec requirements and image upload before adding `/api/identify`; no such route is currently available.
6. Keep OCR, notifications, logistics, physical inspection, payments, and external verification clearly marked as unavailable/demo integrations until actually implemented.

## Startup and sample integration requests (Windows PowerShell)

Start Flask in one terminal:

```powershell
Set-Location C:\Users\mdhar\PART-PULSE\backend
python -m pip install -r requirements.txt
python app.py
```

In another terminal:

```powershell
Set-Location C:\Users\mdhar\PART-PULSE\frontend
npm install
npm run dev
```

Use a persistent PowerShell web session so the Flask session cookie is retained:

```powershell
$session = New-Object Microsoft.PowerShell.Commands.WebRequestSession
$base = 'http://127.0.0.1:5000/api'
$json = @{ name = 'Factory A'; password = 'demo1234' } | ConvertTo-Json
Invoke-RestMethod "$base/login" -Method Post -WebSession $session -ContentType 'application/json' -Body $json
```

Search the current synthetic BR6205 inventory:

```powershell
$search = @{ part = 'BR6205'; rate = 1000; excluded = @() } | ConvertTo-Json
$plans = Invoke-RestMethod "$base/search" -Method Post -WebSession $session -ContentType 'application/json' -Body $search
$plans | ConvertTo-Json -Depth 8
```

Reserve/order request supported by the **current demo API** (select an actual `source` and optional `replacement` from the search result):

```powershell
$order = @{
    part = 'BR6205'
    source = 2
    replacement = $null
    engineer_approved = $true
} | ConvertTo-Json
Invoke-RestMethod "$base/order" -Method Post -WebSession $session -ContentType 'application/json' -Body $order
```

The route name `/api/order` is legacy: it directly decrements stock and returns an order ID; it does not call the durable reservation helpers or implement real payment.

## Validation and modified files

- Core test command: `Set-Location C:\Users\mdhar\PART-PULSE\backend; python -m unittest discover -s tests -v`.
- API route smoke check: temporary SQLite database; login, search result parsing, and legacy order selection. Do not use the demo database for integration tests.
- Modified for engine/integration preparation: `backend/engine.py`, `backend/tests/test_engine.py`, `CORE_IMPLEMENTATION_STATUS.md`, and this report.
- No application/frontend, shared API contract, schema/migration, or dependency file changed.
