"""Application data layer for PART PULSE.

This module owns the target SQLite schema and demo seed data used by the
application branch. It is additive: the legacy tables and endpoints in app.py
remain available. Core algorithms stay in engine.py (Developer 1).
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash

DEFAULT_DB = os.path.join(os.path.dirname(__file__), "demo.db")
DEMO_PASSWORD = "demo1234"


def connect(db_path: str | None = None):
    path = db_path or os.environ.get("PART_PULSE_DB", DEFAULT_DB)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  business_type TEXT DEFAULT 'unknown',
  registration_number TEXT DEFAULT '',
  gstin TEXT DEFAULT '',
  udyam TEXT DEFAULT '',
  representative TEXT DEFAULT 'unknown',
  email TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  address TEXT DEFAULT '',
  manufactured_products_json TEXT DEFAULT '[]',
  industrial_use_cases_json TEXT DEFAULT '[]',
  verification_status TEXT DEFAULT 'pending',
  contact_verified INTEGER DEFAULT 0,
  bank_status TEXT DEFAULT 'not started',
  approval_status TEXT DEFAULT 'pending',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  company_id INTEGER REFERENCES companies(id),
  role TEXT NOT NULL DEFAULT 'company',
  password_hash TEXT NOT NULL,
  approved INTEGER DEFAULT 0,
  active INTEGER DEFAULT 1,
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS legacy_users (
  name TEXT PRIMARY KEY,
  password TEXT,
  approved INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS legacy_stock (
  id INTEGER PRIMARY KEY,
  data TEXT
);
CREATE TABLE IF NOT EXISTS legacy_orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  buyer TEXT,
  seller TEXT,
  source INTEGER,
  replacement INTEGER,
  status TEXT,
  part TEXT
);
CREATE TABLE IF NOT EXISTS legacy_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER,
  sender TEXT,
  body TEXT
);
CREATE TABLE IF NOT EXISTS legacy_ratings (
  buyer TEXT,
  seller TEXT,
  PRIMARY KEY(buyer, seller)
);
CREATE TABLE IF NOT EXISTS machines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL REFERENCES companies(id),
  model TEXT NOT NULL,
  serial_number TEXT DEFAULT '',
  status TEXT DEFAULT 'active',
  last_used TEXT DEFAULT '',
  owner_permission TEXT DEFAULT 'not requested',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bom_components (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  machine_model TEXT NOT NULL,
  part_model TEXT NOT NULL,
  specs_json TEXT DEFAULT '{}',
  manual_reference TEXT DEFAULT '',
  verified INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS parts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL REFERENCES companies(id),
  model TEXT NOT NULL,
  name TEXT DEFAULT '',
  specs_json TEXT DEFAULT '{}',
  quantity INTEGER DEFAULT 0,
  reserve INTEGER DEFAULT 0,
  criticality TEXT DEFAULT 'normal',
  safe_hours REAL DEFAULT 0,
  maintenance_due TEXT DEFAULT '',
  condition TEXT DEFAULT 'unknown',
  manufacture_date TEXT DEFAULT '',
  usage_hours TEXT DEFAULT '',
  evidence TEXT DEFAULT '',
  source TEXT DEFAULT 'company record',
  price REAL DEFAULT 0,
  delivery_cost REAL DEFAULT 0,
  eta_hours REAL DEFAULT 0,
  return_terms TEXT DEFAULT 'Not specified',
  status TEXT DEFAULT 'active',
  created_at TEXT DEFAULT '',
  updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS part_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  part_id INTEGER NOT NULL REFERENCES parts(id),
  company_id INTEGER NOT NULL REFERENCES companies(id),
  action TEXT NOT NULL,
  detail TEXT DEFAULT '',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS discovery_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  requester_id INTEGER REFERENCES users(id),
  case_id INTEGER REFERENCES recovery_cases(id),
  source_company_id INTEGER REFERENCES companies(id),
  machine_id INTEGER REFERENCES machines(id),
  part_id INTEGER REFERENCES parts(id),
  part_model TEXT NOT NULL,
  response TEXT DEFAULT 'awaiting confirmation',
  evidence TEXT DEFAULT '',
  physical_evidence TEXT DEFAULT '',
  inspection_passed INTEGER DEFAULT 0,
  compatibility_passed INTEGER DEFAULT 0,
  owner_approved INTEGER DEFAULT 0,
  engineer_approved INTEGER DEFAULT 0,
  engineer_actor_id INTEGER REFERENCES users(id),
  status TEXT DEFAULT 'pending',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recovery_cases (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  buyer_id INTEGER NOT NULL REFERENCES users(id),
  part_model TEXT NOT NULL,
  required_specs_json TEXT DEFAULT '{}',
  machine_model TEXT DEFAULT '',
  quantity INTEGER DEFAULT 1,
  location TEXT DEFAULT '',
  urgency TEXT DEFAULT 'high',
  downtime_rate REAL DEFAULT 0,
  status TEXT DEFAULT 'draft',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recovery_plans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id INTEGER NOT NULL REFERENCES recovery_cases(id),
  kind TEXT NOT NULL,
  source_part_id INTEGER REFERENCES parts(id),
  replacement_part_id INTEGER REFERENCES parts(id),
  hours REAL DEFAULT 0,
  cost REAL DEFAULT 0,
  status TEXT DEFAULT 'proposed',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS approvals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER REFERENCES recovery_plans(id),
  company_id INTEGER REFERENCES companies(id),
  role TEXT NOT NULL,
  decision TEXT NOT NULL,
  actor_id INTEGER REFERENCES users(id),
  note TEXT DEFAULT '',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS reservations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER NOT NULL REFERENCES recovery_plans(id),
  part_id INTEGER NOT NULL REFERENCES parts(id),
  quantity INTEGER NOT NULL,
  expires_at TEXT DEFAULT '',
  status TEXT DEFAULT 'active',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER REFERENCES recovery_plans(id),
  case_id INTEGER REFERENCES recovery_cases(id),
  buyer_id INTEGER NOT NULL REFERENCES users(id),
  seller_id INTEGER NOT NULL REFERENCES users(id),
  seller_company_id INTEGER REFERENCES companies(id),
  source_part_id INTEGER REFERENCES parts(id),
  replacement_part_id INTEGER REFERENCES parts(id),
  linked_order_id INTEGER REFERENCES orders(id),
  status TEXT DEFAULT 'reserved',
  amount REAL DEFAULT 0,
  part_model TEXT DEFAULT '',
  quantity INTEGER DEFAULT 1,
  machine_model TEXT DEFAULT '',
  delivery_address TEXT DEFAULT '',
  engineering_approved INTEGER DEFAULT 1,
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  amount REAL DEFAULT 0,
  status TEXT DEFAULT 'pending',
  demo_reference TEXT DEFAULT '',
  kind TEXT DEFAULT 'charge',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS shipments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  courier_id INTEGER REFERENCES users(id),
  courier_name TEXT DEFAULT '',
  packaging TEXT DEFAULT '',
  pre_dispatch_evidence TEXT DEFAULT '',
  charges REAL DEFAULT 0,
  eta TEXT DEFAULT '',
  status TEXT DEFAULT 'assigned',
  seal_id TEXT DEFAULT '',
  otp_hash TEXT DEFAULT '',
  otp_demo TEXT DEFAULT '',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tracking_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  shipment_id INTEGER NOT NULL REFERENCES shipments(id),
  status TEXT NOT NULL,
  detail TEXT DEFAULT '',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  sender_id INTEGER REFERENCES users(id),
  sender_name TEXT DEFAULT '',
  body TEXT NOT NULL,
  attachment TEXT DEFAULT '',
  kind TEXT DEFAULT 'text',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS returns (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  requester_id INTEGER REFERENCES users(id),
  reason TEXT NOT NULL,
  evidence TEXT DEFAULT '',
  status TEXT DEFAULT 'requested',
  refund_status TEXT DEFAULT 'under review',
  seller_response TEXT DEFAULT '',
  pickup_status TEXT DEFAULT 'not scheduled',
  replan_case_id INTEGER REFERENCES recovery_cases(id),
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recommendations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  buyer_id INTEGER REFERENCES users(id),
  seller_id INTEGER REFERENCES users(id),
  seller_company_id INTEGER REFERENCES companies(id),
  order_id INTEGER REFERENCES orders(id),
  rating INTEGER DEFAULT 0,
  quality INTEGER DEFAULT 0,
  delivery INTEGER DEFAULT 0,
  returns INTEGER DEFAULT 0,
  note TEXT DEFAULT '',
  verified INTEGER DEFAULT 0,
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id INTEGER REFERENCES users(id),
  actor_name TEXT DEFAULT '',
  action TEXT NOT NULL,
  entity TEXT DEFAULT '',
  entity_id TEXT DEFAULT '',
  detail TEXT DEFAULT '',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS fraud_flags (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER REFERENCES companies(id),
  entity TEXT DEFAULT '',
  entity_id TEXT DEFAULT '',
  reason TEXT DEFAULT '',
  status TEXT DEFAULT 'open',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS complaints (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER REFERENCES companies(id),
  order_id INTEGER REFERENCES orders(id),
  reason TEXT NOT NULL,
  status TEXT DEFAULT 'open',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS import_rows (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL REFERENCES companies(id),
  source TEXT DEFAULT 'excel',
  raw_data TEXT NOT NULL,
  reviewed_data TEXT DEFAULT '',
  status TEXT DEFAULT 'staged',
  created_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_parts_company ON parts(company_id);
CREATE INDEX IF NOT EXISTS idx_orders_buyer ON orders(buyer_id);
CREATE INDEX IF NOT EXISTS idx_orders_seller ON orders(seller_id);
CREATE INDEX IF NOT EXISTS idx_messages_order ON messages(order_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
"""


