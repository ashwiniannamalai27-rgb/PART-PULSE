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

    def _create_reserved_order(self, buyer_client, seller_client, reason_otp=True):
        self.login(buyer_client)
        created = buyer_client.post("/api/recovery/cases", json={"part_model": "BR6205", "downtime_rate": 1000})
        case_id = created.get_json()["id"]
        search = buyer_client.post(f"/api/recovery/cases/{case_id}/search", json={}).get_json()
        direct = next(plan for plan in search["plans"] if plan["kind"] == "direct")
        self.assertEqual(buyer_client.post(f"/api/plans/{direct['id']}/approve",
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


if __name__ == "__main__":
    unittest.main()
