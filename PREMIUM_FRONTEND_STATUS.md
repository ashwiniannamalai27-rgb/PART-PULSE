# Premium frontend status

## Marketplace purchase workflow

The purchase preview provides separate actions for **Submit Purchase Request** and **Open Recovery Workspace**.

- Purchase requests use the existing `POST /api/purchase-requests` endpoint, with the selected part ID, quantity, machine model and delivery address.
- The UI displays the returned request ID, status and server note, disables repeat submission while pending, and keeps API errors visible in the preview.
- The recovery action opens the emergency workspace with the selected part and entered machine model prefilled.
- Suppliers see incoming requests in Orders and can approve or reject them through the existing purchase-response endpoint.
- Order details show quantity, machine model and delivery address. Existing actions continue from supplier approval through demo payment, dispatch, OTP receipt, inspection and acceptance.
- Closing order details now clears the selected detail as well as the selection, so the modal closes reliably.

The frontend does not reserve stock or mark a request successful itself. Server-side approval remains responsible for confirming stock above the supplier reserve and recording the reservation. The marketplace purchase-request endpoint does not expose an independent automated compatibility verdict; the UI instructs the buyer and supplier to confirm fit before payment. Emergency recovery continues to use the planner and its compatibility/approval safeguards.

## Design and assets

The existing Industrial Luxury redesign, local industrial imagery, image mapping, hero carousel, favicon and responsive styling are preserved. No new dependency was added.

## Verification

- Backend command: `python -m unittest discover -s tests -v` from `backend/` — **50 tests passed** (24 application, 26 core engine).
- Frontend command: `npm run build` from `frontend/` — **passed**.
- `git diff --check` — **passed**.
- `git diff HEAD -- backend` — **no output**.
- Isolated-database browser walkthrough — **passed**:
  - Factory A submitted BR6205 (quantity 1, machine model and delivery address included).
  - The API-created request appeared in the buyer's orders and Factory C's supplier orders.
  - Factory C approved it; the server returned the order as reserved.
  - Buyer confirmed demo payment; supplier assigned delivery; buyer confirmed the OTP; buyer accepted after inspection.
  - The order reached `accepted` and its demo payment reached `settled`.
  - The recovery action opened the emergency workspace with BR6205 and the entered machine model prefilled.
- The integration environment's Vite port 5173 was already occupied; verification used a separate Vite port and an isolated temporary database.

## Remaining verification and limitations

- Real payments, delivery and OTP remain demo-only.
- Marketplace direct purchase does not provide an automated compatibility decision. Do not treat listing details or illustrative photos as compatibility evidence; confirm fit before payment. The existing recovery planner's compatibility checks remain intact.
- Production build reports the existing large JavaScript chunk warning (about 798 KB minified, 227 KB gzip) and Lucide module-level directive warnings.
- Browser verification covered the tested purchase path, not every responsive viewport or all unrelated application workflows.
