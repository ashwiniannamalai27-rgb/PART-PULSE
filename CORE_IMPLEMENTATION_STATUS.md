# Core implementation status

## Branch and scope

- Branch verified: `core-engine`.
- Ownership followed: changes are limited to `backend/engine.py`, its core tests, and this status document. `backend/app.py`, migrations/schema documentation, API contract, dependencies, and frontend were not changed because they are shared or owned by the application branch.
- The target documents describe requirements; the original starter was a small planner with no durable lifecycle implementation.

## Prioritized implementation checklist

- [x] Strict required-specification comparison; mismatches and unknown values are distinct, and compatibility always requires engineer approval.
- [x] Direct and conditional replacement plan generation with donor minimum-reserve, criticality, consent, replacement surplus, compatibility, maintenance, and replenishment-window checks.
- [x] Feasible/rejected plan explanations, itemized cost, primary/backups, explicit direct-only baseline, and estimated savings against that baseline.
- [x] Potential machine/BOM discovery gated on a verified BOM, inactive machine status, and owner permission.
- [x] Discovery replies and hidden-component confirmation cannot make a component orderable without evidence, inspection, compatibility, and owner approval.
- [x] Potential search results retain the starter's record keys and unverified-status inclusion, but redact private stock counts, specifications, prices, and evidence values.
- [x] Per-role approvals and replacement reservation gate for conditional-chain dispatch.
- [x] SQLite transaction helpers for atomic multi-item reservations, minimum-reserve protection, plan-level idempotency, expiry, and idempotent cancellation.
- [x] Failure replanning excludes the failed source and requires fresh approval; post-dispatch failures flag donor risk.
- [x] Text-based fuzzy identification with confidence/evidence and manual-identification fallback when extracted OCR text is empty.
- [x] Structured identifier matching across part, model number, machine model, and technical-specification text; no-match inputs require manual identification.
- [x] Conditional-chain cancellation guidance distinguishes pre-dispatch reservation release from post-dispatch donor-risk handling.
- [ ] Integrate the helpers into Flask routes and enforce the same checks at order/dispatch boundaries.
- [ ] Add/coordinate persistent schema and migration ownership for machines, BOM, recovery cases, approvals, reservations, linked orders, and audit history.
- [ ] Persist independent approvals and linked order/fulfillment transitions; handle supplier cancellation before/after dispatch and release only physically releasable stock.
- [ ] Add real OCR adapter and image upload flow. Tesseract/photo recognition is not implemented or simulated.
- [ ] Add notification delivery and connect failure events (failed delivery, failed inspection, return) to automatic replanning.

## Feature status

### Completed and tested in the core module

- Compatibility requires all requested specifications to be known and equal; mandatory mismatches and unknowns are separately reported.
- Direct plans exclude buyer-owned stock, unavailable/reserved stock, and unverified stock.
- Conditional plans require donor consent, a safe replenishment time window, compatible replacement stock above its reserve, and an eligible donor replacement path. Donor transfers that cannot be safely replenished are rejected with reasons.
- Cost totals include part, transport, downtime, and additional costs. The comparison baseline is the least-cost feasible direct-only plan with the same cost formula. Savings are not reported when no direct baseline exists.
- Missing/invalid ETA and price values are rejected rather than silently treated as zero; planned maintenance deadlines are checked against replenishment timing.
- Machine-to-component candidates are potential only. Discovery responders and confirmation helpers preserve the non-orderable state until required evidence and approvals are complete.
- Reservation primitives target the documented SQLite `parts` and `reservations` tables, reserve all requested items in one `BEGIN IMMEDIATE` transaction, and reject oversubscription. Retry with the same plan/items/expiry is idempotent.
- Replanning excludes the failed supplier and does not create an order automatically.

### Partial / not integrated

- Functions exist for fuzzy text identification, extracted-text matching, and manual fallback. The application has no identification API, image pipeline, OCR engine, or human confirmation flow.
- Engine functions return independent approval requirements and check dispatch readiness, but approvals are not persisted and the current application does not invoke these checks.
- Reservation expiry/cancellation helpers only change reservation state. Callers must transition dispatched reservations out of `reserved`; physical stock quantity is intentionally not incremented/decremented by these helpers.
- Machine/BOM discovery currently consumes caller-provided records; the database tables and targeted-request API are not implemented.
- `replan_after_failure` produces a replacement proposal and notification-required flag. No event handler, notification service, or fresh-approval API exists.

### Simulated / explicitly absent

- No OCR, photo recognition, network delivery, notifications, industrial inspection, or physical availability is simulated by the engine.
- Dataset records in the existing Flask application are synthetic demo data only. This prototype is not certified or suitable for real industrial decisions.

## API and integration notes

- No API contract or Flask route was changed in this branch.
- `backend/app.py` currently returns the engine result directly from `POST /api/search`. The engine result retains the starter's `plans` and `hidden` keys and legacy plan fields, with additive `primary`, `backups`, `baseline`, `rejected`, and `no_safe_plan` keys. Potential hidden-source objects retain original record keys while redacting sensitive values. Coordinate and document these response additions with Developer 2 before integration.
- The existing `/api/order` route still performs its own stock decrement and does not persist reservations, validate full requested specifications, or independently record participating-company approvals. Do not treat engine-level tests as proof that the current API enforces the new guarantees.
- The SQLite reservation helpers require the documented target columns: `parts(id, quantity, reserve)` and `reservations(id, plan_id, part_id, quantity, expires_at, status)`. Integrate only after migration ownership/schema coordination.

## Modified files

- `backend/engine.py` — core identification, compatibility, discovery, donor protection, planning, approval gates, cancellation/failure replanning, and reservation helpers.
- `backend/tests/test_engine.py` — focused core behavior and SQLite concurrency/expiry tests.
- `CORE_IMPLEMENTATION_STATUS.md` — implementation checklist and handoff status.
- `CORE_ENGINE_INTEGRATION_REPORT.md` — frontend/API mapping, integration constraints, and Windows startup/request examples.

## Test results

- `cd backend; python -m unittest discover -s tests -v` — **26 tests passed**.
- `python -m py_compile backend\engine.py backend\tests\test_engine.py` — passed.
- `git diff --check` — passed.
- The first test invocation from repository root selected an unrelated globally installed `tests` package; rerunning from `backend` used the project suite correctly.

## Integration instructions for Developer 2

1. Coordinate migration/schema ownership before creating or modifying any tables. The reservation helpers use the documented target schema and do not create migrations.
2. Coordinate and document the additive `/api/search` response fields and privacy-limited `hidden` entries before frontend consumption.
3. Wire identification and discovery routes only after authorization, evidence persistence, and company privacy rules are decided.
4. On plan reservation, require engineer/buyer/supplier approval; for a chain, persist both supplier approvals and reserve replacement stock before permitting donor dispatch.
5. Transition a reservation out of `reserved` at dispatch. On pre-dispatch cancellation, release it; after dispatch, preserve the physical commitment and flag donor risk.
6. On supplier cancellation, delivery failure, inspection failure, or return, invoke replanning with the failed source excluded; present alternatives for fresh approval and never create a replacement order automatically.
7. Keep OCR, notifications, payment, logistics, and all external checks clearly labeled as unavailable/demo integrations until implemented.
