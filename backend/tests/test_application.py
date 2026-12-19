import io
import os
import tempfile
import unittest

# Use an isolated database before importing the application modules.
_db_file = tempfile.NamedTemporaryFile(prefix="partpulse-test-", suffix=".db", delete=False)
_db_file.close()
os.environ["PART_PULSE_DB"] = _db_file.name

from app import app  # noqa: E402
from schema import connect  # noqa: E402


class ApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)
        cls.app = app

    def setUp(self):
        self.client = self.app.test_client()

    def login(self, client, name="Factory A", password="demo1234"):
        response = client.post("/api/auth/login", json={"name": name, "password": password})
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def company_id(self, name):
        with connect() as conn:
            return conn.execute("SELECT id FROM companies WHERE name=?", (name,)).fetchone()["id"]

    def test_registration_pending_and_admin_approval(self):
        registration = self.client.post("/api/auth/register", json={
            "company_name": "Test Factory D", "business_type": "factory", "gstin": "DEMOGST-D",
            "representative": "Test Rep", "email": "d@example.test", "phone": "00000", "password": "strongpass123",
        })
        self.assertEqual(registration.status_code, 201, registration.get_json())
        denied = self.app.test_client().post("/api/auth/login", json={"name": "Test Factory D", "password": "strongpass123"})
        self.assertEqual(denied.status_code, 403)
        admin = self.app.test_client(); self.login(admin, "admin")
        cid = self.company_id("Test Factory D")
        approved = admin.post(f"/api/admin/companies/{cid}/decision", json={"decision": "approve"})
        self.assertEqual(approved.status_code, 200)
        allowed = self.app.test_client().post("/api/auth/login", json={"name": "Test Factory D", "password": "strongpass123"})
        self.assertEqual(allowed.status_code, 200)

    def test_company_data_isolation(self):
        self.login(self.client, "Factory A")
        created = self.client.post("/api/recovery/cases", json={"part_model": "BR6205", "downtime_rate": 1000})
        self.assertEqual(created.status_code, 201)
        case_id = created.get_json()["id"]
        other = self.app.test_client(); self.login(other, "Factory B")
        self.assertEqual(other.get(f"/api/recovery/cases/{case_id}/plans").status_code, 403)

    def test_inventory_owned_only_and_passport_unknowns(self):
        seller = self.app.test_client(); self.login(seller, "Factory C")
        created = seller.post("/api/inventory", json={"model": "TEST-ISO", "quantity": 3, "reserve": 1, "price": 100})
        self.assertEqual(created.status_code, 201)
        part_id = created.get_json()["id"]
        self.login(self.client, "Factory A")
        self.assertEqual(self.client.put(f"/api/inventory/{part_id}", json={"quantity": 0}).status_code, 404)
        passport = self.client.get(f"/api/parts/{part_id}/passport")
        self.assertEqual(passport.status_code, 200)
        fields = passport.get_json()["passport"]
        self.assertIn("manufacture_date", fields["unknown_fields"])
        self.assertNotIn("quantity", fields)
        self.assertNotIn("reserve", fields)

    def test_public_marketplace_and_company_profiles_are_sanitized(self):
        response = self.client.get("/api/catalogue")
        self.assertEqual(response.status_code, 200, response.get_json())
        parts = response.get_json()["parts"]
        self.assertTrue(parts)
        self.assertTrue(all(part["available"] for part in parts))
        self.assertTrue(all("quantity" not in part and "reserve" not in part for part in parts))
        self.assertTrue(all("evidence" not in part and "source" not in part for part in parts))

        companies = self.client.get("/api/companies")
        self.assertEqual(companies.status_code, 200)
        company = next(item for item in companies.get_json()["companies"] if item["name"] == "Factory C")
        profile = self.client.get(f"/api/companies/{company['id']}")
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.get_json()["company"]["name"], "Factory C")
        self.assertTrue(profile.get_json()["parts"])

        hidden = self.client.get("/api/catalogue?part=PUMP-X")
        self.assertEqual(hidden.status_code, 200)
        self.assertEqual(hidden.get_json()["parts"], [])

    def test_emergency_search_plans_and_hidden_sources(self):
        self.login(self.client)
        created = self.client.post("/api/recovery/cases", json={"part_model": "BR6205", "downtime_rate": 1000})
        case_id = created.get_json()["id"]
        result = self.client.post(f"/api/recovery/cases/{case_id}/search", json={})
        self.assertEqual(result.status_code, 200, result.get_json())
        data = result.get_json()
        kinds = {plan["kind"] for plan in data["plans"]}
        self.assertIn("direct", kinds)
        self.assertIn("conditional chain", kinds)
        hidden_case = self.client.post("/api/recovery/cases", json={"part_model": "PUMP-X", "downtime_rate": 1000})
        hidden = self.client.post(f"/api/recovery/cases/{hidden_case.get_json()['id']}/search", json={}).get_json()
        self.assertTrue(hidden["hidden"])
        self.assertIn("physical confirmation", hidden["hidden"][0]["note"].lower())
        chain = self.client.get(f"/api/recovery/cases/{case_id}/chain")
        self.assertEqual(chain.status_code, 200)
        self.assertTrue(chain.get_json()["chains"])

    def admin_client(self):
        client = self.app.test_client()
        self.login(client, "admin")
        return client

    def _create_reserved_order(self, buyer_client, seller_client, reason_otp=True):
        self.login(buyer_client)
        admin = self.admin_client()
        created = buyer_client.post("/api/recovery/cases", json={"part_model": "BR6205", "downtime_rate": 1000})
        case_id = created.get_json()["id"]
        search = buyer_client.post(f"/api/recovery/cases/{case_id}/search", json={}).get_json()
        direct = next(plan for plan in search["plans"] if plan["kind"] == "direct")
        self.assertEqual(admin.post(f"/api/plans/{direct['id']}/approve",
                                    json={"decision": "approve", "role": "engineer"}).status_code, 200)
        self.assertEqual(buyer_client.post(f"/api/plans/{direct['id']}/reserve", json={}).status_code, 200)
        ordered = buyer_client.post("/api/orders", json={"plan_id": direct["id"], "engineer_approved": True})
        self.assertEqual(ordered.status_code, 201, ordered.get_json())
        order_id = ordered.get_json()["id"]
        self.assertEqual(buyer_client.post(f"/api/orders/{order_id}/payment", json={"action": "confirm"}).status_code, 200)
        self.login(seller_client, "Factory C")
        shipment = seller_client.post(f"/api/orders/{order_id}/shipment", json={
            "courier_name": "Courier Demo", "packaging": "sealed carton", "pre_dispatch_evidence": "photo checked",
            "charges": 100, "eta": "2 hours", "seal_id": "SEAL-TEST",
        })
        self.assertEqual(shipment.status_code, 201, shipment.get_json())
        otp = shipment.get_json()["otp_demo"] if reason_otp else "000000"
        return order_id, otp

    def test_payment_delivery_otp_chat_acceptance(self):
        seller = self.app.test_client()
        order_id, otp = self._create_reserved_order(self.client, seller)
        bad = self.client.post(f"/api/orders/{order_id}/receipt", json={"otp": "000000"})
        if otp == "000000":
            # Extremely unlikely; regenerate a wrong OTP so the assertion remains meaningful.
            bad = self.client.post(f"/api/orders/{order_id}/receipt", json={"otp": "999999"})
        self.assertEqual(bad.status_code, 400)
        chat = self.client.post(f"/api/orders/{order_id}/chat", json={"body": "Gate 2, security desk"})
        self.assertEqual(chat.status_code, 200)
        self.assertEqual(self.client.post(f"/api/orders/{order_id}/receipt", json={"otp": otp}).status_code, 200)
        closed = self.client.post(f"/api/orders/{order_id}/chat", json={"body": "after delivery"})
        self.assertEqual(closed.status_code, 409)
        accepted = self.client.post(f"/api/orders/{order_id}/inspection", json={"accepted": True, "rating": 5})
        self.assertEqual(accepted.status_code, 200)
        payments = self.client.get(f"/api/orders/{order_id}/payments").get_json()["payments"]
        self.assertTrue(any(p["status"] == "settled" for p in payments))

    def test_unauthorized_order_access(self):
        seller = self.app.test_client()
        order_id, _ = self._create_reserved_order(self.client, seller)
        intruder = self.app.test_client(); self.login(intruder, "Factory B")
        self.assertEqual(intruder.get(f"/api/orders/{order_id}").status_code, 403)
        self.assertEqual(intruder.get(f"/api/orders/{order_id}/chat").status_code, 403)

    def test_return_triggers_replan_without_auto_order(self):
        seller = self.app.test_client()
        order_id, otp = self._create_reserved_order(self.client, seller)
        self.assertEqual(self.client.post(f"/api/orders/{order_id}/receipt", json={"otp": otp}).status_code, 200)
        result = self.client.post(f"/api/orders/{order_id}/return", json={
            "reason": "incompatible", "evidence": "inspection photo shows wrong voltage",
        })
        self.assertEqual(result.status_code, 200, result.get_json())
        data = result.get_json()
        self.assertIsNotNone(data["replan_case_id"])
        self.assertIn("fresh buyer approval", data["note"].lower())
        with connect() as conn:
            orders = conn.execute("SELECT COUNT(*) n FROM orders WHERE case_id=?", (data["replan_case_id"],)).fetchone()["n"]
        self.assertEqual(orders, 0)

    def test_excel_import_staged_until_reviewed(self):
        self.login(self.client, "Factory B")
        csv_data = "model,quantity,reserve,price,condition\nCSV-TEST,6,2,250,new\n"
        upload = self.client.post("/api/import", data={"source": "excel", "file": (io.BytesIO(csv_data.encode()), "stock.csv")},
                                  content_type="multipart/form-data")
        self.assertEqual(upload.status_code, 201, upload.get_json())
        row_id = upload.get_json()["ids"][0]
        rows = self.client.get("/api/import").get_json()["rows"]
        self.assertTrue(any(row["id"] == row_id and row["status"] == "staged" for row in rows))
        reviewed = self.client.post(f"/api/import/{row_id}/review", json={
            "decision": "approve", "reviewed": {"model": "CSV-TEST", "quantity": 6, "reserve": 2, "price": 250, "condition": "new"},
        })
        self.assertEqual(reviewed.status_code, 200)
        catalogue = self.client.get("/api/catalogue?part=CSV-TEST").get_json()["parts"]
        self.assertTrue(any(part["model"] == "CSV-TEST" for part in catalogue))

    def test_legacy_contract_aliases(self):
        legacy = self.app.test_client()
        self.assertEqual(legacy.post("/api/login", json={"name": "Factory A", "password": "demo1234"}).status_code, 200)
        search = legacy.post("/api/search", json={"part": "BR6205", "rate": 1000})
        self.assertEqual(search.status_code, 200)
        plan = search.get_json()["plans"][0]
        ordered = legacy.post("/api/order", json={
            "part": "BR6205", "source": plan["source"], "replacement": plan["replacement"], "engineer_approved": True,
        })
        self.assertEqual(ordered.status_code, 200, ordered.get_json())
        order_id = ordered.get_json()["id"]
        self.assertEqual(legacy.get(f"/api/order/{order_id}/chat").status_code, 200)
        self.assertEqual(legacy.post(f"/api/order/{order_id}/chat", json={"body": "Gate 1"}).status_code, 200)

    def test_admin_authorization_and_ranking(self):
        self.login(self.client)
        self.assertEqual(self.client.get("/api/admin/audit").status_code, 403)
        self.login(self.client, "admin")
        self.assertEqual(self.client.get("/api/admin/audit").status_code, 200)
        ranking = self.client.get("/api/ranking")
        self.assertEqual(ranking.status_code, 200)
        self.assertTrue(ranking.get_json()["ranking"])
        self.assertIn("verified customer events only", ranking.get_json()["note"].lower())


    def _restore_quantity(self, part_id, quantity):
        with connect() as conn:
            conn.execute("UPDATE parts SET quantity=? WHERE id=?", (quantity, part_id))
            conn.commit()

    def _restore_part_state(self, part_id, status, evidence):
        with connect() as conn:
            conn.execute("UPDATE parts SET status=?,evidence=? WHERE id=?", (status, evidence, part_id))
            conn.commit()

    def _restore_machine_permission(self, machine_id, permission):
        with connect() as conn:
            conn.execute("UPDATE machines SET owner_permission=? WHERE id=?", (permission, machine_id))
            conn.commit()

    def test_company_profile_and_machine_changes_are_persistent_and_scoped(self):
        owner = self.app.test_client()
        self.login(owner, "Factory C")
        company_id = self.company_id("Factory C")
        updated = owner.put("/api/company/profile", json={
            "business_type": "precision manufacturer",
            "manufactured_products": ["industrial motors", "gear assemblies"],
            "industrial_use_cases": ["pump systems", "conveyor lines"],
        })
        self.assertEqual(updated.status_code, 200, updated.get_json())
        public = self.client.get(f"/api/companies/{company_id}").get_json()["company"]
        self.assertEqual(public["manufactured_products"], ["industrial motors", "gear assemblies"])
        self.assertEqual(public["industrial_use_cases"], ["pump systems", "conveyor lines"])

        created = owner.post("/api/machines", json={"model": "TEST-MACHINE", "status": "active"})
        self.assertEqual(created.status_code, 201)
        machine_id = created.get_json()["id"]
        intruder = self.app.test_client()
        self.login(intruder, "Factory A")
        self.assertEqual(intruder.put(f"/api/machines/{machine_id}", json={"status": "retired"}).status_code, 404)
        self.assertEqual(owner.put(f"/api/machines/{machine_id}", json={
            "status": "retired", "owner_permission": "approved",
        }).status_code, 200)
        self.assertEqual(owner.delete(f"/api/machines/{machine_id}").get_json()["status"], "retired")

    def test_marketplace_purchase_request_requires_supplier_approval_then_fulfills(self):
        buyer = self.app.test_client()
        seller = self.app.test_client()
        self.login(buyer, "Factory A")
        self.login(seller, "Factory C")
        part = next(p for p in self.client.get("/api/catalogue?part=BR6205").get_json()["parts"]
                    if p["company_name"] == "Factory C")
        with connect() as conn:
            initial_quantity = conn.execute("SELECT quantity FROM parts WHERE id=?", (part["id"],)).fetchone()["quantity"]
        self.addCleanup(self._restore_quantity, part["id"], initial_quantity)

        request = buyer.post("/api/purchase-requests", json={
            "part_id": part["id"], "quantity": 2, "machine_model": "CNC Lathe",
            "delivery_address": "Demo Plant 1",
        })
        self.assertEqual(request.status_code, 201, request.get_json())
        order_id = request.get_json()["id"]
        self.assertFalse(request.get_json()["reserved"])
        seller_orders = seller.get("/api/orders").get_json()["orders"]
        self.assertTrue(any(order["id"] == order_id and order["status"] == "purchase requested"
                            and order["quantity"] == 2 for order in seller_orders))
        with connect() as conn:
            self.assertEqual(conn.execute("SELECT quantity FROM parts WHERE id=?", (part["id"],)).fetchone()["quantity"],
                             initial_quantity)
        rejected = seller.post(f"/api/orders/{order_id}/purchase-response", json={"decision": "reject"})
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(buyer.get(f"/api/orders/{order_id}").get_json()["order"]["status"], "rejected")

        second = buyer.post("/api/purchase-requests", json={"part_id": part["id"], "quantity": 2})
        second_id = second.get_json()["id"]
        accepted = seller.post(f"/api/orders/{second_id}/purchase-response", json={"decision": "approve"})
        self.assertEqual(accepted.status_code, 200, accepted.get_json())
        with connect() as conn:
            self.assertEqual(conn.execute("SELECT quantity FROM parts WHERE id=?", (part["id"],)).fetchone()["quantity"],
                             initial_quantity - 2)
        self.assertEqual(buyer.post(f"/api/orders/{second_id}/payment", json={"action": "confirm"}).status_code, 200)
        shipment = seller.post(f"/api/orders/{second_id}/shipment", json={
            "courier_name": "Courier Demo", "packaging": "sealed", "pre_dispatch_evidence": "demo check",
            "charges": 0, "eta": "2 hours",
        })
        self.assertEqual(shipment.status_code, 201, shipment.get_json())
        self.assertEqual(buyer.post(f"/api/orders/{second_id}/receipt",
                                    json={"otp": shipment.get_json()["otp_demo"]}).status_code, 200)
        self.assertEqual(buyer.post(f"/api/orders/{second_id}/inspection",
                                    json={"accepted": True, "rating": 5}).status_code, 200)
        payments = buyer.get(f"/api/orders/{second_id}/payments").get_json()["payments"]
        self.assertTrue(any(payment["status"] == "settled" for payment in payments))

    def test_delivery_failure_replans_without_creating_replacement_order(self):
        seller = self.app.test_client()
        order_id, _ = self._create_reserved_order(self.client, seller)
        order = self.client.get(f"/api/orders/{order_id}").get_json()["order"]
        with connect() as conn:
            quantity = conn.execute("SELECT quantity FROM parts WHERE id=?", (order["source_part_id"],)).fetchone()["quantity"]
        self.addCleanup(self._restore_quantity, order["source_part_id"], quantity + 1)
        failed = seller.post(f"/api/orders/{order_id}/failure", json={"reason": "Courier could not reach the plant"})
        self.assertEqual(failed.status_code, 200, failed.get_json())
        self.assertTrue(failed.get_json()["replan_case_id"])
        self.assertFalse(failed.get_json()["donor_risk"])
        with connect() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) AS n FROM orders WHERE case_id=?",
                (failed.get_json()["replan_case_id"],),
            ).fetchone()["n"], 0)
        self.assertEqual(self.client.get(f"/api/orders/{order_id}").get_json()["order"]["status"], "delivery failed")

    def test_identification_uses_public_engine_candidates_and_manual_fallback(self):
        self.login(self.client)
        identified = self.client.post("/api/identify", json={"text": "BR6205 bearing model"})
        self.assertEqual(identified.status_code, 200, identified.get_json())
        candidate = next(item for item in identified.get_json()["candidates"] if item["model"] == "BR6205")
        self.assertTrue(candidate["requires_human_confirmation"])
        self.assertGreater(candidate["confidence"], 0.6)
        self.assertNotIn("id", candidate)
        self.assertNotIn("quantity", candidate)
        fallback = self.client.post("/api/identify", json={"text": "unrecognized component"})
        self.assertTrue(fallback.get_json()["manual_identification_required"])

    def test_expired_plan_reservation_cannot_be_ordered(self):
        buyer = self.app.test_client()
        self.login(buyer)
        admin = self.admin_client()
        case_id = buyer.post("/api/recovery/cases", json={"part_model": "BR6205"}).get_json()["id"]
        plans = buyer.post(f"/api/recovery/cases/{case_id}/search", json={}).get_json()["plans"]
        direct = next(plan for plan in plans if plan["kind"] == "direct")
        self.assertEqual(admin.post(f"/api/plans/{direct['id']}/approve",
                                    json={"decision": "approve", "role": "engineer"}).status_code, 200)
        self.assertEqual(buyer.post(f"/api/plans/{direct['id']}/reserve", json={}).status_code, 200)
        with connect() as conn:
            quantity = conn.execute("SELECT quantity FROM parts WHERE id=?", (direct["source"],)).fetchone()["quantity"]
        self.addCleanup(self._restore_quantity, direct["source"], quantity)
        supplier = self.app.test_client(); self.login(supplier, "Factory C")
        self.assertEqual(supplier.put(f"/api/inventory/{direct['source']}", json={"quantity": 2}).status_code, 409)
        with connect() as conn:
            conn.execute("UPDATE reservations SET expires_at='2000-01-01T00:00:00+00:00' WHERE plan_id=?",
                         (direct["id"],))
            conn.commit()
        ordered = buyer.post("/api/orders", json={"plan_id": direct["id"]})
        self.assertEqual(ordered.status_code, 409)
        with connect() as conn:
            self.assertEqual(conn.execute("SELECT quantity FROM parts WHERE id=?", (direct["source"],)).fetchone()["quantity"],
                             quantity)

    def test_pre_dispatch_chain_cancellation_restores_stock_once(self):
        buyer = self.app.test_client()
        self.login(buyer)
        admin = self.admin_client()
        donor = self.app.test_client(); self.login(donor, "Engineer Demo")
        replacement = self.app.test_client(); self.login(replacement, "Courier Demo")
        case_id = buyer.post("/api/recovery/cases", json={"part_model": "BR6205"}).get_json()["id"]
        plans = buyer.post(f"/api/recovery/cases/{case_id}/search", json={}).get_json()["plans"]
        chain = next(plan for plan in plans if plan["kind"] == "conditional chain")
        with connect() as conn:
            quantities = {
                part_id: conn.execute("SELECT quantity FROM parts WHERE id=?", (part_id,)).fetchone()["quantity"]
                for part_id in (chain["source"], chain["replacement"])
            }
        for part_id, quantity in quantities.items():
            self.addCleanup(self._restore_quantity, part_id, quantity)
        for client, role in ((admin, "engineer"), (donor, "donor"), (replacement, "replacement")):
            self.assertEqual(client.post(f"/api/plans/{chain['id']}/approve",
                                         json={"decision": "approve", "role": role}).status_code, 200)
        self.assertEqual(buyer.post(f"/api/plans/{chain['id']}/reserve", json={}).status_code, 200)
        created = buyer.post("/api/orders", json={"plan_id": chain["id"]})
        self.assertEqual(created.status_code, 201, created.get_json())
        for part_id, quantity in quantities.items():
            with connect() as conn:
                self.assertEqual(conn.execute("SELECT quantity FROM parts WHERE id=?", (part_id,)).fetchone()["quantity"],
                                 quantity - 1)
        self.assertEqual(buyer.post(f"/api/plans/{chain['id']}/cancel", json={}).status_code, 200)
        self.assertEqual(buyer.post(f"/api/plans/{chain['id']}/cancel", json={}).status_code, 200)
        for part_id, quantity in quantities.items():
            with connect() as conn:
                self.assertEqual(conn.execute("SELECT quantity FROM parts WHERE id=?", (part_id,)).fetchone()["quantity"],
                                 quantity)

    def test_machine_bom_discovery_requires_owner_inspection_and_engine_approval(self):
        buyer = self.app.test_client(); self.login(buyer)
        owner = self.app.test_client(); self.login(owner, "Repair Shop")
        engineer = self.app.test_client(); self.login(engineer, "Engineer Demo")
        with connect() as conn:
            machine = conn.execute("SELECT * FROM machines WHERE model='PUMP-X'").fetchone()
            part = conn.execute("SELECT * FROM parts WHERE model='PUMP-X' AND status='potential'").fetchone()
            source_company_id = part["company_id"]
            original_permission = machine["owner_permission"]
        self.addCleanup(self._restore_machine_permission, machine["id"], original_permission)
        self.addCleanup(self._restore_part_state, part["id"], part["status"], part["evidence"])
        self.assertEqual(owner.put(f"/api/machines/{machine['id']}", json={"owner_permission": "approved"}).status_code, 200)
        case_id = buyer.post("/api/recovery/cases", json={"part_model": "PUMP-X"}).get_json()["id"]
        result = buyer.post(f"/api/recovery/cases/{case_id}/search", json={}).get_json()
        self.assertTrue(any(str(lead["id"]).startswith("machine-") for lead in result["hidden"]))
        request = buyer.post("/api/discovery", json={
            "part_model": "PUMP-X", "source_company_id": source_company_id,
            "machine_id": machine["id"], "part_id": part["id"], "case_id": case_id,
        })
        request_id = request.get_json()["id"]
        self.assertEqual(owner.post(f"/api/discovery/{request_id}/respond", json={
            "response": "available", "evidence": "Owner reports component found",
        }).status_code, 200)
        incomplete = owner.post(f"/api/discovery/{request_id}/verify", json={
            "physical_evidence": "Inspection record 1", "inspection_passed": False, "owner_approved": True,
        })
        self.assertEqual(incomplete.status_code, 400)
        verified = owner.post(f"/api/discovery/{request_id}/verify", json={
            "physical_evidence": "Inspection record 1", "inspection_passed": True, "owner_approved": True,
        })
        self.assertEqual(verified.status_code, 200, verified.get_json())
        self.assertEqual(buyer.post(f"/api/discovery/{request_id}/approve", json={"decision": "approve"}).status_code, 403)
        approved = engineer.post(f"/api/discovery/{request_id}/approve", json={"decision": "approve"})
        self.assertEqual(approved.status_code, 200, approved.get_json())
        with connect() as conn:
            self.assertEqual(conn.execute("SELECT status FROM parts WHERE id=?", (part["id"],)).fetchone()["status"], "active")

    def test_approval_roles_are_enforced(self):
        buyer = self.app.test_client()
        self.login(buyer)
        admin = self.admin_client()
        created = buyer.post("/api/recovery/cases", json={"part_model": "BR6205", "downtime_rate": 1000})
        case_id = created.get_json()["id"]
        plans = buyer.post(f"/api/recovery/cases/{case_id}/search", json={}).get_json()["plans"]
        direct = next(plan for plan in plans if plan["kind"] == "direct")
        denied = buyer.post(f"/api/plans/{direct['id']}/approve", json={"decision": "approve", "role": "engineer"})
        self.assertEqual(denied.status_code, 403)
        approved = admin.post(f"/api/plans/{direct['id']}/approve", json={"decision": "approve", "role": "engineer"})
        self.assertEqual(approved.status_code, 200, approved.get_json())
        self.assertEqual(buyer.post(f"/api/plans/{direct['id']}/reserve", json={}).status_code, 200)
        self.assertEqual(buyer.post(f"/api/plans/{direct['id']}/cancel", json={}).status_code, 200)

    def test_chain_approval_roles_and_linked_replenishment(self):
        buyer = self.app.test_client()
        self.login(buyer)
        admin = self.admin_client()
        donor = self.app.test_client(); self.login(donor, "Engineer Demo")
        replacement = self.app.test_client(); self.login(replacement, "Courier Demo")
        created = buyer.post("/api/recovery/cases", json={"part_model": "BR6205", "downtime_rate": 1000})
        case_id = created.get_json()["id"]
        plans = buyer.post(f"/api/recovery/cases/{case_id}/search", json={}).get_json()["plans"]
        chain = next(plan for plan in plans if plan["kind"] == "conditional chain")
        with connect() as conn:
            source_company = conn.execute("SELECT company_id FROM parts WHERE id=?", (chain["source"],)).fetchone()["company_id"]
            source_qty = conn.execute("SELECT quantity FROM parts WHERE id=?", (chain["source"],)).fetchone()["quantity"]
            replacement_qty = conn.execute("SELECT quantity FROM parts WHERE id=?", (chain["replacement"],)).fetchone()["quantity"]
        self.addCleanup(self._restore_quantity, chain["source"], source_qty)
        self.addCleanup(self._restore_quantity, chain["replacement"], replacement_qty)
        early = buyer.post(f"/api/plans/{chain['id']}/reserve", json={})
        self.assertEqual(early.status_code, 400)
        self.assertIn("engineer approval", early.get_json()["error"].lower())
        self.assertEqual(admin.post(f"/api/plans/{chain['id']}/approve",
                                    json={"decision": "approve", "role": "engineer"}).status_code, 200)
        self.assertEqual(donor.post(f"/api/plans/{chain['id']}/approve",
                                    json={"decision": "approve", "role": "donor"}).status_code, 200)
        self.assertEqual(replacement.post(f"/api/plans/{chain['id']}/approve",
                                          json={"decision": "approve", "role": "replacement"}).status_code, 200)
        self.assertEqual(buyer.post(f"/api/plans/{chain['id']}/reserve", json={}).status_code, 200)
        ordered = buyer.post("/api/orders", json={"plan_id": chain["id"]})
        self.assertEqual(ordered.status_code, 201, ordered.get_json())
        linked_id = ordered.get_json()["linked_order_id"]
        self.assertTrue(linked_id)
        with connect() as conn:
            linked = conn.execute("SELECT * FROM orders WHERE id=?", (linked_id,)).fetchone()
            linked_buyer_company = conn.execute("SELECT company_id FROM users WHERE id=?", (linked["buyer_id"],)).fetchone()["company_id"]
            linked_seller_company = conn.execute("SELECT company_id FROM users WHERE id=?", (linked["seller_id"],)).fetchone()["company_id"]
            replacement_company = conn.execute("SELECT company_id FROM parts WHERE id=?", (chain["replacement"],)).fetchone()["company_id"]
        self.assertEqual(linked_buyer_company, source_company)
        self.assertEqual(linked_seller_company, replacement_company)
        self.assertEqual(linked["source_part_id"], chain["replacement"])
        self.assertEqual(buyer.post(f"/api/orders/{ordered.get_json()['id']}/payment",
                                    json={"action": "confirm"}).status_code, 200)
        donor_seller = self.app.test_client(); self.login(donor_seller, "Factory B")
        replacement_seller = self.app.test_client(); self.login(replacement_seller, "Factory C")
        early_dispatch = donor_seller.post(f"/api/orders/{ordered.get_json()['id']}/shipment", json={
            "courier_name": "Courier Demo", "packaging": "sealed", "pre_dispatch_evidence": "checked",
        })
        self.assertEqual(early_dispatch.status_code, 409)
        self.assertEqual(donor_seller.post(f"/api/orders/{linked_id}/payment",
                                           json={"action": "confirm"}).status_code, 200)
        replacement_dispatch = replacement_seller.post(f"/api/orders/{linked_id}/shipment", json={
            "courier_name": "Courier Demo", "packaging": "sealed", "pre_dispatch_evidence": "checked",
        })
        self.assertEqual(replacement_dispatch.status_code, 201, replacement_dispatch.get_json())
        donor_dispatch = donor_seller.post(f"/api/orders/{ordered.get_json()['id']}/shipment", json={
            "courier_name": "Courier Demo", "packaging": "sealed", "pre_dispatch_evidence": "checked",
        })
        self.assertEqual(donor_dispatch.status_code, 201, donor_dispatch.get_json())
        failure = replacement_seller.post(f"/api/orders/{linked_id}/failure", json={
            "reason": "Replacement shipment failed after donor dispatch",
        })
        self.assertEqual(failure.status_code, 200, failure.get_json())
        self.assertTrue(failure.get_json()["donor_risk"])

    def test_inspection_failure_auto_replans_and_closes_chat(self):
        seller = self.app.test_client()
        order_id, otp = self._create_reserved_order(self.client, seller)
        self.assertEqual(self.client.post(f"/api/orders/{order_id}/receipt", json={"otp": otp}).status_code, 200)
        failed = self.client.post(f"/api/orders/{order_id}/inspection", json={
            "accepted": False, "reason": "inspection failed", "evidence": "wrong voltage measured",
        })
        self.assertEqual(failed.status_code, 200, failed.get_json())
        self.assertTrue(failed.get_json()["replan_case_id"])
        duplicate = self.client.post(f"/api/orders/{order_id}/inspection", json={"accepted": False, "evidence": "again"})
        self.assertEqual(duplicate.status_code, 409)
        chat = self.client.get(f"/api/orders/{order_id}/chat")
        self.assertTrue(chat.get_json()["read_only"])
        self.assertEqual(self.client.post(f"/api/orders/{order_id}/chat", json={"body": "late"}).status_code, 409)

    def test_courier_delivery_list_chat_and_otp_visibility(self):
        seller = self.app.test_client()
        order_id, _ = self._create_reserved_order(self.client, seller)
        courier = self.app.test_client(); self.login(courier, "Courier Demo")
        visible = courier.get("/api/orders").get_json()["orders"]
        self.assertTrue(any(order["id"] == order_id for order in visible))
        self.assertEqual(courier.get(f"/api/orders/{order_id}/chat").status_code, 200)
        detail = courier.get(f"/api/orders/{order_id}").get_json()["order"]
        self.assertTrue(detail["shipment"]["otp_demo"])
        buyer_detail = self.client.get(f"/api/orders/{order_id}").get_json()["order"]
        self.assertNotIn("otp_demo", buyer_detail["shipment"])
        self.assertEqual(courier.post(f"/api/orders/{order_id}/tracking",
                                      json={"status": "delivered"}).status_code, 400)
        self.assertEqual(courier.post(f"/api/orders/{order_id}/tracking",
                                      json={"status": "in transit"}).status_code, 200)

    def test_admin_complaint_and_fraud_validation(self):
        admin = self.admin_client()
        missing_company = admin.post("/api/admin/complaints", json={"reason": "quality review"})
        self.assertEqual(missing_company.status_code, 400)
        complaint = admin.post("/api/admin/complaints", json={"company_id": self.company_id("Factory A"), "reason": "quality review"})
        self.assertEqual(complaint.status_code, 201, complaint.get_json())
        invalid_fraud = admin.post("/api/admin/fraud", json={"company_id": "not-a-number", "reason": "review"})
        self.assertEqual(invalid_fraud.status_code, 400)

    def test_invalid_query_inputs_return_400(self):
        self.login(self.client)
        self.assertEqual(self.client.get("/api/catalogue?min_price=abc").status_code, 400)
        discovery = self.client.post("/api/discovery", json={"part_model": "BR6205", "source_company_id": "abc"})
        self.assertEqual(discovery.status_code, 400)
        self.assertEqual(self.client.post("/api/admin/fraud", json={"company_id": 1, "reason": "x"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
