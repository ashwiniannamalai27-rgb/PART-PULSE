# PART PULSE local demo

Run the backend from `backend` with `python -m pip install -r requirements.txt` and `python app.py`. In another terminal, run `npm install` and `npm run dev` from `frontend`, then open the Vite URL. Demo accounts are Factory A, Factory B, Factory C, Repair Shop, admin, Engineer Demo and Courier Demo; password `demo1234`. Search BR6205 for direct and conditional plans, PUMP-X for a hidden source, and BELT-A for a direct plan.

To reset the default database, stop the backend and delete `backend/demo.db`. If `PART_PULSE_DB` is set, stop the backend and delete only that configured SQLite file.

## Limitations

This is a local demo, not an industrial system. Payments and refunds are ledger simulations; government/GST checks, contact OTP and delivery OTP are not external services; there is no GPS, verified courier identity, physical inspection, photo recognition, full compatibility dataset, complete machine knowledge graph, or production security. Text OCR is optional and requires Tesseract; it is unavailable in the current validation environment. Inventory imports are staged for human review, and hidden-source activation requires owner evidence plus separate engineer approval, but neither proves physical availability. Reservations are checked when actions occur; there is no background expiry scheduler. Chat is polling-based. Transport, replenishment and all external checks remain simulated. Do not use this prototype for actual industrial decisions.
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

Demo accounts: Factory A, Factory B, Factory C, Repair Shop, admin, Engineer Demo and Courier Demo; password `demo1234`. New registrations are pending admin approval. `APPLICATION_IMPLEMENTATION_STATUS.md` lists application-branch features. `FINAL_INTEGRATION_STATUS.md` records the merged integration, verified API behavior, test results and manual browser checklist.

## Master documentation (read before development)
This updated package contains the original starter source plus the complete target specification. It is NOT full implementation. Read REQUIREMENTS.md, WORKFLOW.md, DATABASE_SCHEMA.md, API_CONTRACT.md, AGENTS.md, ANTIGRAVITY_TASKS.md, OPENCODE_TASKS.md and TEST_CASES.md. Target schema and routes require implementation; do not assume they exist. Both developers clone the same repository, branch from the same commit, coordinate shared migrations and app.py, then merge and test. Run core tests with `cd backend` and `python -m unittest discover -s tests`.
