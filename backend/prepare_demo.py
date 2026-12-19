"""Prepare an isolated, persistent PART PULSE recording database.

This script never uses backend/demo.db. It invokes the existing authenticated
API workflows for orders, payments, delivery, inspection, discovery and
recovery. Re-running it against the prepared database is safe and does not add
another set of fixtures. Delete only recording_demo.db to rebuild from scratch.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_RECORDING_DB = HERE / "recording_demo.db"
VERSION = 2


def database_path() -> Path:
    path = Path(os.environ.get("PART_PULSE_DB", str(DEFAULT_RECORDING_DB))).expanduser().resolve()
    protected = (HERE / "demo.db").resolve()
    if path == protected:
        raise SystemExit("Refusing to prepare the existing backend/demo.db. Use recording_demo.db instead.")
    if path.exists() and path.stat().st_size:
        try:
            with sqlite3.connect(path) as check:
                marker = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='_demo_setup'"
                ).fetchone()
        except sqlite3.Error as exc:
            raise SystemExit(f"Refusing to modify an unreadable database: {path} ({exc})") from exc
        if not marker:
            raise SystemExit(
                f"Refusing to modify an existing database without this script's marker: {path}. "
                "Choose a new recording_demo.db path."
            )
    os.environ["PART_PULSE_DB"] = str(path)
    return path


def check(response, expected=(200, 201)):
    if response.status_code not in expected:
        try:
            payload = response.get_json()
        except Exception:
            payload = response.get_data(as_text=True)
        raise RuntimeError(f"{response.request.method} {response.request.path}: "
                           f"HTTP {response.status_code}: {payload}")
    return response.get_json() or {}


def expect_status(response, expected_status: int, required_text: str):
    payload = response.get_json() or {}
    if response.status_code != expected_status or required_text.casefold() not in str(payload).casefold():
        raise RuntimeError(
            f"Expected HTTP {expected_status} containing {required_text!r}; "
            f"got HTTP {response.status_code}: {payload}"
        )
    return payload


def main() -> None:
    path = database_path()
    from app import app  # Import only after selecting the isolated DB.
    from schema import connect, init_schema

    init_schema(str(path))
    app.config.update(TESTING=True)
    with connect(str(path)) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS _demo_setup (version INTEGER PRIMARY KEY, prepared_at TEXT NOT NULL, report_json TEXT NOT NULL)"
        )
        prior = conn.execute("SELECT version,report_json FROM _demo_setup ORDER BY version DESC LIMIT 1").fetchone()
        if prior:
            if prior["version"] != VERSION:
                raise SystemExit(f"Demo database has preparation version {prior['version']}; expected {VERSION}.")
            print(f"Recording demo database already prepared (idempotent): {path}")
            print(json.dumps(json.loads(prior["report_json"]), indent=2))
            return

    def client_as(name: str):
        client = app.test_client()
        check(client.post("/api/auth/login", json={"name": name, "password": "demo1234"}))
        return client

    guest = app.test_client()
    buyer = client_as("Factory A")
    donor = client_as("Factory B")
    supplier = client_as("Factory C")
    repair = client_as("Repair Shop")
    engineer = client_as("Engineer Demo")
    courier = client_as("Courier Demo")
    admin = client_as("admin")

    report: dict[str, object] = {"database": str(path), "version": VERSION, "records": {}}

    # Apply the platform's existing admin verification workflow to the four
    # live demo businesses. Keep New Factory Demo pending for the admin screen.
    with connect(str(path)) as conn:
        verified_companies = list(conn.execute(
            "SELECT id,name FROM companies WHERE name IN ('Factory A','Factory B','Factory C','Repair Shop') ORDER BY name"
        ))
    for company in verified_companies:
        check(admin.post(f"/api/admin/companies/{company['id']}/decision", json={"decision": "approve"}))
    report["records"]["demo_verified_companies"] = [row["name"] for row in verified_companies]

    # Public company profiles are demo-verified by the existing seed. Add
    # representative capabilities through the normal company profile API.
    profiles = {
        "Factory A": {"business_type": "precision components manufacturer", "manufactured_products": ["CNC-machined housings", "pump assemblies"], "industrial_use_cases": ["CNC machining", "coolant circulation"]},
        "Factory B": {"business_type": "metal forming and assembly", "manufactured_products": ["press assemblies", "conveyor modules"], "industrial_use_cases": ["metal forming", "material handling"]},
        "Factory C": {"business_type": "industrial components supplier", "manufactured_products": ["bearings", "belts", "gears", "pump spares"], "industrial_use_cases": ["maintenance supply", "factory repair"]},
        "Repair Shop": {"business_type": "industrial repair shop", "manufactured_products": ["pump rebuilds", "bearing refurbishment"], "industrial_use_cases": ["pump repair", "condition inspection"]},
    }
    for account, profile in profiles.items():
        check(client_as(account).put("/api/company/profile", json=profile))

    # Machine registry entries are created/updated through the API. The retired
    # PUMP-X machine is permissioned as a potential lead, never as stock.
    for account, machine in [
        (buyer, {"model": "CNC-LATHE-450", "serial_number": "DEMO-FA-0450", "status": "under repair", "last_used": "2026-12-19", "owner_permission": "not requested"}),
        (donor, {"model": "PRESS-110", "serial_number": "DEMO-FB-0110", "status": "active", "last_used": "2026-12-18", "owner_permission": "approved"}),
        (supplier, {"model": "CONVEYOR-220", "serial_number": "DEMO-FC-0220", "status": "active", "last_used": "2026-12-19", "owner_permission": "approved"}),
    ]:
        check(account.post("/api/machines", json=machine))
    repair_machines = check(repair.get("/api/machines"))["machines"]
    pump_machine = next(row for row in repair_machines if row["model"] == "PUMP-X")
    check(repair.put(f"/api/machines/{pump_machine['id']}", json={
        "status": "retired", "owner_permission": "approved", "last_used": "2026-01-15",
    }))

    # Upgrade existing seed listings with meaningful passport specifications
    # through owned-inventory endpoints; no new public stats are fabricated.
    passport_specs = {
        "BR6205": {"model": "BR6205", "type": "deep-groove ball bearing", "bore_mm": 25, "outer_diameter_mm": 52, "width_mm": 15, "seal": "2RS"},
        "BR6208-ROLLER": {"model": "BR6208-ROLLER", "type": "roller bearing", "bore_mm": 40, "outer_diameter_mm": 80, "width_mm": 18},
        "BELT-A": {"model": "BELT-A", "type": "V-belt", "section": "A", "length_mm": 1016},
        "BELT-TIMING-HTD": {"model": "BELT-TIMING-HTD", "type": "timing belt", "pitch_mm": 8, "width_mm": 20},
        "GEAR-400": {"model": "GEAR-400", "type": "spur gear", "teeth": 40, "module_mm": 2},
        "SPROCKET-24T": {"model": "SPROCKET-24T", "type": "roller sprocket", "teeth": 24, "chain_series": "08B"},
        "GEARBOX-120": {"model": "GEARBOX-120", "type": "helical gearbox", "ratio": "20:1"},
        "GEARBOX-WORM-50": {"model": "GEARBOX-WORM-50", "type": "worm gearbox", "frame": "50"},
        "HYD-PUMP-20": {"model": "HYD-PUMP-20", "type": "hydraulic gear pump", "displacement_cc_rev": 20},
        "CENT-PUMP-100": {"model": "CENT-PUMP-100", "type": "centrifugal coolant pump", "flow_l_min": 100},
        "MOTOR-SRV-5": {"model": "MOTOR-SRV-5", "type": "AC servo motor", "power_kw": 5, "voltage_v": 415},
        "SPARE-KIT-01": {"model": "SPARE-KIT-01", "type": "maintenance spare kit"},
        "PUMP-X": {"model": "PUMP-X", "type": "pump assembly", "compatibility": "unknown until engineer review"},
    }
    owners = {"Factory A": client_as("Factory A"), "Factory B": donor, "Factory C": supplier, "Repair Shop": repair}
    for owner in owners.values():
        rows = check(owner.get("/api/inventory"))["parts"]
        for row in rows:
            if row["model"] not in passport_specs:
                continue
            spec = passport_specs[row["model"]]
            check(owner.put(f"/api/inventory/{row['id']}", json={
                "specs": spec,
                "manufacture_date": "2024-06-01" if row["condition"] == "new" else "unknown",
                "usage_hours": "0" if row["condition"] == "new" else "unknown",
                "evidence": "Synthetic demonstration inventory; not a physical inspection record",
                "return_terms": "Demo: request review within 7 days; no real-world warranty",
            }))

    # Additional Factory B alternate stock supports the failure/replanning demo.
    belt_response = check(donor.post("/api/inventory", json={
        "model": "BELT-A", "name": "V-Belt A-Section — Factory B alternate",
        "specs": passport_specs["BELT-A"], "quantity": 5, "reserve": 1,
        "condition": "new", "manufacture_date": "2025-03-01", "usage_hours": "0",
        "criticality": "normal", "safe_hours": 24, "maintenance_due": "unknown",
        "evidence": "Synthetic demo stock record", "source": "surplus stock",
        "price": 920, "delivery_cost": 120, "eta_hours": 6,
        "return_terms": "Demo: request review within 7 days", "status": "active",
    }))
    belt_part_b = belt_response["id"]
    report["records"]["factory_b_belt_a_part_id"] = belt_part_b
    protected_belt_response = check(donor.post("/api/inventory", json={
        "model": "BELT-A", "name": "V-Belt A-Section — protected donor spare",
        "specs": passport_specs["BELT-A"], "quantity": 1, "reserve": 1,
        "condition": "new", "manufacture_date": "2025-03-01", "usage_hours": "0",
        "criticality": "normal", "safe_hours": 24,
        "maintenance_due": "2026-12-25T12:00:00+00:00",
        "evidence": "Synthetic demo record; owner consent recorded for this conditional rescue",
        "source": "last spare", "price": 850, "delivery_cost": 100, "eta_hours": 4,
        "return_terms": "Demo: request review within 7 days", "status": "active",
    }))
    report["records"]["factory_b_protected_belt_part_id"] = protected_belt_response["id"]

    # Use existing part IDs from the seeded, published catalogue.
    catalogue = check(guest.get("/api/catalogue"))["parts"]
    def listing(model: str, company: str):
        return next(item for item in catalogue if item["model"] == model and item["company_name"] == company)

    bearing = listing("BR6205", "Factory C")
    belt_c = listing("BELT-A", "Factory C")
    report["records"]["search_parts"] = ["BR6205", "BELT-A", "PUMP-X", "BELT-TIMING-HTD"]

    def purchase(part_id: int, machine: str = "CNC-LATHE-450") -> int:
        return check(buyer.post("/api/purchase-requests", json={
            "part_id": part_id, "quantity": 1, "machine_model": machine,
            "delivery_address": "Demo Plant A, Bay 4",
        }), (201,))["id"]

    def supplier_respond(order_id: int, decision: str = "approve"):
        return check(supplier.post(f"/api/orders/{order_id}/purchase-response", json={"decision": decision}))

    def pay(order_id: int):
        return check(buyer.post(f"/api/orders/{order_id}/payment", json={"action": "confirm"}))

    def ship(order_id: int) -> dict:
        return check(supplier.post(f"/api/orders/{order_id}/shipment", json={
            "courier_name": "Courier Demo", "packaging": "sealed industrial carton",
            "pre_dispatch_evidence": "Synthetic demo seal and packaging check",
            "charges": 120, "eta": "4 hours", "seal_id": f"DEMO-SEAL-{order_id:04d}",
        }), (201,))

    def deliver_and_accept(order_id: int, otp: str):
        check(buyer.post(f"/api/orders/{order_id}/receipt", json={"otp": otp}))
        check(buyer.post(f"/api/orders/{order_id}/inspection", json={
            "accepted": True, "rating": 5,
        }))

    # Supplier-pending request and supplier-rejected request remain visible as
    # separate records in incoming/outgoing order histories.
    pending_request = purchase(bearing["id"])
    rejected_request = purchase(bearing["id"])
    supplier_respond(rejected_request, "reject")

    # Approved order awaiting payment.
    approved_unpaid = purchase(bearing["id"])
    supplier_respond(approved_unpaid)

    # Paid order awaiting dispatch.
    paid_undispatched = purchase(bearing["id"])
    supplier_respond(paid_undispatched)
    pay(paid_undispatched)

    # Shipment awaiting the buyer's simulated OTP.
    awaiting_otp = purchase(bearing["id"])
    supplier_respond(awaiting_otp)
    pay(awaiting_otp)
    otp_shipment = ship(awaiting_otp)

    # Completed order: supplier approval -> reservation/stock deduction -> demo
    # payment -> seller shipment -> OTP receipt -> buyer inspection/settlement.
    completed = purchase(bearing["id"])
    supplier_respond(completed)
    pay(completed)
    check(buyer.post(f"/api/orders/{completed}/chat", json={"body": "Demo: confirm receiving bay and seal ID."}))
    check(supplier.post(f"/api/orders/{completed}/chat", json={"body": "Demo: package sealed; Courier Demo assigned."}))
    completed_shipment = ship(completed)
    deliver_and_accept(completed, completed_shipment["otp_demo"])

    # Completed return/refund record uses the existing acceptance/return/review
    # APIs; the refund remains a ledger simulation, not money movement.
    returned = purchase(bearing["id"])
    supplier_respond(returned)
    pay(returned)
    return_shipment = ship(returned)
    check(buyer.post(f"/api/orders/{returned}/receipt", json={"otp": return_shipment["otp_demo"]}))
    return_result = check(buyer.post(f"/api/orders/{returned}/inspection", json={
        "accepted": False, "reason": "wrong fit reported in demo inspection",
        "evidence": "Synthetic evidence reference; no physical item inspected",
    }))
    return_rows = check(supplier.get("/api/returns"))["returns"]
    return_record = next(row for row in return_rows if row["order_id"] == returned)
    check(supplier.post(f"/api/returns/{return_record['id']}/seller-response", json={"decision": "accept"}))
    check(admin.post(f"/api/returns/{return_record['id']}/refund", json={}))

    # Failure demonstration: a different supplier's BELT-A shipment is failed
    # by the assigned courier; existing API starts a replan, excludes that item,
    # and does not create an automatic replacement order.
    failed = purchase(belt_c["id"], "CONVEYOR-220")
    supplier_respond(failed)
    pay(failed)
    failure_shipment = ship(failed)
    failed_result = check(courier.post(f"/api/orders/{failed}/failure", json={
        "reason": "Synthetic delivery route interruption — demonstration only",
    }))

    # A conditional BR6205 rescue plan is generated by the core planner from
    # Factory B's protected last spare plus Factory C's available replacement.
    rescue_case = check(buyer.post("/api/recovery/cases", json={
        "part_model": "BELT-A", "machine_model": "CONVEYOR-220",
        "quantity": 1, "location": "Demo Plant A, Bay 4", "urgency": "critical",
        "downtime_rate": 2400, "specs": {"model": "BELT-A"},
    }), (201,))["id"]
    rescue_search = check(buyer.post(f"/api/recovery/cases/{rescue_case}/search", json={}))
    conditional = next((p for p in rescue_search["plans"] if p["kind"] == "conditional chain"), None)
    if not conditional:
        raise RuntimeError(f"Core planner did not return the conditional chain: {rescue_search}")
    plan_id = conditional["id"]

    # Verify a second conditional chain through the order API. The donor
    # shipment must be rejected until the linked replacement leg is in transit;
    # cancellation then releases the reservations and restores stock.
    gate_case = check(buyer.post("/api/recovery/cases", json={
        "part_model": "BELT-A", "machine_model": "CONVEYOR-220",
        "quantity": 1, "location": "Demo Plant A, Bay 4", "urgency": "high",
        "downtime_rate": 1200, "specs": {"model": "BELT-A"},
    }), (201,))["id"]
    gate_search = check(buyer.post(f"/api/recovery/cases/{gate_case}/search", json={}))
    gate_plan = next((p for p in gate_search["plans"] if p["kind"] == "conditional chain"), None)
    if not gate_plan:
        raise RuntimeError(f"Core planner did not return a second chain for gate verification: {gate_search}")
    expect_status(buyer.post(f"/api/plans/{gate_plan['id']}/reserve", json={}), 400, "engineer approval")
    check(engineer.post(f"/api/plans/{gate_plan['id']}/approve", json={"decision": "approve", "role": "engineer", "note": "Demo compatibility review"}))
    check(donor.post(f"/api/plans/{gate_plan['id']}/approve", json={"decision": "approve", "role": "donor", "note": "Demo donor consent"}))
    check(supplier.post(f"/api/plans/{gate_plan['id']}/approve", json={"decision": "approve", "role": "replacement", "note": "Demo replenishment commitment"}))
    check(buyer.post(f"/api/plans/{gate_plan['id']}/reserve", json={}))
    gate_order = check(buyer.post("/api/orders", json={"plan_id": gate_plan["id"], "engineer_approved": True}), (201,))
    pay(gate_order["id"])
    expect_status(donor.post(f"/api/orders/{gate_order['id']}/shipment", json={
        "courier_name": "Courier Demo", "packaging": "sealed demo carton",
        "pre_dispatch_evidence": "Synthetic demo pre-dispatch record",
        "charges": 100, "eta": "4 hours",
    }), 409, "replacement is in transit")
    check(buyer.post(f"/api/plans/{gate_plan['id']}/cancel", json={}))

    check(engineer.post(f"/api/plans/{plan_id}/approve", json={"decision": "approve", "role": "engineer", "note": "Demo compatibility review"}))
    check(donor.post(f"/api/plans/{plan_id}/approve", json={"decision": "approve", "role": "donor", "note": "Demo donor consent; reserve protected"}))
    check(supplier.post(f"/api/plans/{plan_id}/approve", json={"decision": "approve", "role": "replacement", "note": "Demo replacement supply commitment"}))
    rescue_reservation = check(buyer.post(f"/api/plans/{plan_id}/reserve", json={}))

    # Hidden-source discovery: keep one request pending, one owner-confirmed and
    # awaiting engineer review, and complete a separate request through the
    # independent engineer endpoint. The active part is never required for the
    # pending lead and the remaining reserve stays available.
    pump = next(row for row in check(repair.get("/api/inventory"))["parts"] if row["model"] == "PUMP-X")
    # Repair Shop has only a potential listing, so it is intentionally absent
    # from the public supplier directory. Resolve its seeded ID internally.
    with connect(str(path)) as conn:
        repair_company_id = conn.execute(
            "SELECT id FROM companies WHERE name='Repair Shop'"
        ).fetchone()["id"]
    hidden_case = check(buyer.post("/api/recovery/cases", json={
        "part_model": "PUMP-X", "machine_model": "PUMP-X", "quantity": 1,
        "location": "Demo Plant A, Bay 4", "urgency": "high", "downtime_rate": 900,
        "specs": {"model": "PUMP-X"},
    }), (201,))["id"]
    hidden_search = check(buyer.post(f"/api/recovery/cases/{hidden_case}/search", json={}))
    if not hidden_search["hidden"]:
        raise RuntimeError(f"Core hidden discovery did not return a potential lead: {hidden_search}")

    def new_discovery():
        return check(buyer.post("/api/discovery", json={
            "part_model": "PUMP-X", "source_company_id": repair_company_id,
            "machine_id": pump_machine["id"], "part_id": pump["id"], "case_id": hidden_case,
        }), (201,))["id"]

    lead_pending = new_discovery()
    lead_needs_engineer = new_discovery()
    expect_status(repair.post(f"/api/discovery/{lead_pending}/verify", json={
        "part_id": pump["id"], "physical_evidence": "",
        "inspection_passed": False, "owner_approved": False,
    }), 400, "source must first report")
    check(repair.post(f"/api/discovery/{lead_needs_engineer}/respond", json={
        "response": "available", "evidence": "Owner reports a candidate assembly; inspection remains required",
    }))
    expect_status(engineer.post(f"/api/discovery/{lead_needs_engineer}/approve", json={"decision": "approve"}), 409, "owner verification")
    # Verify a third lead all the way through, then leave the second lead at the
    # engineer-approval boundary. This exercises the enforcement route.
    lead_completed = new_discovery()
    check(repair.post(f"/api/discovery/{lead_completed}/respond", json={
        "response": "available", "evidence": "Synthetic inventory record located for demo",
    }))
    physical_evidence = "Synthetic demo evidence reference; no physical inspection performed"
    check(repair.post(f"/api/discovery/{lead_completed}/verify", json={
        "part_id": pump["id"], "physical_evidence": physical_evidence,
        "inspection_passed": True, "owner_approved": True,
    }))
    check(engineer.post(f"/api/discovery/{lead_completed}/approve", json={"decision": "approve"}))
    check(repair.post(f"/api/discovery/{lead_needs_engineer}/verify", json={
        "part_id": pump["id"], "physical_evidence": physical_evidence,
        "inspection_passed": True, "owner_approved": True,
    }))

    # Read-after-write checks through authenticated endpoints.
    buyer_dashboard = check(buyer.get("/api/dashboard"))
    supplier_dashboard = check(supplier.get("/api/dashboard"))
    factory_a_orders = check(buyer.get("/api/orders"))["orders"]
    supplier_orders = check(supplier.get("/api/orders"))["orders"]
    checks = {
        "buyer_dashboard_orders": len(buyer_dashboard["orders"]),
        "buyer_dashboard_payments": len(buyer_dashboard["payments"]),
        "buyer_dashboard_shipments": len(buyer_dashboard["shipments"]),
        "buyer_dashboard_savings_demo": buyer_dashboard["metrics"]["savings"],
        "supplier_incoming_requests": sum(1 for row in supplier_orders if row["status"] == "purchase requested"),
        "recorded_request_stages": {
            "awaiting_supplier_approval": next(row["id"] for row in factory_a_orders if row["id"] == pending_request),
            "approved_awaiting_payment": next(row["id"] for row in factory_a_orders if row["id"] == approved_unpaid and row["status"] == "reserved"),
            "paid_awaiting_dispatch": next(row["id"] for row in factory_a_orders if row["id"] == paid_undispatched and row["status"] == "demo paid"),
            "shipment_awaiting_otp": next(row["id"] for row in factory_a_orders if row["id"] == awaiting_otp and row["status"] == "dispatched"),
            "completed_accepted": next(row["id"] for row in factory_a_orders if row["id"] == completed and row["status"] == "accepted"),
            "rejected_request": next(row["id"] for row in factory_a_orders if row["id"] == rejected_request and row["status"] == "rejected"),
            "demo_return_order": returned,
            "delivery_failure_order": failed,
        },
        "conditional_rescue": {"case_id": rescue_case, "plan_id": plan_id, "status": "reserved", "reservations": len(rescue_reservation["reservations"])},
        "discovery": {
            "case_id": hidden_case,
            "pending_verification_id": lead_pending,
            "awaiting_engineer_id": lead_needs_engineer,
            "verified_id": lead_completed,
        },
        "delivery_failure": {"replan_case_id": failed_result["replan_case_id"], "alternative_count": failed_result["alternatives"], "donor_risk": failed_result["donor_risk"]},
        "otp_demo_order_id": awaiting_otp,
        "otp_demo_value": otp_shipment["otp_demo"],
        "completed_shipment_id": completed_shipment["id"],
        "return_replan_case_id": return_result["replan_case_id"],
        "factory_b_belt_a_part_id": belt_part_b,
    }
    report["checks"] = checks
    report["accounts"] = ["Factory A", "Factory B", "Factory C", "Repair Shop", "Engineer Demo", "Courier Demo", "admin"]

    with connect(str(path)) as conn:
        conn.execute(
            "INSERT INTO _demo_setup(version,prepared_at,report_json) VALUES(?,?,?)",
            (VERSION, datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(report, sort_keys=True)),
        )
        conn.commit()
        counts = {}
        for table in ("companies", "users", "machines", "parts", "recovery_cases", "recovery_plans", "approvals", "reservations", "orders", "payments", "shipments", "tracking_events", "messages", "returns", "recommendations", "audit_logs", "discovery_requests", "part_history"):
            counts[table] = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]

    print(f"Prepared isolated PART PULSE recording database: {path}")
    print("The original backend/demo.db was not modified.")
    print(json.dumps({"counts": counts, **report}, indent=2))


if __name__ == "__main__":
    main()
