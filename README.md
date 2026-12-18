# PART PULSE starter prototype
Run backend: cd backend; python -m pip install -r requirements.txt; python app.py. In another terminal: cd frontend; npm install; npm run dev. Open Vite URL. Demo accounts Factory A, Factory B, Factory C, Repair Shop, admin; password demo1234. Search BR6205 for direct and conditional plans; PUMP-X for hidden source; BELT-A for direct. Reset by stopping server and deleting backend/demo.db.
## Limitations
Local demo only. No real payments, GST, GPS, OTP, delivery-person identity, OCR, photo recognition, inventory import, full compatibility specs, physical machine knowledge graph, independent chain approvals, linked replacement fulfillment, reservation expiry, refund settlement, or production security. Chat is buyer/seller polling, not assigned courier. Chain reserves both quantities but does not fulfill replenishment. Acceptance counts are a proxy, not explicit recommendations. Do not use for actual industrial decisions. Hidden source confirmation is a simplified owner evidence entry. Frontend dependencies have not been installed or browser-tested here.
## Work split
Antigravity: own backend/engine.py and core tests; implement missing donor commitments, verified specs, expiry, linked orders and failure handling. OpenCode: own frontend and ordinary routes; implement inventory import, passport, courier roles, delivery evidence and UI. Coordinate changes to app.py before editing. Keep API paths stable or document changes. Never commit demo.db or secrets.

## Application branch setup (current implementation)

Backend (Python 3.11+, Flask):

```powershell
cd backend
py -3 -m pip install -r requirements.txt
py -3 app.py
```

Frontend (Node 20+, Vite dev server proxies `/api` to Flask):

```powershell
cd frontend
npm install
npm run dev
```

Optional integrations: `openpyxl` enables `.xlsx` import (CSV works without it); `pytesseract` plus a system Tesseract installation enables paper-image OCR. If unavailable, the UI returns a clear error and rows can be entered manually. Excel/OCR rows always remain staged until human review. Set `SECRET_KEY` in the environment for anything beyond a local demo. Set `PART_PULSE_DB` to use an alternate SQLite file. Never commit `demo.db`, uploaded files or credentials.

Demo accounts: Factory A, Factory B, Factory C, Repair Shop, admin, Engineer Demo and Courier Demo; password `demo1234`. New registrations are pending admin approval. `APPLICATION_IMPLEMENTATION_STATUS.md` lists completed, simulated and pending features.

## Master documentation (read before development)
This updated package contains the original starter source plus the complete target specification. It is NOT full implementation. Read REQUIREMENTS.md, WORKFLOW.md, DATABASE_SCHEMA.md, API_CONTRACT.md, AGENTS.md, ANTIGRAVITY_TASKS.md, OPENCODE_TASKS.md and TEST_CASES.md. Target schema and routes require implementation; do not assume they exist. Both developers clone the same repository, branch from the same commit, coordinate shared migrations and app.py, then merge and test. Run core tests with `cd backend` and `python -m unittest discover -s tests`.