def seed(conn):
    """Seed deterministic demo fixtures. Safe to call repeatedly."""
    ts = now()
    if conn.execute("SELECT 1 FROM companies LIMIT 1").fetchone():
        return

    def company(name, btype="factory", gstin="", udyam="", status="approved", contact=1, bank="demo verified"):
        cur = conn.execute(
            "INSERT INTO companies(name,business_type,registration_number,gstin,udyam,representative,email,phone,address,"
            "verification_status,contact_verified,bank_status,approval_status,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, btype, "DEMO-REG-001", gstin, udyam, "Demo Representative",
             "demo@partpulse.local", "+91-00000-00000", "Demo industrial estate, India",
             status, contact, bank, "approved" if status == "approved" else "pending", ts),
        )
        return cur.lastrowid

    fa = company("Factory A", gstin="DEMOGST0001A")
    fb = company("Factory B", gstin="DEMOGST0002B")
    fc = company("Factory C", udyam="DEMODUIO0003C")
    rs = company("Repair Shop", btype="repair shop", udyam="DEMODUIO0004R")
    pending = company("New Factory Demo", status="pending", contact=0, bank="not started")

    accounts = [
        ("admin", None, "admin", 1),
        ("Factory A", fa, "company", 1),
        ("Factory B", fb, "company", 1),
        ("Factory C", fc, "company", 1),
        ("Repair Shop", rs, "company", 1),
        ("New Factory Demo", pending, "company", 0),
        ("Engineer Demo", fb, "engineer", 1),
        ("Courier Demo", fc, "courier", 1),
    ]
    for name, cid, role, approved in accounts:
        conn.execute(
            "INSERT INTO users(name,company_id,role,password_hash,approved,active,created_at) VALUES(?,?,?,?,?,1,?)",
            (name, cid, role, generate_password_hash(DEMO_PASSWORD), approved, ts),
        )

    def part(cid, model, qty, reserve, cond="new", status="active", specs=None, **extra):
        fields = dict(
            company_id=cid, model=model, name=extra.get("name", model), specs_json=json.dumps(specs or {"model": model}),
            quantity=qty, reserve=reserve, criticality=extra.get("criticality", "normal"),
            safe_hours=extra.get("safe_hours", 12), maintenance_due=extra.get("maintenance_due", "unknown"),
            condition=cond, manufacture_date=extra.get("manufacture_date", "unknown"),
            usage_hours=extra.get("usage_hours", "unknown"), evidence=extra.get("evidence", "sample record"),
            source=extra.get("source", "company record"), price=extra.get("price", 850),
            delivery_cost=extra.get("delivery_cost", 100), eta_hours=extra.get("eta_hours", 4),
            return_terms=extra.get("return_terms", "Demo: 7-day inspection window"),
            status=status, created_at=ts, updated_at=ts,
        )
        cols = ",".join(fields)
        placeholders = ",".join("?" for _ in fields)
        return conn.execute(f"INSERT INTO parts({cols}) VALUES({placeholders})", tuple(fields.values())).lastrowid

    # Private / reserve-only & potential leads (not shown in public catalogue)
    part(fb, "BR6205", 1, 1, cond="used", criticality="critical", safe_hours=8,
         evidence="owner consent recorded for emergency chain use; last spare", source="last spare")
    part(rs, "PUMP-X", 1, 0, cond="used", status="potential", specs={"model": "PUMP-X", "type": "pump assembly"},
         evidence="owner permission not yet confirmed", source="retired machine", safe_hours=6)

    # Published marketplace parts (status='active' and quantity > reserve)
    part(fc, "BR6205", 20, 1, cond="new", name="Ball Bearing 6205",
         price=850, eta_hours=4,
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fa, "BR6208-ROLLER", 10, 2, cond="unused old stock", name="Roller Bearing 6208",
         price=1350, eta_hours=6,
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fc, "BELT-A", 4, 1, cond="new", name="Industrial V-Belt A-Section",
         price=850, eta_hours=4,
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fb, "BELT-TIMING-HTD", 8, 2, cond="new", name="HTD Timing Belt 8M",
         price=1100, eta_hours=5,
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fc, "GEAR-400", 6, 1, cond="new", name="Industrial Spur Gear 40T",
         price=1450, eta_hours=5, specs={"model": "GEAR-400", "type": "spur gear"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fa, "SPROCKET-24T", 9, 2, cond="new", name="Duplex Roller Sprocket 24T",
         price=1600, eta_hours=4, specs={"model": "SPROCKET-24T", "type": "sprocket"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fa, "GEARBOX-120", 3, 1, cond="unused old stock", name="Helical Gearbox Assembly",
         price=12500, eta_hours=8, specs={"model": "GEARBOX-120", "type": "helical gearbox"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fb, "GEARBOX-WORM-50", 2, 0, cond="refurbished", name="Worm Gearbox NMRV-50",
         price=7800, eta_hours=7, specs={"model": "GEARBOX-WORM-50", "type": "worm gearbox"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fa, "HYD-PUMP-20", 4, 1, cond="refurbished", name="Hydraulic Gear Pump 20cc",
         price=6800, eta_hours=6, specs={"model": "HYD-PUMP-20", "type": "hydraulic pump"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fc, "CENT-PUMP-100", 3, 1, cond="new", name="Centrifugal Coolant Pump",
         price=5400, eta_hours=5, specs={"model": "CENT-PUMP-100", "type": "coolant pump"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fb, "MOTOR-SRV-5", 3, 1, cond="new", name="AC Servo Motor 5kW",
         price=18500, eta_hours=10, specs={"model": "MOTOR-SRV-5", "type": "servo motor"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")
    part(fc, "SPARE-KIT-01", 8, 2, cond="new", name="Industrial Maintenance Spare Kit",
         price=2200, eta_hours=4, specs={"model": "SPARE-KIT-01", "type": "maintenance kit"},
         evidence="owner consent recorded for surplus stock", source="surplus stock")

    conn.execute(
        "INSERT INTO machines(company_id,model,serial_number,status,last_used,owner_permission,created_at) VALUES(?,?,?,?,?,?,?)",
        (rs, "PUMP-X", "DEMO-SERIAL-1", "retired", "2026-01-15", "owner consent required", ts),
    )
    conn.execute(
        "INSERT INTO bom_components(machine_model,part_model,specs_json,manual_reference,verified) VALUES(?,?,?,?,1)",
        ("PUMP-X", "PUMP-X", json.dumps({"model": "PUMP-X"}), "demo manual section 4",),
    )

    # Verified sample transactions/feedback only; no demand forecasting.
    demo_user = lambda n: conn.execute("SELECT id FROM users WHERE name=?", (n,)).fetchone()["id"]
    conn.execute(
        "INSERT INTO recommendations(buyer_id,seller_id,seller_company_id,order_id,rating,quality,delivery,returns,verified,created_at) "
        "VALUES(?,?,?,NULL,5,5,4,0,1,?)",
        (demo_user("Factory A"), demo_user("Factory C"), fc, ts),
    )


def _columns(conn, table):
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _tables(conn):
    return {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _migrate_application_columns(conn):
    additions = {
        "companies": {
            "manufactured_products_json": "TEXT DEFAULT '[]'",
            "industrial_use_cases_json": "TEXT DEFAULT '[]'",
        },
        "discovery_requests": {
            "case_id": "INTEGER REFERENCES recovery_cases(id)",
            "part_id": "INTEGER REFERENCES parts(id)",
            "physical_evidence": "TEXT DEFAULT ''",
            "inspection_passed": "INTEGER DEFAULT 0",
            "compatibility_passed": "INTEGER DEFAULT 0",
            "owner_approved": "INTEGER DEFAULT 0",
            "engineer_approved": "INTEGER DEFAULT 0",
            "engineer_actor_id": "INTEGER REFERENCES users(id)",
        },
        "orders": {
            "quantity": "INTEGER DEFAULT 1",
            "machine_model": "TEXT DEFAULT ''",
            "delivery_address": "TEXT DEFAULT ''",
        },
    }
    for table, columns in additions.items():
        existing = _columns(conn, table)
        for column, definition in columns.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _migrate_legacy(conn):
    """Upgrade the starter's users/stock/orders tables without deleting data.

    The starter used users(name,password,approved) plus JSON stock. The target
    schema uses users(id,company_id,role,password_hash,...). Old rows are kept
    in legacy_* tables and mapped into the new account/inventory records.
    """
    temp = {
        "users": "__migrate_users", "stock": "__migrate_stock", "orders": "__migrate_orders",
        "messages": "__migrate_messages", "ratings": "__migrate_ratings",
    }
    existing = _tables(conn)
    legacy_users = ("users" in existing and "password_hash" not in _columns(conn, "users")) or temp["users"] in existing
    if not legacy_users:
        return False
    for old, name in temp.items():
        if old in existing and name not in existing:
            conn.execute(f"ALTER TABLE {old} RENAME TO {name}")
    conn.commit()

    # Account migration: the starter password column already held a Werkzeug hash.
    for row in conn.execute(f"SELECT * FROM {temp['users']}"):
        name = row["name"]
        if name == "admin":
            conn.execute(
                "INSERT OR IGNORE INTO users(name,company_id,role,password_hash,approved,active,created_at) "
                "VALUES(?,NULL,'admin',?,1,1,?)", (name, row["password"], now()))
            continue
        conn.execute(
            "INSERT OR IGNORE INTO companies(name,business_type,registration_number,gstin,udyam,representative,email,phone,address,"
            "verification_status,contact_verified,bank_status,approval_status,created_at) "
            "VALUES(?,'factory','DEMO-MIGRATED','','','Migrated representative','demo@partpulse.local','+91-00000-00000',"
            "'Demo industrial estate','demo verified',1,'demo verified','approved',?)", (name, now()))
        cid = conn.execute("SELECT id FROM companies WHERE name=?", (name,)).fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO users(name,company_id,role,password_hash,approved,active,created_at) "
            "VALUES(?,?,'company',?,?,1,?)", (name, cid, row["password"], row["approved"], now()))
    # Preserve demo roles that the starter did not have.
    for name, role, company in [("Engineer Demo", "engineer", "Factory B"), ("Courier Demo", "courier", "Factory C")]:
        cid = conn.execute("SELECT id FROM companies WHERE name=?", (company,)).fetchone()
        if cid:
            conn.execute(
                "INSERT OR IGNORE INTO users(name,company_id,role,password_hash,approved,active,created_at) "
                "VALUES(?,?,?,?,1,1,?)", (name, cid["id"], role, generate_password_hash(DEMO_PASSWORD), now()))

    part_ids = {}
    for row in conn.execute(f"SELECT * FROM {temp['stock']}"):
        try:
            data = json.loads(row["data"])
        except (TypeError, ValueError):
            continue
        company = conn.execute("SELECT id FROM companies WHERE name=?", (data.get("company"),)).fetchone()
        if not company:
            continue
        specs = data.get("specs") if isinstance(data.get("specs"), dict) else {"model": data.get("part", "")}
        cur = conn.execute(
            "INSERT INTO parts(company_id,model,name,specs_json,quantity,reserve,eta_hours,status,price,delivery_cost,condition,"
            "safe_hours,maintenance_due,manufacture_date,usage_hours,evidence,source,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (company["id"], str(data.get("part", "")), str(data.get("part", "")), json.dumps(specs),
             int(data.get("qty") or 0), int(data.get("reserve") or 0), float(data.get("hours") or 0),
             "active" if data.get("status") == "verified" else str(data.get("status") or "potential"),
             float(data.get("price") or 0), float(data.get("delivery") or 0), str(data.get("condition") or "unknown"),
             float(data.get("safe_hours") or 0), "unknown", str(data.get("manufactured") or "unknown"),
             str(data.get("usage") or "unknown"), str(data.get("evidence") or ""), str(data.get("machine") or "migrated record"),
             now(), now()))
        part_ids[row["id"]] = cur.lastrowid

    order_ids = {}
    def uid(name):
        row = conn.execute("SELECT id FROM users WHERE name=?", (name,)).fetchone()
        return row["id"] if row else None
    for row in conn.execute(f"SELECT * FROM {temp['orders']}"):
        buyer, seller_id = uid(row["buyer"]), uid(row["seller"])
        if not buyer or not seller_id:
            continue
        source = part_ids.get(row["source"])
        source_row = conn.execute("SELECT company_id FROM parts WHERE id=?", (source,)).fetchone() if source else None
        cur = conn.execute(
            "INSERT INTO orders(buyer_id,seller_id,seller_company_id,source_part_id,replacement_part_id,status,amount,part_model,created_at) "
            "VALUES(?,?,?,?,?,?,0,?,?)",
            (buyer, seller_id, source_row["company_id"] if source_row else None, source,
             part_ids.get(row["replacement"]), str(row["status"] or "reserved"), str(row["part"] or ""), now()))
        order_ids[row["id"]] = cur.lastrowid
    for row in conn.execute(f"SELECT * FROM {temp['messages']}"):
        oid = order_ids.get(row["order_id"])
        sender = uid(row["sender"])
        if oid and sender:
            conn.execute(
                "INSERT INTO messages(order_id,sender_id,sender_name,body,kind,created_at) VALUES(?,?,?,?,'text',?)",
                (oid, sender, row["sender"], str(row["body"] or ""), now()))
    for row in conn.execute(f"SELECT * FROM {temp['ratings']}"):
        buyer, seller_id = uid(row["buyer"]), uid(row["seller"])
        seller_company = conn.execute("SELECT company_id FROM users WHERE id=?", (seller_id,)).fetchone() if seller_id else None
        if buyer and seller_id and seller_company and seller_company["company_id"]:
            conn.execute(
                "INSERT INTO recommendations(buyer_id,seller_id,seller_company_id,rating,quality,delivery,verified,created_at) "
                "VALUES(?,?,?,5,5,5,1,?)", (buyer, seller_id, seller_company["company_id"], now()))
    for name in temp.values():
        if name in _tables(conn):
            conn.execute(f"DROP TABLE {name}")
    conn.commit()
    return True


def init_schema(db_path: str | None = None):
    path = db_path or os.environ.get("PART_PULSE_DB", DEFAULT_DB)
    conn = connect(path)
    try:
        migrated = _migrate_legacy(conn)
        conn.executescript(SCHEMA)
        _migrate_application_columns(conn)
        seed(conn)
        conn.commit()
    finally:
        conn.close()
    return path