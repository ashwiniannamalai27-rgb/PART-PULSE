"""Application routes for PART PULSE.

Additive Flask blueprint for the application branch. Core intelligence stays in
engine.py; this module persists API results and implements ordinary workflows,
authorization and demo integrations.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from engine import (
    compatible,
    confirm_discovered_component,
    discover_machine_components,
    identify_candidates,
    identify_from_text,
    plans as core_plans,
)
from schema import connect, init_schema, now

init_schema()

api = Blueprint("application_api", __name__)

DEFAULT_UPLOAD_DIR = "/tmp/uploads" if os.environ.get("VERCEL") else os.path.join(os.path.dirname(__file__), "uploads")
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", DEFAULT_UPLOAD_DIR)
os.makedirs(UPLOAD_DIR, exist_ok=True)
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "csv", "xlsx", "xls"}
DEV_MOCKS = os.environ.get("PART_PULSE_DEV_MOCKS", "").lower() in {"1", "true", "yes"}
DEMO_LABEL = "Demo integration — no real external verification or payment"


def db():
    return connect()


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def error(message, code=400):
    return jsonify(error=message), code


def current_user(conn):
    name = session.get("user")
    if not name:
        return None
    return conn.execute("SELECT * FROM users WHERE name=? AND active=1", (name,)).fetchone()


def auth(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        conn = db()
        try:
            user = current_user(conn)
            if not user:
                return error("Login required", 401)
            return fn(conn, user, *args, **kwargs)
        finally:
            conn.close()
    return wrapped


def roles(*allowed):
    def decorator(fn):
        @wraps(fn)
        def wrapped(conn, user, *args, **kwargs):
            if user["role"] not in allowed and user["role"] != "admin":
                return error("Forbidden for this role", 403)
            return fn(conn, user, *args, **kwargs)
        return wrapped
    return decorator


def log(conn, user, action, entity="", entity_id="", detail=""):
    conn.execute(
        "INSERT INTO audit_logs(actor_id,actor_name,action,entity,entity_id,detail,created_at) VALUES(?,?,?,?,?,?,?)",
        (user["id"] if user else None, user["name"] if user else "system", action, entity, str(entity_id), str(detail)[:600], now()),
    )


def as_dict(row):
    return dict(row) if row is not None else None


def parse_json(value, default):
    try:
        parsed = json.loads(value or "")
        return parsed if isinstance(parsed, (dict, list)) else default
    except (ValueError, TypeError):
        return default


def string_list(value):
    values = value.splitlines() if isinstance(value, str) else value
    if not isinstance(values, list):
        return []
    result = []
    for item in values:
        for value in str(item or "").split(","):
            cleaned = value.strip()
            if cleaned and cleaned not in result:
                result.append(cleaned[:160])
    return result[:30]


def company_record(row):
    company = as_dict(row)
    if company:
        company["manufactured_products"] = parse_json(company.pop("manufactured_products_json", "[]"), [])
        company["industrial_use_cases"] = parse_json(company.pop("industrial_use_cases_json", "[]"), [])
    return company


def row_part(row):
    item = as_dict(row)
    if item:
        item["specs"] = parse_json(item.pop("specs_json", "{}"), {})
    return item


def engine_rows(conn, exclude_plan_id=None):
    """Shape stored parts for Developer 1's engine without mutating core code."""
    snapshot = now()
    return [dict(
        id=r["id"], company=r["company_name"], part=r["model"],
        qty=r["quantity"], reserve=r["reserve"], hours=r["eta_hours"] or 0,
        reserved_qty=r["reserved_qty"],
        status="verified" if r["status"] == "active" else r["status"], price=r["price"], delivery=r["delivery_cost"],
        consent=("consent" in (r["evidence"] or "").lower()
                 or "consent" in (r["source"] or "").lower()
                 or "consent" in str(r["specs_json"] or "").lower()),
        safe_hours=r["safe_hours"], specs=parse_json(r["specs_json"], {"model": r["model"]}),
        condition=r["condition"], manufactured=r["manufacture_date"], usage=r["usage_hours"],
        evidence=r["evidence"], machine=r["model"],
    ) for r in conn.execute(
        "SELECT p.*,c.name AS company_name,COALESCE((SELECT SUM(r.quantity) FROM reservations r "
        "WHERE r.part_id=p.id AND r.status='active' AND (r.expires_at='' OR r.expires_at>?) "
        "AND (? IS NULL OR r.plan_id<>?)),0) AS reserved_qty "
        "FROM parts p JOIN companies c ON c.id=p.company_id WHERE c.approval_status='approved'",
        (snapshot, exclude_plan_id, exclude_plan_id),
    )]


def company_name(conn, cid):
    if cid is None:
        return "platform"
    row = conn.execute("SELECT name FROM companies WHERE id=?", (cid,)).fetchone()
    return row["name"] if row else "unknown"


def company_for_user(conn, user):
    return conn.execute("SELECT * FROM companies WHERE id=?", (user["company_id"],)).fetchone()


def require_company(conn, user):
    company = company_for_user(conn, user)
    if not company:
        return error("Company profile not found", 404)
    return company


def public_company(conn, cid):
    row = conn.execute(
        "SELECT id,name,business_type,verification_status,manufactured_products_json,industrial_use_cases_json FROM companies "
        "WHERE id=? AND approval_status='approved'", (cid,)
    ).fetchone()
    return company_record(row)


def safe_hidden(rows, conn):
    """Hidden stock is a potential lead, never a purchasable offer."""
    result = []
    for r in rows:
        source = next((p for p in conn.execute("SELECT * FROM parts WHERE id=?", (r.get("id"),))), None)
        result.append(dict(
            id=r.get("id"), machine=r.get("machine"), condition=r.get("condition"),
            note="Potential source — physical confirmation, inspection, compatibility check and owner approval required.",
            source_company=public_company(conn, source["company_id"]) if source else None,
        ))
    return result


def save_plan_results(conn, case_id, result):
    saved = []
    for rank, p in enumerate(result.get("plans", [])):
        cur = conn.execute(
            "INSERT INTO recovery_plans(case_id,kind,source_part_id,replacement_part_id,hours,cost,status,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (case_id, p["kind"], p.get("source"), p.get("replacement"), p.get("hours", 0), p.get("cost", 0),
             "primary" if rank == 0 else "backup", now()),
        )
        item = dict(p)
        item["id"] = cur.lastrowid
        item["rank"] = rank + 1
        item["status"] = "primary" if rank == 0 else "backup"
        saved.append(item)
    return saved


def case_access(conn, user, case_id):
    case = conn.execute("SELECT * FROM recovery_cases WHERE id=?", (case_id,)).fetchone()
    if not case:
        return None, error("Case not found", 404)
    if user["role"] in {"admin", "engineer"} or case["buyer_id"] == user["id"]:
        return case, None
    involved = conn.execute(
        "SELECT 1 FROM recovery_plans p LEFT JOIN parts s ON s.id=p.source_part_id "
        "LEFT JOIN parts r ON r.id=p.replacement_part_id WHERE p.case_id=? "
        "AND (s.company_id=? OR r.company_id=?) LIMIT 1",
        (case_id, user["company_id"], user["company_id"])).fetchone()
    if not involved:
        return None, error("Forbidden", 403)
    return case, None


def plan_actor_roles(conn, user, plan, case):
    roles = set()
    if user["role"] == "admin":
        roles.update({"admin", "engineer"})
    if user["role"] == "engineer":
        roles.add("engineer")
    if user["id"] == case["buyer_id"]:
        roles.add("buyer")
    source = conn.execute("SELECT company_id FROM parts WHERE id=?", (plan["source_part_id"],)).fetchone()
    replacement = conn.execute("SELECT company_id FROM parts WHERE id=?", (plan["replacement_part_id"],)).fetchone() if plan["replacement_part_id"] else None
    if source and user["company_id"] and source["company_id"] == user["company_id"]:
        roles.add("donor")
    if replacement and user["company_id"] and replacement["company_id"] == user["company_id"]:
        roles.add("replacement")
    return roles


def current_plan_approvals(conn, plan_id):
    latest = {}
    for row in conn.execute("SELECT * FROM approvals WHERE plan_id=? ORDER BY id", (plan_id,)):
        latest[(row["role"], row["company_id"])] = as_dict(row)
    return list(latest.values())


def missing_plan_approvals(conn, plan_id, source, replacement):
    approvals = [item for item in current_plan_approvals(conn, plan_id) if item["decision"] == "approve"]
    missing = []
    if not any(item["role"] == "engineer" for item in approvals):
        missing.append("engineer approval")
    if replacement:
        if not any(item["role"] == "donor" and item["company_id"] == source["company_id"] for item in approvals):
            missing.append("donor-company approval")
        if not any(item["role"] == "replacement" and item["company_id"] == replacement["company_id"] for item in approvals):
            missing.append("replacement-company approval")
    return missing


def order_access(conn, user, order_id):
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        return None, error("Order not found", 404)
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id=? ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
    allowed = user["role"] == "admin" or user["id"] in (order["buyer_id"], order["seller_id"]) or (
        shipment and shipment["courier_id"] == user["id"]
    )
    if not allowed:
        return None, error("Only authorized order participants may access this order", 403)
    return order, None


def audit_admin(conn, user):
    if user["role"] != "admin":
        return error("Admin only", 403)
    return None


# --- Authentication and verification -------------------------------------
@api.post("/auth/register")
def register_company():
    d = body()
    required = ["company_name", "representative", "email", "phone", "password"]
    missing = [k for k in required if not str(d.get(k, "")).strip()]
    if missing:
        return error("Missing required fields: " + ", ".join(missing))
    password = str(d["password"])
    if len(password) < 8:
        return error("Password must be at least 8 characters")
    name = str(d["company_name"]).strip()
    conn = db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT 1 FROM companies WHERE name=? COLLATE NOCASE", (name,)).fetchone():
            return error("Company name already registered", 409)
        cur = conn.execute(
            "INSERT INTO companies(name,business_type,registration_number,gstin,udyam,representative,email,phone,address,"
            "manufactured_products_json,industrial_use_cases_json,verification_status,contact_verified,bank_status,approval_status,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,'pending',0,'not started','pending',?)",
            (name, str(d.get("business_type", "unknown")), str(d.get("registration_number", "")),
             str(d.get("gstin", "")), str(d.get("udyam", "")), str(d["representative"]), str(d["email"]),
             str(d["phone"]), str(d.get("address", "")),
             json.dumps(string_list(d.get("manufactured_products"))),
             json.dumps(string_list(d.get("industrial_use_cases"))), now()),
        )
        cid = cur.lastrowid
        conn.execute(
            "INSERT INTO users(name,company_id,role,password_hash,approved,active,created_at) VALUES(?,?,'company',?,0,1,?)",
            (name, cid, generate_password_hash(password), now()),
        )
        log(conn, None, "company registered", "companies", cid, name)
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return error("Company name already registered", 409)
    finally:
        conn.close()
    return jsonify(ok=True, message="Registration received. Pending demo verification and admin approval.", demo=DEMO_LABEL), 201


@api.post("/auth/login")
def login_company():
    d = body()
    name = str(d.get("name", "")).strip()
    password = str(d.get("password", ""))
    # Preserve legacy account names such as "Factory A".
    conn = db()
    try:
        user = conn.execute("SELECT * FROM users WHERE name=? AND active=1", (name,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return error("Invalid credentials", 403)
        if not user["approved"]:
            return error("Account pending admin approval", 403)
        company = company_for_user(conn, user)
        if company and company["approval_status"] != "approved":
            return error("Company pending admin approval", 403)
        session["user"] = user["name"]
        session["role"] = user["role"]
        log(conn, user, "login", "users", user["id"])
        conn.commit()
        return jsonify(user=user["name"], role=user["role"], company=company["name"] if company else "Platform",
                       verification_status=company["verification_status"] if company else "approved", demo=DEMO_LABEL)
    finally:
        conn.close()


@api.get("/auth/me")
@auth
def me(conn, user):
    company = company_for_user(conn, user)
    return jsonify(user=user["name"], role=user["role"],
                   company=company["name"] if company else "Platform",
                   company_profile=company_record(company))


@api.put("/company/profile")
@auth
@roles("company", "engineer")
def update_company_profile(conn, user):
    d = body()
    updates = {}
    if "business_type" in d:
        business_type = str(d["business_type"]).strip()
        if not business_type:
            return error("Business type cannot be empty")
        updates["business_type"] = business_type[:100]
    if "manufactured_products" in d:
        updates["manufactured_products_json"] = json.dumps(string_list(d["manufactured_products"]))
    if "industrial_use_cases" in d:
        updates["industrial_use_cases_json"] = json.dumps(string_list(d["industrial_use_cases"]))
    if not updates:
        return error("No company profile changes supplied")
    conn.execute(
        "UPDATE companies SET " + ",".join(f"{key}=?" for key in updates) + " WHERE id=?",
        (*updates.values(), user["company_id"]),
    )
    log(conn, user, "company profile updated", "companies", user["company_id"])
    conn.commit()
    return jsonify(ok=True, company_profile=company_record(company_for_user(conn, user)))


@api.post("/auth/logout")
def logout_company():
    conn = db()
    try:
        user = current_user(conn)
        if user:
            log(conn, user, "logout", "users", user["id"])
            conn.commit()
    finally:
        conn.close()
    session.clear()
    return jsonify(ok=True)


@api.post("/verification/demo-otp")
@auth
def demo_otp(conn, user):
    """Demo OTP only; the code is returned to the UI and checked locally."""
    code = f"{secrets.randbelow(900000) + 100000}"
    session["demo_otp"] = code
    log(conn, user, "demo OTP generated", "users", user["id"], "No SMS sent")
    conn.commit()
    return jsonify(ok=True, otp=code, demo=DEMO_LABEL)


@api.post("/verification/demo-otp/confirm")
@auth
def confirm_demo_otp(conn, user):
    if str(body().get("otp", "")) != session.get("demo_otp", ""):
        return error("Invalid demo OTP", 400)
    conn.execute("UPDATE companies SET contact_verified=1 WHERE id=?", (user["company_id"],))
    session.pop("demo_otp", None)
    log(conn, user, "demo contact verified", "companies", user["company_id"])
    conn.commit()
    return jsonify(ok=True, demo=DEMO_LABEL)


@api.post("/verification/demo-bank")
@auth
def demo_bank(conn, user):
    """No bank credentials are collected or stored."""
    status = str(body().get("status", "verified"))
    if status not in {"verified", "not started", "review"}:
        return error("Invalid status")
    conn.execute("UPDATE companies SET bank_status=? WHERE id=?", (status, user["company_id"]))
    log(conn, user, "demo bank status updated", "companies", user["company_id"], status)
    conn.commit()
    return jsonify(ok=True, bank_status=status, demo=DEMO_LABEL)


@api.post("/verification/demo-government")
@auth
def demo_government(conn, user):
    """Simulated GSTIN/Udyam check. Does not contact a government service."""
    conn.execute("UPDATE companies SET verification_status='demo verified' WHERE id=?", (user["company_id"],))
    log(conn, user, "demo government verification", "companies", user["company_id"], "No external check performed")
    conn.commit()
    return jsonify(ok=True, verification_status="demo verified", demo=DEMO_LABEL)


# --- Dashboard ------------------------------------------------------------
@api.get("/dashboard")
@auth
def dashboard(conn, user):
    cid = user["company_id"]
    company = company_for_user(conn, user)
    is_admin = user["role"] == "admin"
    if is_admin:
        return jsonify(
            user=user["name"], role=user["role"], company="Platform",
            pending_companies=[as_dict(r) for r in conn.execute(
                "SELECT id,name,business_type,gstin,udyam,verification_status,contact_verified,bank_status,approval_status FROM companies WHERE approval_status!='approved'"
            )],
            companies=[as_dict(r) for r in conn.execute(
                "SELECT id,name,business_type,verification_status,approval_status FROM companies ORDER BY name"
            )],
            orders=[order_view(conn, r, user) for r in conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100")],
            disputes=[as_dict(r) for r in conn.execute("SELECT * FROM returns WHERE status LIKE '%dispute%' OR refund_status LIKE '%dispute%'")],
            complaints=[as_dict(r) for r in conn.execute("SELECT * FROM complaints ORDER BY id DESC")],
            fraud=[as_dict(r) for r in conn.execute("SELECT * FROM fraud_flags ORDER BY id DESC")],
            audit=[as_dict(r) for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200")],
            ranking=ranking(conn),
        )
    inventory = [row_part(r) for r in conn.execute("SELECT * FROM parts WHERE company_id=? ORDER BY id DESC", (cid,))]
    orders = [order_view(conn, r, user) for r in conn.execute(
        "SELECT * FROM orders WHERE buyer_id=? OR seller_id=? ORDER BY id DESC", (user["id"], user["id"]))]
    purchases = [o for o in orders if o["buyer_id"] == user["id"]]
    supplies = [o for o in orders if o["seller_id"] == user["id"]]
    payments = [as_dict(r) for r in conn.execute(
        "SELECT p.*,o.part_model FROM payments p JOIN orders o ON o.id=p.order_id WHERE o.buyer_id=? OR o.seller_id=? ORDER BY p.id DESC",
        (user["id"], user["id"]))]
    returns = [as_dict(r) for r in conn.execute(
        "SELECT r.*,o.part_model FROM returns r JOIN orders o ON o.id=r.order_id WHERE o.buyer_id=? OR o.seller_id=? ORDER BY r.id DESC",
        (user["id"], user["id"]))]
    shipments = [as_dict(r) for r in conn.execute(
        "SELECT s.*,o.part_model FROM shipments s JOIN orders o ON o.id=s.order_id WHERE o.buyer_id=? OR o.seller_id=? ORDER BY s.id DESC",
        (user["id"], user["id"]))]
    cases = [as_dict(r) for r in conn.execute("SELECT * FROM recovery_cases WHERE buyer_id=? ORDER BY id DESC", (user["id"],))]
    machines = [as_dict(r) for r in conn.execute("SELECT * FROM machines WHERE company_id=? ORDER BY id DESC", (cid,))]
    accepted = conn.execute(
        "SELECT COUNT(*) n FROM recommendations WHERE buyer_id=? AND verified=1", (user["id"],)).fetchone()["n"]
    savings = round(sum((o.get("amount") or 0) * 0.12 for o in purchases), 2)
    return jsonify(
        user=user["name"], role=user["role"], company=company_record(company),
        inventory=inventory, orders=orders, purchases=purchases, supplies=supplies,
        payments=payments, returns=returns, shipments=shipments, cases=cases, machines=machines,
        ranking=ranking(conn), pending=[], accepted_count=accepted,
        estimated_downtime_savings_demo=savings,
        metrics=dict(inventory=len(inventory), active_orders=len([o for o in orders if o["status"] not in ("accepted", "rejected")]),
                     purchases=len(purchases), supplies=len(supplies), returns=len(returns),
                     savings=savings, savings_note="Demo estimate only, not a measured industrial outcome."),
    )


def order_view(conn, row, user=None):
    out = as_dict(row)
    seller = conn.execute("SELECT name FROM users WHERE id=?", (row["seller_id"],)).fetchone()
    buyer = conn.execute("SELECT name FROM users WHERE id=?", (row["buyer_id"],)).fetchone()
    out["seller"] = seller["name"] if seller else "unknown"
    out["buyer"] = buyer["name"] if buyer else "unknown"
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id=? ORDER BY id DESC LIMIT 1", (row["id"],)).fetchone()
    if shipment:
        clean = as_dict(shipment)
        clean.pop("otp_hash", None)
        if not user or clean.get("courier_id") != user["id"]:
            clean.pop("otp_demo", None)
        out["shipment"] = clean
    else:
        out["shipment"] = None
    out["payments"] = [as_dict(r) for r in conn.execute("SELECT * FROM payments WHERE order_id=?", (row["id"],))]
    out["rating"] = as_dict(conn.execute("SELECT * FROM recommendations WHERE order_id=?", (row["id"],)).fetchone())
    return out


# --- Inventory, machines and import --------------------------------------
@api.get("/inventory")
@auth
@roles("company", "engineer")
def list_inventory(conn, user):
    rows = conn.execute("SELECT * FROM parts WHERE company_id=? ORDER BY id DESC", (user["company_id"],))
    history = [as_dict(r) for r in conn.execute(
        "SELECT h.*,p.model FROM part_history h JOIN parts p ON p.id=h.part_id WHERE h.company_id=? ORDER BY h.id DESC LIMIT 100",
        (user["company_id"],))]
    return jsonify(parts=[row_part(r) for r in rows], history=history)


@api.post("/inventory")
@auth
@roles("company", "engineer")
def add_inventory(conn, user):
    d = body()
    model = str(d.get("model", "")).strip()
    if not model:
        return error("Model is required")
    try:
        qty = max(0, int(d.get("quantity", 0)))
        reserve = max(0, int(d.get("reserve", 0)))
        price = max(0, float(d.get("price", 0)))
        delivery = max(0, float(d.get("delivery_cost", 0)))
        eta = max(0, float(d.get("eta_hours", 0)))
    except (TypeError, ValueError):
        return error("Numeric inventory fields are invalid")
    if reserve > qty:
        return error("Reserve stock cannot exceed quantity")
    ts = now()
    fields = dict(
        company_id=user["company_id"], model=model, name=str(d.get("name", model)),
        specs_json=json.dumps(d.get("specs") if isinstance(d.get("specs"), dict) else {"model": model}),
        quantity=qty, reserve=reserve, criticality=str(d.get("criticality", "normal")),
        safe_hours=float(d.get("safe_hours", 0) or 0), maintenance_due=str(d.get("maintenance_due", "unknown")),
        condition=str(d.get("condition", "unknown")), manufacture_date=str(d.get("manufacture_date", "unknown")),
        usage_hours=str(d.get("usage_hours", "unknown")), evidence=str(d.get("evidence", "manual entry")),
        source=str(d.get("source", "company record")), price=price, delivery_cost=delivery,
        eta_hours=eta, return_terms=str(d.get("return_terms", "Not specified")),
        status=str(d.get("status", "active")), created_at=ts, updated_at=ts,
    )
    cols = ",".join(fields)
    cur = conn.execute(f"INSERT INTO parts({cols}) VALUES({','.join('?' for _ in fields)})", tuple(fields.values()))
    conn.execute("INSERT INTO part_history(part_id,company_id,action,detail,created_at) VALUES(?,?,?,?,?)",
                 (cur.lastrowid, user["company_id"], "created", model, ts))
    log(conn, user, "inventory added", "parts", cur.lastrowid)
    conn.commit()
    return jsonify(id=cur.lastrowid, ok=True), 201


def owned_part(conn, user, part_id):
    row = conn.execute("SELECT * FROM parts WHERE id=? AND company_id=?", (part_id, user["company_id"])).fetchone()
    return row if row else None


@api.put("/inventory/<int:part_id>")
@auth
@roles("company", "engineer")
def update_inventory(conn, user, part_id):
    part = owned_part(conn, user, part_id)
    if not part:
        return error("Part not found or not owned by your company", 404)
    d = body()
    allowed = ["model", "name", "criticality", "condition", "manufacture_date", "usage_hours", "evidence",
               "source", "return_terms", "status", "maintenance_due"]
    updates = {}
    for key in allowed:
        if key in d:
            updates[key] = str(d[key])
    for key in ["quantity", "reserve"]:
        if key in d:
            try:
                updates[key] = max(0, int(d[key]))
            except (TypeError, ValueError):
                return error(f"{key} must be an integer")
    for key in ["price", "delivery_cost", "eta_hours", "safe_hours"]:
        if key in d:
            try:
                updates[key] = max(0, float(d[key]))
            except (TypeError, ValueError):
                return error(f"{key} must be a number")
    if "specs" in d and isinstance(d["specs"], dict):
        updates["specs_json"] = json.dumps(d["specs"])
    qty = updates.get("quantity", part["quantity"])
    reserve = updates.get("reserve", part["reserve"])
    if reserve > qty:
        return error("Reserve stock cannot exceed quantity")
    if not updates:
        return error("No valid changes supplied")
    held = conn.execute(
        "SELECT COALESCE(SUM(quantity),0) AS quantity FROM reservations "
        "WHERE part_id=? AND status='active' AND (expires_at='' OR expires_at>?)",
        (part_id, now()),
    ).fetchone()["quantity"]
    if held and updates:
        return error("Inventory cannot be edited while active reservations exist", 409)
    updates["updated_at"] = now()
    conn.execute(f"UPDATE parts SET {','.join(k+'=?' for k in updates)} WHERE id=?", (*updates.values(), part_id))
    conn.execute("INSERT INTO part_history(part_id,company_id,action,detail,created_at) VALUES(?,?,?,?,?)",
                 (part_id, user["company_id"], "updated", json.dumps(updates)[:500], now()))
    log(conn, user, "inventory updated", "parts", part_id)
    conn.commit()
    return jsonify(ok=True, part=row_part(conn.execute("SELECT * FROM parts WHERE id=?", (part_id,)).fetchone()))


@api.delete("/inventory/<int:part_id>")
@auth
@roles("company", "engineer")
def deactivate_inventory(conn, user, part_id):
    part = owned_part(conn, user, part_id)
    if not part:
        return error("Part not found or not owned by your company", 404)
    held = conn.execute(
        "SELECT 1 FROM reservations WHERE part_id=? AND status='active' AND (expires_at='' OR expires_at>?) LIMIT 1",
        (part_id, now()),
    ).fetchone()
    if held:
        return error("Part cannot be deactivated while active reservations exist", 409)
    conn.execute("UPDATE parts SET status='inactive',updated_at=? WHERE id=?", (now(), part_id))
    conn.execute("INSERT INTO part_history(part_id,company_id,action,detail,created_at) VALUES(?,?,?,?,?)",
                 (part_id, user["company_id"], "deactivated", "Stock record deactivated, not physically deleted", now()))
    log(conn, user, "inventory deactivated", "parts", part_id)
    conn.commit()
    return jsonify(ok=True)


@api.get("/machines")
@auth
@roles("company", "engineer")
def list_machines(conn, user):
    rows = conn.execute("SELECT * FROM machines WHERE company_id=? ORDER BY id DESC", (user["company_id"],))
    return jsonify(machines=[as_dict(r) for r in rows])


@api.post("/machines")
@auth
@roles("company", "engineer")
def add_machine(conn, user):
    d = body()
    model = str(d.get("model", "")).strip()
    if not model:
        return error("Machine model is required")
    cur = conn.execute(
        "INSERT INTO machines(company_id,model,serial_number,status,last_used,owner_permission,created_at) VALUES(?,?,?,?,?,?,?)",
        (user["company_id"], model, str(d.get("serial_number", "")), str(d.get("status", "active")),
         str(d.get("last_used", "unknown")), str(d.get("owner_permission", "not requested")), now()),
    )
    log(conn, user, "machine added", "machines", cur.lastrowid)
    conn.commit()
    return jsonify(id=cur.lastrowid, ok=True), 201


@api.put("/machines/<int:machine_id>")
@auth
@roles("company", "engineer")
def update_machine(conn, user, machine_id):
    machine = conn.execute(
        "SELECT * FROM machines WHERE id=? AND company_id=?", (machine_id, user["company_id"])
    ).fetchone()
    if not machine:
        return error("Machine not found or not owned by your company", 404)
    d = body()
    allowed = {"model", "serial_number", "status", "last_used", "owner_permission"}
    updates = {key: str(d[key]).strip() for key in allowed if key in d}
    if "model" in updates and not updates["model"]:
        return error("Machine model cannot be empty")
    if "status" in updates and updates["status"] not in {"active", "unused", "retired", "under repair"}:
        return error("Invalid machine status")
    if not updates:
        return error("No valid machine changes supplied")
    conn.execute(
        "UPDATE machines SET " + ",".join(f"{key}=?" for key in updates) + " WHERE id=?",
        (*updates.values(), machine_id),
    )
    log(conn, user, "machine updated", "machines", machine_id)
    conn.commit()
    return jsonify(ok=True, machine=as_dict(conn.execute("SELECT * FROM machines WHERE id=?", (machine_id,)).fetchone()))


@api.delete("/machines/<int:machine_id>")
@auth
@roles("company", "engineer")
def retire_machine(conn, user, machine_id):
    machine = conn.execute(
        "SELECT * FROM machines WHERE id=? AND company_id=?", (machine_id, user["company_id"])
    ).fetchone()
    if not machine:
        return error("Machine not found or not owned by your company", 404)
    conn.execute("UPDATE machines SET status='retired' WHERE id=?", (machine_id,))
    log(conn, user, "machine retired", "machines", machine_id)
    conn.commit()
    return jsonify(ok=True, status="retired")


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload(file):
    if not file or not file.filename or not allowed_file(file.filename):
        return None, "Unsupported file type. Use PNG/JPG/WEBP, CSV or XLSX."
    file.seek(0, os.SEEK_END)
    size = file.tell()
    file.seek(0)
    if size > MAX_UPLOAD_BYTES:
        return None, "File exceeds 5 MB limit."
    filename = f"{secrets.token_hex(8)}_{secure_filename(file.filename)}"
    path = os.path.join(UPLOAD_DIR, filename)
    file.save(path)
    return path, None


def extract_import_rows(path, source):
    ext = path.rsplit(".", 1)[1].lower()
    rows = []
    if ext == "csv":
        with open(path, newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                rows.append({str(k).strip().lower(): str(v).strip() for k, v in row.items() if v is not None})
    elif ext in ("xlsx", "xls"):
        try:
            from openpyxl import load_workbook
        except ImportError:
            return None, "Excel import requires openpyxl (add it to backend/requirements.txt). CSV is supported now."
        wb = load_workbook(path, read_only=True, data_only=True)
        sheet = wb.active
        values = list(sheet.values)
        if not values:
            return [], None
        headers = [str(h or "").strip().lower() for h in values[0]]
        for value_row in values[1:]:
            rows.append({headers[i]: str(value_row[i] or "").strip() for i in range(min(len(headers), len(value_row))) if headers[i]})
    else:
        try:
            import pytesseract
            from PIL import Image
            text = pytesseract.image_to_string(Image.open(path))
        except ImportError:
            return None, "Tesseract OCR is not installed in this environment. Use CSV/XLSX or enter extracted rows manually."
        except Exception as exc:
            return None, f"OCR failed: {exc}"
        # Conservative extraction: only explicit KEY: VALUE lines are staged.
        current = {}
        for line in text.splitlines():
            match = re.match(r"^\s*(model|part|quantity|qty|condition|price|reserve|specs)\s*[:\-]\s*(.+)$", line, re.I)
            if match:
                key = match.group(1).lower().replace("part", "model").replace("qty", "quantity")
                current[key] = match.group(2).strip()
            elif current and not line.strip():
                rows.append(current)
                current = {}
        if current:
            rows.append(current)
    if source == "ocr" and rows:
        for row in rows:
            row["_ocr_text"] = "Extracted by OCR — human review required"
    return rows, None


@api.post("/import")
@auth
@roles("company", "engineer")
def import_rows(conn, user):
    source = request.form.get("source", "excel")
    if source not in {"excel", "ocr"}:
        return error("Invalid import source")
    path, problem = save_upload(request.files.get("file"))
    if problem:
        return error(problem)
    rows, problem = extract_import_rows(path, source)
    if problem:
        return error(problem)
    if not rows:
        return error("No rows extracted from the uploaded file")
    ids = []
    for row in rows[:500]:
        cur = conn.execute(
            "INSERT INTO import_rows(company_id,source,raw_data,status,created_at) VALUES(?,?,?,'staged',?)",
            (user["company_id"], source, json.dumps(row), now()),
        )
        ids.append(cur.lastrowid)
    log(conn, user, "import staged", "import_rows", ",".join(map(str, ids)), f"{len(ids)} rows, source={source}")
    conn.commit()
    return jsonify(ids=ids, count=len(ids), status="staged", demo=DEMO_LABEL), 201


@api.get("/import")
@auth
@roles("company", "engineer")
def list_import_rows(conn, user):
    rows = conn.execute(
        "SELECT * FROM import_rows WHERE company_id=? AND status!='published' ORDER BY id DESC LIMIT 200", (user["company_id"],))
    return jsonify(rows=[dict(r, raw=parse_json(r["raw_data"], {}), reviewed=parse_json(r["reviewed_data"], {})) for r in rows])


@api.post("/import/<int:row_id>/review")
@auth
@roles("company", "engineer")
def review_import_row(conn, user, row_id):
    d = body()
    row = conn.execute("SELECT * FROM import_rows WHERE id=? AND company_id=?", (row_id, user["company_id"])).fetchone()
    if not row:
        return error("Import row not found", 404)
    decision = str(d.get("decision", ""))
    if decision not in {"approve", "reject"}:
        return error("Decision must be approve or reject")
    if decision == "approve":
        reviewed = d.get("reviewed") if isinstance(d.get("reviewed"), dict) else parse_json(row["raw_data"], {})
        model = str(reviewed.get("model", "")).strip()
        if not model:
            return error("Reviewed row must include a model")
        try:
            qty = max(0, int(reviewed.get("quantity", 0) or 0))
            reserve = max(0, int(reviewed.get("reserve", 0) or 0))
            price = max(0, float(reviewed.get("price", 0) or 0))
        except (TypeError, ValueError):
            return error("Reviewed numeric values are invalid")
        if reserve > qty:
            return error("Reserve cannot exceed quantity")
        conn.execute(
            "INSERT INTO parts(company_id,model,name,specs_json,quantity,reserve,condition,manufacture_date,usage_hours,"
            "evidence,source,price,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'active',?,?)",
            (user["company_id"], model, model, json.dumps({"model": model}), qty, reserve,
             str(reviewed.get("condition", "unknown")), str(reviewed.get("manufacture_date", "unknown")),
             str(reviewed.get("usage_hours", "unknown")), "human-reviewed import", "imported", price, now(), now()),
        )
        status = "published"
    else:
        status = "rejected"
    conn.execute("UPDATE import_rows SET reviewed_data=?,status=? WHERE id=?",
                 (json.dumps(d.get("reviewed") if isinstance(d.get("reviewed"), dict) else {}), status, row_id))
    log(conn, user, f"import row {decision}", "import_rows", row_id)
    conn.commit()
    return jsonify(ok=True, status=status)


# --- Catalogue, passport and identification ------------------------------
PASSPORT_FIELDS = (
    "id", "model", "name", "specs", "condition", "manufacture_date", "usage_hours",
    "price", "delivery_cost", "eta_hours", "return_terms", "status",
)


def public_passport_fields(row):
    """Expose published product details only, never inventory or internal evidence."""
    item = row_part(row)
    public = {key: item.get(key) for key in PASSPORT_FIELDS}
    public["unknown_fields"] = [key for key in PASSPORT_FIELDS[3:] if public.get(key) in ("", "unknown", None, {})]
    reserved = row["reserved_quantity"] if "reserved_quantity" in row.keys() else 0
    public["available"] = row["quantity"] - row["reserve"] - reserved > 0
    return public


def passport(row, conn):
    item = public_passport_fields(row)
    item["company"] = public_company(conn, row["company_id"])
    item["product_identifier"] = f"PP-{row['id']:06d}"
    return item


@api.get("/catalogue")
def catalogue():
    conn = db()
    try:
        return public_catalogue(conn)
    finally:
        conn.close()


def public_catalogue(conn):
    snapshot = now()
    reserved = (
        "(SELECT COALESCE(SUM(r.quantity),0) FROM reservations r WHERE r.part_id=p.id "
        "AND r.status='active' AND (r.expires_at='' OR r.expires_at>?))"
    )
    params = [snapshot, snapshot]
    sql = (
        f"SELECT p.*,c.id AS company_id,c.name AS company_name,{reserved} AS reserved_quantity FROM parts p "
        "JOIN companies c ON c.id=p.company_id "
        "WHERE p.status IN ('active','verified') AND c.approval_status='approved' "
        f"AND p.quantity > p.reserve + {reserved}"
    )
    for key, column in [("model", "p.model"), ("condition", "p.condition"), ("company", "c.name")]:
        value = request.args.get(key)
        if value:
            sql += f" AND LOWER({column}) LIKE ?"
            params.append(f"%{value.lower()}%")
    part_query = request.args.get("part")
    if part_query:
        sql += " AND (LOWER(p.model) LIKE ? OR LOWER(p.name) LIKE ?)"
        params.extend([f"%{part_query.lower()}%", f"%{part_query.lower()}%"])
    try:
        if request.args.get("min_price"):
            sql += " AND p.price >= ?"
            params.append(float(request.args["min_price"]))
        if request.args.get("max_price"):
            sql += " AND p.price <= ?"
            params.append(float(request.args["max_price"]))
    except (TypeError, ValueError):
        return error("Price filters must be numbers")
    if request.args.get("machine"):
        sql += " AND LOWER(p.name) LIKE ?"
        params.append(f"%{request.args['machine'].lower()}%")
    rows = conn.execute(sql + " ORDER BY p.id DESC LIMIT 100", params).fetchall()
    return jsonify(parts=[dict(
        public_passport_fields(r), company_id=r["company_id"], company_name=r["company_name"]
    ) for r in rows])


@api.get("/companies")
def public_companies():
    conn = db()
    try:
        snapshot = now()
        rows = conn.execute(
            "SELECT c.id,c.name,c.business_type,c.verification_status,c.manufactured_products_json,"
            "c.industrial_use_cases_json,COUNT(p.id) AS listing_count "
            "FROM companies c JOIN parts p ON p.company_id=c.id "
            "WHERE c.approval_status='approved' AND p.status IN ('active','verified') "
            "AND p.quantity > p.reserve + COALESCE((SELECT SUM(r.quantity) FROM reservations r "
            "WHERE r.part_id=p.id AND r.status='active' AND (r.expires_at='' OR r.expires_at>?)),0) "
            "GROUP BY c.id ORDER BY c.name", (snapshot,)
        ).fetchall()
        return jsonify(companies=[company_record(row) | {"listing_count": row["listing_count"]} for row in rows])
    finally:
        conn.close()


@api.get("/companies/<int:company_id>")
def public_company_profile(company_id):
    conn = db()
    try:
        company = public_company(conn, company_id)
        if not company:
            return error("Company profile not found", 404)
        snapshot = now()
        rows = conn.execute(
            "SELECT p.*,(SELECT COALESCE(SUM(r.quantity),0) FROM reservations r WHERE r.part_id=p.id "
            "AND r.status='active' AND (r.expires_at='' OR r.expires_at>?)) AS reserved_quantity "
            "FROM parts p WHERE company_id=? AND status IN ('active','verified') "
            "AND quantity > reserve + (SELECT COALESCE(SUM(r.quantity),0) FROM reservations r "
            "WHERE r.part_id=p.id AND r.status='active' AND (r.expires_at='' OR r.expires_at>?)) "
            "ORDER BY id DESC LIMIT 100", (snapshot, company_id, snapshot)
        ).fetchall()
        return jsonify(company=company, parts=[public_passport_fields(row) for row in rows])
    finally:
        conn.close()


@api.get("/parts/<int:part_id>/passport")
def part_passport(part_id):
    conn = db()
    try:
        snapshot = now()
        row = conn.execute(
            "SELECT p.*,(SELECT COALESCE(SUM(r.quantity),0) FROM reservations r WHERE r.part_id=p.id "
            "AND r.status='active' AND (r.expires_at='' OR r.expires_at>?)) AS reserved_quantity "
            "FROM parts p JOIN companies c ON c.id=p.company_id "
            "WHERE p.id=? AND p.status IN ('active','verified') "
            "AND p.quantity > p.reserve + (SELECT COALESCE(SUM(r.quantity),0) FROM reservations r "
            "WHERE r.part_id=p.id AND r.status='active' AND (r.expires_at='' OR r.expires_at>?)) "
            "AND c.approval_status='approved'", (snapshot, part_id, snapshot)
        ).fetchone()
        if not row:
            return error("Published product not found", 404)
        compatible_models = [as_dict(r) for r in conn.execute(
            "SELECT machine_model,part_model,manual_reference,verified FROM bom_components WHERE part_model=?", (row["model"],))]
        item = passport(row, conn)
        item["compatibility"] = compatible_models or [dict(machine_model="unknown", verified=False)]
        return jsonify(passport=item)
    finally:
        conn.close()


@api.post("/identify")
@auth
def identify(conn, user):
    """Identify published catalog models; image OCR is used only when Tesseract exists."""
    text = str(body().get("text", "")).strip()
    image = request.files.get("file")
    if not text and image:
        extension = image.filename.rsplit(".", 1)[-1].lower() if image.filename and "." in image.filename else ""
        if extension not in {"png", "jpg", "jpeg", "webp"}:
            return error("Identification upload must be a PNG, JPG or WEBP image")
        path, problem = save_upload(request.files["file"])
        if problem:
            return error(problem)
        try:
            try:
                import pytesseract
                from PIL import Image
            except ImportError:
                return error("OCR dependencies are unavailable; enter a model number or description manually.", 503)
            try:
                with Image.open(path) as picture:
                    text = pytesseract.image_to_string(picture).strip()
            except pytesseract.TesseractNotFoundError:
                return error("Tesseract OCR is not installed; enter a model number or description manually.", 503)
            except (OSError, pytesseract.TesseractError) as exc:
                return error(f"Image OCR failed: {exc}", 422)
        finally:
            if os.path.exists(path):
                os.remove(path)
    if not text:
        return jsonify(candidates=[], extracted_text="", manual_identification_required=True,
                       note="No text was extracted. Enter a model number or description manually.", demo=DEMO_LABEL)
    rows = [
        row for row in engine_rows(conn)
        if row["status"] == "verified" and row["qty"] - row["reserve"] - row["reserved_qty"] > 0
    ]
    identified = identify_from_text(text, rows)
    candidates = [
        dict(model=item.get("model"), confidence=item.get("confidence"),
             requires_human_confirmation=True, evidence=item.get("evidence", []))
        for item in identified["candidates"]
    ]
    return jsonify(candidates=candidates, extracted_text=text[:2000],
                   manual_identification_required=identified["manual_identification_required"],
                   note=identified.get("message", "Candidates require human confirmation; no specifications are inferred."),
                   demo=DEMO_LABEL)


# --- Emergency recovery and rescue chain --------------------------------
@api.get("/recovery/cases")
@auth
def list_cases(conn, user):
    if user["role"] in {"admin", "engineer"}:
        rows = conn.execute(
            "SELECT c.*,u.name AS buyer,COALESCE(co.name,'Platform') AS company_name FROM recovery_cases c "
            "JOIN users u ON u.id=c.buyer_id LEFT JOIN companies co ON co.id=u.company_id "
            "ORDER BY c.id DESC LIMIT 100")
    else:
        rows = conn.execute(
            "SELECT DISTINCT c.*,u.name AS buyer,COALESCE(co.name,'Platform') AS company_name FROM recovery_cases c "
            "JOIN users u ON u.id=c.buyer_id LEFT JOIN companies co ON co.id=u.company_id "
            "LEFT JOIN recovery_plans p ON p.case_id=c.id LEFT JOIN parts s ON s.id=p.source_part_id "
            "LEFT JOIN parts r ON r.id=p.replacement_part_id "
            "WHERE c.buyer_id=? OR s.company_id=? OR r.company_id=? ORDER BY c.id DESC LIMIT 100",
            (user["id"], user["company_id"], user["company_id"]))
    return jsonify(cases=[as_dict(r) for r in rows])


@api.post("/recovery/cases")
@auth
@roles("company", "engineer")
def create_case(conn, user):
    d = body()
    model = str(d.get("part_model", "")).strip()
    if not model:
        return error("Required spare part is missing")
    try:
        rate = max(0, float(d.get("downtime_rate", 0)))
        qty = max(1, int(d.get("quantity", 1)))
    except (TypeError, ValueError):
        return error("Downtime rate and quantity must be numbers")
    cur = conn.execute(
        "INSERT INTO recovery_cases(buyer_id,part_model,required_specs_json,machine_model,quantity,location,urgency,downtime_rate,status,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (user["id"], model, json.dumps(d.get("specs") if isinstance(d.get("specs"), dict) else {"model": model}),
         str(d.get("machine_model", "unknown")), qty, str(d.get("location", "unknown")),
         str(d.get("urgency", "high")), rate, "searching", now()),
    )
    log(conn, user, "recovery case created", "recovery_cases", cur.lastrowid, model)
    conn.commit()
    return jsonify(id=cur.lastrowid, ok=True), 201


@api.post("/recovery/cases/<int:case_id>/search")
@auth
def search_case(conn, user, case_id):
    case, problem = case_access(conn, user, case_id)
    if problem:
        return problem
    raw_excluded = body().get("excluded", [])
    excluded = [int(x) for x in raw_excluded if str(x).isdigit()] if isinstance(raw_excluded, list) else []
    buyer_name = conn.execute("SELECT name FROM users WHERE id=?", (case["buyer_id"],)).fetchone()["name"]
    required = parse_json(case["required_specs_json"], {"model": case["part_model"]})
    result = core_plans(engine_rows(conn), case["part_model"], buyer_name, case["downtime_rate"],
                        excluded, required_specs=required)
    admissible, blocked = [], []
    for plan in result.get("plans", []):
        problems = []
        for label, part_id in (("source", plan.get("source")), ("replacement", plan.get("replacement"))):
            if not part_id:
                continue
            part = conn.execute("SELECT specs_json FROM parts WHERE id=?", (part_id,)).fetchone()
            check = compatible(required, parse_json(part["specs_json"], {}) if part else {})
            if check["mismatch"]:
                problems.append(f"{label} spec mismatch: {', '.join(check['mismatch'])}")
            if check["unknown"]:
                problems.append(f"{label} mandatory spec unresolved: {', '.join(check['unknown'])}")
        if problems:
            blocked.append(dict(plan, reasons=problems))
        else:
            admissible.append(plan)
    saved = save_plan_results(conn, case_id, {"plans": admissible})
    conn.execute("UPDATE recovery_cases SET status=? WHERE id=?",
                 ("plans proposed" if saved else "no safe plan", case_id))
    log(conn, user, "recovery plans generated", "recovery_cases", case_id, f"{len(saved)} admissible plans")
    conn.commit()
    note = ("No safe confirmed plan: no verified source satisfies the stored mandatory specs and donor constraints."
            if not saved else
            "Potential sources are not available until confirmation, inspection, compatibility and owner approval.")
    hidden = safe_hidden(result.get("hidden", []), conn)
    hidden.extend(machine_component_leads(conn, case["part_model"], buyer_name))
    return jsonify(plans=saved, hidden=hidden, blocked=blocked,
                   note=note, pending="Core optimization/donor-protection endpoints are owned by Developer 1" if not saved else None)


@api.get("/recovery/cases/<int:case_id>/plans")
@auth
def list_plans(conn, user, case_id):
    case, problem = case_access(conn, user, case_id)
    if problem:
        return problem
    rows = conn.execute("SELECT * FROM recovery_plans WHERE case_id=? ORDER BY id", (case_id,)).fetchall()
    return jsonify(plans=[dict(r, approvals=[as_dict(a) for a in conn.execute("SELECT * FROM approvals WHERE plan_id=?", (r["id"],))],
                               reservations=[as_dict(v) for v in conn.execute("SELECT * FROM reservations WHERE plan_id=?", (r["id"],))]) for r in rows])


@api.post("/plans/<int:plan_id>/approve")
@auth
def approve_plan(conn, user, plan_id):
    d = body()
    decision = str(d.get("decision", "approve"))
    if decision not in {"approve", "reject"}:
        return error("Decision must be approve or reject")
    plan = conn.execute("SELECT * FROM recovery_plans WHERE id=?", (plan_id,)).fetchone()
    if not plan:
        return error("Plan not found", 404)
    case, problem = case_access(conn, user, plan["case_id"])
    if problem:
        return problem
    allowed_roles = plan_actor_roles(conn, user, plan, case)
    role = str(d.get("role", "buyer" if user["id"] == case["buyer_id"] else user["role"]))
    if role not in allowed_roles:
        return error(f"Not authorized to record a {role} approval", 403)
    conn.execute("INSERT INTO approvals(plan_id,company_id,role,decision,actor_id,note,created_at) VALUES(?,?,?,?,?,?,?)",
                 (plan_id, user["company_id"], role, decision, user["id"], str(d.get("note", ""))[:500], now()))
    log(conn, user, f"plan {decision} recorded as {role}", "recovery_plans", plan_id)
    conn.commit()
    return jsonify(ok=True, role=role, allowed_roles=sorted(allowed_roles))


def visually_safe_chain(conn, plan):
    """Build visualization from persisted plan IDs only; never invent a chain."""
    source = conn.execute("SELECT * FROM parts WHERE id=?", (plan["source_part_id"],)).fetchone()
    replacement = conn.execute("SELECT * FROM parts WHERE id=?", (plan["replacement_part_id"],)).fetchone() if plan["replacement_part_id"] else None
    approvals = current_plan_approvals(conn, plan["id"])
    reservations = [as_dict(r) for r in conn.execute("SELECT * FROM reservations WHERE plan_id=?", (plan["id"],))]
    approved_roles = sorted({a["role"] for a in approvals if a["decision"] == "approve"})
    reserved = bool(reservations and reservations[-1]["status"] == "active")
    if source and part_has_consent(source) and reserved:
        donor_protection = "owner consent recorded; reserve checked; stock reserved"
    elif source and part_has_consent(source):
        donor_protection = "owner consent recorded; awaiting reservation"
    else:
        donor_protection = "owner consent not recorded — do not reserve"
    return dict(
        plan_id=plan["id"], kind=plan["kind"],
        requesting_factory=public_company(conn, conn.execute(
            "SELECT u.company_id FROM recovery_cases c JOIN users u ON u.id=c.buyer_id WHERE c.id=?", (plan["case_id"],)).fetchone()["company_id"]),
        donor_factory=public_company(conn, source["company_id"]) if source else None,
        replacement_supplier=public_company(conn, replacement["company_id"]) if replacement else None,
        movement=[public_company(conn, r["company_id"]) for r in [source, replacement] if r],
        reservation_status=reservations[-1]["status"] if reservations else "not reserved",
        approval_status="approved: " + ", ".join(approved_roles) if approved_roles else "pending",
        donor_protection_status=donor_protection,
        delivery_eta_hours=plan["hours"], total_estimated_cost=plan["cost"],
        note="Visualization uses stored recovery plan data only.",
    )


@api.get("/recovery/cases/<int:case_id>/chain")
@auth
def chain_view(conn, user, case_id):
    case, problem = case_access(conn, user, case_id)
    if problem:
        return problem
    plans = conn.execute("SELECT * FROM recovery_plans WHERE case_id=? ORDER BY id", (case_id,)).fetchall()
    return jsonify(chains=[visually_safe_chain(conn, p) for p in plans])


def machine_component_leads(conn, part_model, buyer_name):
    machines = []
    for row in conn.execute(
        "SELECT m.*,c.name AS company FROM machines m JOIN companies c ON c.id=m.company_id "
        "WHERE c.approval_status='approved'"
    ):
        permission = str(row["owner_permission"] or "").strip().casefold() in {
            "approved", "granted", "consent", "yes", "true", "owner consent granted",
        }
        machines.append(dict(
            id=row["id"], company=row["company"], model=row["model"],
            status=str(row["status"]).replace(" ", "_"), permission=permission,
        ))
    boms = [
        dict(machine_model=row["machine_model"], part_model=row["part_model"],
             specs=parse_json(row["specs_json"], {}), manual_reference=row["manual_reference"],
             verified=bool(row["verified"]))
        for row in conn.execute("SELECT * FROM bom_components")
    ]
    results = []
    for candidate in discover_machine_components(part_model, buyer_name, machines, boms):
        source = conn.execute("SELECT id FROM companies WHERE name=?", (candidate["company"],)).fetchone()
        if not source:
            continue
        results.append(dict(
            id=f"machine-{candidate['machine_id']}-{candidate['part']}",
            machine=candidate["machine_model"], machine_id=candidate["machine_id"],
            condition="potential component", part_model=candidate["part"],
            source_company=public_company(conn, source["id"]),
            note="Verified BOM match only; physical confirmation, inspection, compatibility and owner approval required.",
        ))
    return results


@api.route("/discovery", methods=["GET", "POST"])
@auth
def discovery_requests(conn, user):
    if request.method == "POST":
        d = body()
        model = str(d.get("part_model", "")).strip()
        try:
            source_id = int(d.get("source_company_id", 0) or 0)
        except (TypeError, ValueError):
            return error("source_company_id must be a number")
        if not model or not source_id:
            return error("part_model and source_company_id are required")
        source = conn.execute(
            "SELECT id FROM companies WHERE id=? AND approval_status='approved'", (source_id,)
        ).fetchone()
        if not source:
            return error("Approved source company not found", 404)
        if user["company_id"] == source_id:
            return error("Discovery requests must target another company", 400)
        case_id = d.get("case_id")
        if case_id:
            try:
                case_id = int(case_id)
            except (TypeError, ValueError):
                return error("case_id must be a number")
            case, problem = case_access(conn, user, case_id)
            if problem:
                return problem
            if case["part_model"].casefold() != model.casefold():
                return error("Discovery part must match the recovery case")
        part_id = d.get("part_id")
        if part_id:
            try:
                part_id = int(part_id)
            except (TypeError, ValueError):
                return error("part_id must be a number")
            part = conn.execute(
                "SELECT id FROM parts WHERE id=? AND company_id=? AND model=? AND status='potential'",
                (part_id, source_id, model),
            ).fetchone()
            if not part:
                return error("Potential part not found for the selected source", 404)
        cur = conn.execute(
            "INSERT INTO discovery_requests(requester_id,case_id,source_company_id,machine_id,part_id,part_model,response,evidence,status,created_at) "
            "VALUES(?,?,?,?,?,?,'awaiting confirmation','','pending',?)",
            (user["id"], case_id, source_id, d.get("machine_id") or None, part_id, model, now()),
        )
        log(conn, user, "discovery request sent", "discovery_requests", cur.lastrowid, model)
        conn.commit()
        return jsonify(id=cur.lastrowid, ok=True), 201
    if user["role"] == "admin":
        rows = conn.execute(
            "SELECT d.*,c.name AS source_company_name FROM discovery_requests d JOIN companies c ON c.id=d.source_company_id ORDER BY d.id DESC")
    else:
        rows = conn.execute(
            "SELECT d.*,c.name AS source_company_name FROM discovery_requests d JOIN companies c ON c.id=d.source_company_id "
            "WHERE d.requester_id=? OR d.source_company_id=? OR (?='engineer' AND d.status='awaiting engineer approval') "
            "ORDER BY d.id DESC",
            (user["id"], user["company_id"], user["role"]))
    return jsonify(requests=[as_dict(r) for r in rows])


@api.post("/discovery/<int:request_id>/respond")
@auth
def respond_discovery(conn, user, request_id):
    d = body()
    response = str(d.get("response", ""))
    if response not in {"available", "needs check", "not available"}:
        return error("Response must be available, needs check or not available")
    row = conn.execute("SELECT * FROM discovery_requests WHERE id=?", (request_id,)).fetchone()
    if not row:
        return error("Discovery request not found", 404)
    if row["source_company_id"] != user["company_id"]:
        return error("Only the source company may respond", 403)
    if row["status"] in {"verified", "rejected"}:
        return error("Discovery request is already closed", 409)
    evidence = str(d.get("evidence", "")).strip()
    if response in {"available", "needs check"} and not evidence:
        return error("Evidence is required for an availability or inspection response")
    status = "awaiting verification" if response == "available" else "responded"
    conn.execute("UPDATE discovery_requests SET response=?,evidence=?,status=? WHERE id=?",
                 (response, evidence, status, request_id))
    log(conn, user, "discovery responded", "discovery_requests", request_id, response)
    conn.commit()
    return jsonify(ok=True)


@api.post("/discovery/<int:request_id>/verify")
@auth
def verify_discovery(conn, user, request_id):
    row = conn.execute("SELECT * FROM discovery_requests WHERE id=?", (request_id,)).fetchone()
    if not row:
        return error("Discovery request not found", 404)
    if row["source_company_id"] != user["company_id"] or user["role"] not in {"company", "engineer"}:
        return error("Only the source company may verify this discovery", 403)
    if row["response"] != "available":
        return error("The source must first report the component available")
    d = body()
    try:
        part_id = int(d.get("part_id") or row["part_id"] or 0)
    except (TypeError, ValueError):
        return error("part_id must be a number")
    part = conn.execute(
        "SELECT * FROM parts WHERE id=? AND company_id=? AND model=? AND status IN ('potential','active')",
        (part_id, user["company_id"], row["part_model"]),
    ).fetchone()
    if not part:
        return error("Matching potential inventory must be recorded before verification", 404)
    if part["quantity"] <= part["reserve"]:
        return error("There is no releasable stock above the company reserve", 409)
    case = conn.execute("SELECT * FROM recovery_cases WHERE id=?", (row["case_id"],)).fetchone() if row["case_id"] else None
    required = parse_json(case["required_specs_json"], {"model": row["part_model"]}) if case else {"model": row["part_model"]}
    compatibility = compatible(required, parse_json(part["specs_json"], {}))
    result = confirm_discovered_component(
        dict(part_id=part_id, status=part["status"]),
        d.get("physical_evidence"),
        d.get("inspection_passed") is True,
        compatibility,
        d.get("owner_approved") is True,
    )
    if result["missing_requirements"]:
        return error("Verification incomplete: " + ", ".join(result["missing_requirements"]))
    conn.execute(
        "UPDATE discovery_requests SET part_id=?,physical_evidence=?,inspection_passed=1,"
        "compatibility_passed=1,owner_approved=1,status='awaiting engineer approval' WHERE id=?",
        (part_id, result["evidence"], request_id),
    )
    log(conn, user, "discovery owner verification recorded", "discovery_requests", request_id)
    conn.commit()
    return jsonify(ok=True, status="awaiting engineer approval")


@api.post("/discovery/<int:request_id>/approve")
@auth
def approve_discovery(conn, user, request_id):
    if user["role"] != "engineer":
        return error("Engineer approval is required", 403)
    row = conn.execute("SELECT * FROM discovery_requests WHERE id=?", (request_id,)).fetchone()
    if not row:
        return error("Discovery request not found", 404)
    if row["status"] != "awaiting engineer approval":
        return error("Owner verification must be complete before engineer review", 409)
    decision = str(body().get("decision", "approve"))
    if decision not in {"approve", "reject"}:
        return error("Decision must be approve or reject")
    if decision == "reject":
        conn.execute(
            "UPDATE discovery_requests SET engineer_approved=0,engineer_actor_id=?,status='rejected' WHERE id=?",
            (user["id"], request_id),
        )
        log(conn, user, "discovery engineer rejected", "discovery_requests", request_id)
        conn.commit()
        return jsonify(ok=True, status="rejected")
    case = conn.execute("SELECT * FROM recovery_cases WHERE id=?", (row["case_id"],)).fetchone() if row["case_id"] else None
    required = parse_json(case["required_specs_json"], {"model": row["part_model"]}) if case else {"model": row["part_model"]}
    part = conn.execute("SELECT * FROM parts WHERE id=? AND company_id=?",
                        (row["part_id"], row["source_company_id"])).fetchone()
    if not part or not row["physical_evidence"] or not row["inspection_passed"] or not row["owner_approved"]:
        return error("Physical inspection and owner approval must be recorded before publishing", 409)
    if not compatible(required, parse_json(part["specs_json"], {}))["eligible"]:
        return error("Component specifications do not meet the recovery case requirements", 409)
    conn.execute("UPDATE parts SET status='active',evidence=?,updated_at=? WHERE id=?",
                 (row["physical_evidence"] + "; owner consent recorded; engineer verified", now(), part["id"]))
    conn.execute(
        "UPDATE discovery_requests SET engineer_approved=1,engineer_actor_id=?,status='verified' WHERE id=?",
        (user["id"], request_id),
    )
    log(conn, user, "discovery engineer approved", "discovery_requests", request_id)
    conn.commit()
    return jsonify(ok=True, status="verified", part_id=part["id"])


def part_has_consent(row):
    item = dict(row) if isinstance(row, sqlite3.Row) else row
    text = " ".join(str(item.get(key) or "") for key in ("evidence", "source", "specs_json")).lower()
    return "consent" in text or "permission" in text


def reservation_available(conn, part, plan_id, allow_last_spare):
    held = conn.execute(
        "SELECT COALESCE(SUM(quantity),0) n FROM reservations WHERE part_id=? AND status='active' AND plan_id<>? "
        "AND (expires_at='' OR expires_at>?)", (part["id"], plan_id, now())).fetchone()["n"]
    remaining = part["quantity"] - held
    if allow_last_spare:
        return remaining >= 1
    return remaining - 1 >= part["reserve"]


@api.post("/plans/<int:plan_id>/reserve")
@auth
def reserve_plan(conn, user, plan_id):
    plan = conn.execute("SELECT * FROM recovery_plans WHERE id=?", (plan_id,)).fetchone()
    if not plan:
        return error("Plan not found", 404)
    case, problem = case_access(conn, user, plan["case_id"])
    if problem:
        return problem
    if case["quantity"] != 1:
        return error("Recovery plans currently reserve one part per case; create separate cases for additional units.", 400)
    if plan["status"] in {"ordered", "cancelled"}:
        return error("Plan is no longer reservable", 409)
    source = conn.execute("SELECT * FROM parts WHERE id=?", (plan["source_part_id"],)).fetchone()
    replacement = conn.execute("SELECT * FROM parts WHERE id=?", (plan["replacement_part_id"],)).fetchone() if plan["replacement_part_id"] else None
    missing = missing_plan_approvals(conn, plan_id, source, replacement)
    if missing:
        return error("Required before reservation: " + ", ".join(missing), 400)
    try:
        conn.execute("BEGIN IMMEDIATE")
        ts = now()
        conn.execute(
            "UPDATE reservations SET status='expired' WHERE plan_id=? AND status='active' "
            "AND expires_at<>'' AND expires_at<=?", (plan_id, ts),
        )
        source = conn.execute("SELECT * FROM parts WHERE id=?", (plan["source_part_id"],)).fetchone()
        replacement = conn.execute("SELECT * FROM parts WHERE id=?", (plan["replacement_part_id"],)).fetchone() if plan["replacement_part_id"] else None
        if not source or (plan["replacement_part_id"] and not replacement):
            conn.rollback()
            return error("Plan stock record no longer exists", 409)
        missing = missing_plan_approvals(conn, plan_id, source, replacement)
        if missing:
            conn.rollback()
            return error("Required before reservation: " + ", ".join(missing), 400)
        required = parse_json(case["required_specs_json"], {"model": case["part_model"]})
        for part in [source] + ([replacement] if replacement else []):
            if not compatible(required, parse_json(part["specs_json"], {}))["eligible"]:
                conn.rollback()
                return error("Current stock no longer meets the required specifications", 409)
        buyer = conn.execute("SELECT name FROM users WHERE id=?", (case["buyer_id"],)).fetchone()
        refreshed = core_plans(engine_rows(conn, plan_id), case["part_model"], buyer["name"], case["downtime_rate"],
                               required_specs=required)["plans"]
        if not any(item["source"] == plan["source_part_id"]
                   and item["replacement"] == plan["replacement_part_id"] for item in refreshed):
            conn.rollback()
            return error("Plan is no longer feasible under current donor and stock constraints", 409)
        pairs = [(source, bool(replacement) and part_has_consent(source))]
        if replacement:
            pairs.append((replacement, False))
        for part, allow_last_spare in pairs:
            if not part or part["status"] not in {"active", "verified"}:
                conn.rollback()
                return error("Stock no longer available", 409)
            if not reservation_available(conn, part, plan_id, allow_last_spare):
                conn.rollback()
                return error("Stock no longer available or reserve would be violated", 409)
            exists = conn.execute(
                "SELECT 1 FROM reservations WHERE plan_id=? AND part_id=? AND status='active' "
                "AND (expires_at='' OR expires_at>?)", (plan_id, part["id"], ts)).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO reservations(plan_id,part_id,quantity,expires_at,status,created_at) VALUES(?,?,?,?,'active',?)",
                    (plan_id, part["id"], 1, (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(timespec="seconds"), ts))
        conn.execute("UPDATE recovery_plans SET status='reserved' WHERE id=?", (plan_id,))
        log(conn, user, "plan reserved", "recovery_plans", plan_id, "reserve protected")
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        return error("Reservation conflict", 409)
    return jsonify(ok=True, reservations=[as_dict(r) for r in conn.execute("SELECT * FROM reservations WHERE plan_id=?", (plan_id,))])


@api.post("/plans/<int:plan_id>/cancel")
@auth
def cancel_plan(conn, user, plan_id):
    plan = conn.execute("SELECT * FROM recovery_plans WHERE id=?", (plan_id,)).fetchone()
    if not plan:
        return error("Plan not found", 404)
    _, problem = case_access(conn, user, plan["case_id"])
    if problem:
        return problem
    try:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute("SELECT status FROM recovery_plans WHERE id=?", (plan_id,)).fetchone()
        if not current or current["status"] == "cancelled":
            conn.commit()
            return jsonify(ok=True, idempotent=True)
        linked_orders = list(conn.execute("SELECT * FROM orders WHERE plan_id=?", (plan_id,)))
        order_ids = {row["id"] for row in linked_orders}
        order_ids.update(row["linked_order_id"] for row in linked_orders if row["linked_order_id"])
        all_orders = [conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone() for order_id in order_ids]
        all_orders = [row for row in all_orders if row]
        if any(row["status"] not in {"cancelled", "rejected", "reserved", "demo paid"} for row in all_orders):
            conn.rollback()
            return error("Cannot cancel: delivery is already in progress; preserve physical commitments and replan.", 409)
        for order in all_orders:
            if order["status"] in {"reserved", "demo paid"} and order["source_part_id"]:
                conn.execute(
                    "UPDATE parts SET quantity=quantity+?,updated_at=? WHERE id=?",
                    (order["quantity"] or 1, now(), order["source_part_id"]),
                )
            conn.execute(
                "UPDATE orders SET status='cancelled' WHERE id=? AND status IN ('reserved','demo paid')",
                (order["id"],),
            )
            conn.execute(
                "UPDATE payments SET status='cancelled' WHERE order_id=? AND status IN ('initiated','confirmed')",
                (order["id"],),
            )
        conn.execute("UPDATE reservations SET status='released' WHERE plan_id=? AND status='active'", (plan_id,))
        conn.execute("UPDATE recovery_plans SET status='cancelled' WHERE id=?", (plan_id,))
        log(conn, user, "plan cancelled", "recovery_plans", plan_id)
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        return error("Plan cancellation failed; no stock was released", 409)
    return jsonify(ok=True, idempotent=True)


@api.post("/purchase-requests")
@auth
@roles("company", "engineer")
def create_purchase_request(conn, user):
    d = body()
    try:
        part_id = int(d.get("part_id", 0) or 0)
        quantity = int(d.get("quantity", 1))
    except (TypeError, ValueError):
        return error("part_id and quantity must be integers")
    if part_id <= 0 or quantity <= 0:
        return error("A published part and positive quantity are required")
    try:
        conn.execute("BEGIN IMMEDIATE")
        part = conn.execute(
            "SELECT p.*,c.approval_status FROM parts p JOIN companies c ON c.id=p.company_id "
            "WHERE p.id=? AND p.status IN ('active','verified')", (part_id,),
        ).fetchone()
        if not part or part["approval_status"] != "approved":
            conn.rollback()
            return error("Published supplier listing not found", 404)
        if part["company_id"] == user["company_id"]:
            conn.rollback()
            return error("You cannot request a purchase from your own company", 400)
        reserved = conn.execute(
            "SELECT COALESCE(SUM(quantity),0) AS quantity FROM reservations "
            "WHERE part_id=? AND status='active' AND (expires_at='' OR expires_at>?)",
            (part_id, now()),
        ).fetchone()["quantity"]
        if part["quantity"] - part["reserve"] - reserved < quantity:
            conn.rollback()
            return error("Requested quantity is not currently available above the supplier reserve", 409)
        seller = conn.execute(
            "SELECT id FROM users WHERE company_id=? AND role='company' AND approved=1 AND active=1 ORDER BY id LIMIT 1",
            (part["company_id"],),
        ).fetchone()
        if not seller:
            conn.rollback()
            return error("Supplier account is not available", 409)
        amount = float(part["price"] or 0) * quantity
        case = conn.execute(
            "INSERT INTO recovery_cases(buyer_id,part_model,required_specs_json,machine_model,quantity,location,urgency,"
            "downtime_rate,status,created_at) VALUES(?,?,?,?,?,?,'normal',0,'marketplace request',?)",
            (user["id"], part["model"], part["specs_json"], str(d.get("machine_model", "")).strip()[:160],
             quantity, str(d.get("delivery_address", "")).strip()[:500], now()),
        )
        cur = conn.execute(
            "INSERT INTO orders(case_id,buyer_id,seller_id,seller_company_id,source_part_id,status,amount,part_model,"
            "quantity,machine_model,delivery_address,engineering_approved,created_at) "
            "VALUES(?,?,?,?,?, 'purchase requested',?,?,?,?,?,0,?)",
            (case.lastrowid, user["id"], seller["id"], part["company_id"], part_id, amount, part["model"], quantity,
             str(d.get("machine_model", "")).strip()[:160], str(d.get("delivery_address", "")).strip()[:500], now()),
        )
        log(conn, user, "marketplace purchase requested", "orders", cur.lastrowid, part["model"])
        conn.commit()
        return jsonify(id=cur.lastrowid, status="purchase requested", reserved=False,
                       note="The supplier must approve availability before stock is reserved."), 201
    except sqlite3.Error:
        conn.rollback()
        return error("Purchase request could not be saved", 409)


@api.post("/orders/<int:order_id>/purchase-response")
@auth
def respond_purchase_request(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    if user["id"] != order["seller_id"]:
        return error("Only the assigned supplier may respond to this purchase request", 403)
    if order["status"] != "purchase requested":
        return error("Purchase request is no longer awaiting a supplier response", 409)
    decision = str(body().get("decision", ""))
    if decision not in {"approve", "reject"}:
        return error("Decision must be approve or reject")
    try:
        conn.execute("BEGIN IMMEDIATE")
        order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not order or order["seller_id"] != user["id"] or order["status"] != "purchase requested":
            conn.rollback()
            return error("Purchase request is no longer awaiting a supplier response", 409)
        if decision == "reject":
            conn.execute("UPDATE orders SET status='rejected' WHERE id=?", (order_id,))
            log(conn, user, "marketplace purchase rejected", "orders", order_id)
            conn.commit()
            return jsonify(ok=True, status="rejected")
        part = conn.execute(
            "SELECT p.*,c.approval_status FROM parts p JOIN companies c ON c.id=p.company_id "
            "WHERE p.id=? AND p.company_id=?", (order["source_part_id"], order["seller_company_id"]),
        ).fetchone()
        if not part or part["status"] not in {"active", "verified"} or part["approval_status"] != "approved":
            conn.rollback()
            return error("Supplier listing is no longer active", 409)
        reserved = conn.execute(
            "SELECT COALESCE(SUM(quantity),0) AS quantity FROM reservations "
            "WHERE part_id=? AND status='active' AND (expires_at='' OR expires_at>?)",
            (part["id"], now()),
        ).fetchone()["quantity"]
        if part["quantity"] - part["reserve"] - reserved < order["quantity"]:
            conn.rollback()
            return error("Insufficient unreserved surplus to approve this request", 409)
        changed = conn.execute(
            "UPDATE parts SET quantity=quantity-?,updated_at=? "
            "WHERE id=? AND quantity-reserve>=?",
            (order["quantity"], now(), part["id"], order["quantity"] + reserved),
        )
        if changed.rowcount != 1:
            conn.rollback()
            return error("Stock changed before approval; refresh and review the request", 409)
        changed_order = conn.execute("UPDATE orders SET status='reserved' WHERE id=? AND status='purchase requested'", (order_id,))
        if changed_order.rowcount != 1:
            conn.rollback()
            return error("Purchase request changed before approval", 409)
        conn.execute(
            "INSERT INTO payments(order_id,amount,status,demo_reference,kind,created_at) "
            "VALUES(?,?,'initiated',?,'charge',?)",
            (order_id, order["amount"], "DEMO-" + secrets.token_hex(4).upper(), now()),
        )
        log(conn, user, "marketplace purchase approved", "orders", order_id)
        conn.commit()
        return jsonify(ok=True, status="reserved", reserved_quantity=order["quantity"])
    except sqlite3.Error:
        conn.rollback()
        return error("Purchase response could not be saved", 409)


# --- Demo payment, seller delivery, chat, returns -----------------------
@api.post("/orders")
@auth
def create_order(conn, user):
    d = body()
    try:
        plan_id = int(d.get("plan_id", 0) or 0)
    except (TypeError, ValueError):
        return error("plan_id must be a number")
    plan = conn.execute("SELECT * FROM recovery_plans WHERE id=?", (plan_id,)).fetchone()
    if not plan:
        return error("Plan not found", 404)
    case = conn.execute("SELECT * FROM recovery_cases WHERE id=?", (plan["case_id"],)).fetchone()
    if user["role"] != "admin" and case["buyer_id"] != user["id"]:
        return error("Forbidden", 403)
    if case["quantity"] != 1:
        return error("Recovery plans currently order one part per case; create separate cases for additional units.", 400)
    if plan["status"] != "reserved":
        return error("Plan must be approved and reserved before ordering", 409)
    source = conn.execute("SELECT * FROM parts WHERE id=?", (plan["source_part_id"],)).fetchone()
    replacement = conn.execute("SELECT * FROM parts WHERE id=?", (plan["replacement_part_id"],)).fetchone() if plan["replacement_part_id"] else None
    if not source:
        return error("Source part not found", 404)
    missing = missing_plan_approvals(conn, plan_id, source, replacement)
    if missing:
        return error("Recorded " + ", ".join(missing) + " is required before ordering", 400)
    seller = conn.execute(
        "SELECT id FROM users WHERE company_id=? AND role='company' AND approved=1 AND active=1 LIMIT 1",
        (source["company_id"],)).fetchone()
    if not seller:
        return error("Seller account not found", 409)
    donor_buyer = repl_seller = None
    if replacement:
        donor_buyer = conn.execute(
            "SELECT id FROM users WHERE company_id=? AND role='company' AND approved=1 AND active=1 LIMIT 1",
            (source["company_id"],)).fetchone()
        repl_seller = conn.execute(
            "SELECT id FROM users WHERE company_id=? AND role='company' AND approved=1 AND active=1 LIMIT 1",
            (replacement["company_id"],)).fetchone()
        if not donor_buyer or not repl_seller:
            return error("Chain buyer or replacement seller account not found", 409)
    try:
        conn.execute("BEGIN IMMEDIATE")
        ts = now()
        source = conn.execute("SELECT * FROM parts WHERE id=?", (plan["source_part_id"],)).fetchone()
        replacement = conn.execute("SELECT * FROM parts WHERE id=?", (plan["replacement_part_id"],)).fetchone() if plan["replacement_part_id"] else None
        missing = missing_plan_approvals(conn, plan_id, source, replacement) if source else ["source stock"]
        if missing:
            conn.rollback()
            return error("Recorded " + ", ".join(missing) + " is required before ordering", 400)
        required = parse_json(case["required_specs_json"], {"model": case["part_model"]})
        reserved = {
            row["part_id"]: row["quantity"]
            for row in conn.execute(
                "SELECT part_id,SUM(quantity) AS quantity FROM reservations "
                "WHERE plan_id=? AND status='active' AND (expires_at='' OR expires_at>?) GROUP BY part_id",
                (plan_id, ts),
            )
        }
        if not source or reserved.get(source["id"], 0) < case["quantity"]:
            conn.rollback()
            return error("Source reservation expired or is missing; search and reserve again", 409)
        if replacement and reserved.get(replacement["id"], 0) < case["quantity"]:
            conn.rollback()
            return error("Replacement reservation expired or is missing; search and reserve again", 409)
        for part in [source] + ([replacement] if replacement else []):
            if part["status"] not in {"active", "verified"} or not compatible(
                required, parse_json(part["specs_json"], {})
            )["eligible"]:
                conn.rollback()
                return error("Reserved stock is no longer active and compatible", 409)
        # Atomic deduction only after reservation and recorded approvals.
        source_allocation_safe = reservation_available(
            conn, source, plan_id, bool(replacement) and part_has_consent(source)
        )
        if not source_allocation_safe:
            conn.rollback()
            return error("Source stock is committed to another plan or the donor reserve would be violated", 409)
        if replacement and part_has_consent(source):
            # Last spare is releasable only with recorded owner consent and a
            # reserved replacement en route to the donor.
            source_update = conn.execute(
                "UPDATE parts SET quantity=quantity-1,updated_at=? WHERE id=? AND quantity>=reserve AND reserve>0",
                (now(), source["id"]))
        else:
            source_update = conn.execute(
                "UPDATE parts SET quantity=quantity-1,updated_at=? WHERE id=? AND quantity>reserve", (now(), source["id"]))
        if source_update.rowcount != 1:
            conn.rollback()
            return error("Stock no longer available", 409)
        if replacement:
            if not reservation_available(conn, replacement, plan_id, False):
                conn.rollback()
                return error("Replacement stock is committed to another plan or its reserve would be violated", 409)
            replacement_update = conn.execute(
                "UPDATE parts SET quantity=quantity-1,updated_at=? WHERE id=? AND quantity>reserve",
                (now(), replacement["id"]))
            if replacement_update.rowcount != 1:
                conn.rollback()
                return error("Replacement stock no longer available", 409)
        linked = None
        if replacement:
            # Donor B replenishes from supplier C: B is the buyer, C is the seller.
            cur2 = conn.execute(
                "INSERT INTO orders(plan_id,case_id,buyer_id,seller_id,seller_company_id,source_part_id,status,amount,"
                "part_model,quantity,engineering_approved,created_at) VALUES(NULL,?,?,?,?,?,'reserved',?,?,1,1,?)",
                (case["id"], donor_buyer["id"], repl_seller["id"], replacement["company_id"], replacement["id"],
                 replacement["price"], replacement["model"], now()),
            )
            linked = cur2.lastrowid
            conn.execute(
                "INSERT INTO payments(order_id,amount,status,demo_reference,kind,created_at) VALUES(?,?,'initiated',?,'charge',?)",
                (linked, replacement["price"], "DEMO-" + secrets.token_hex(4).upper(), now()),
            )
        cur = conn.execute(
            "INSERT INTO orders(plan_id,case_id,buyer_id,seller_id,seller_company_id,source_part_id,replacement_part_id,linked_order_id,"
            "status,amount,part_model,quantity,machine_model,delivery_address,engineering_approved,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,'reserved',?,?,?,?,?,1,?)",
            (plan_id, case["id"], user["id"], seller["id"], source["company_id"], source["id"],
             plan["replacement_part_id"], linked, plan["cost"], source["model"], case["quantity"],
             case["machine_model"], case["location"], now()),
        )
        conn.execute("INSERT INTO payments(order_id,amount,status,demo_reference,kind,created_at) VALUES(?,?,'initiated',?,'charge',?)",
                     (cur.lastrowid, plan["cost"], "DEMO-" + secrets.token_hex(4).upper(), now()))
        conn.execute("UPDATE reservations SET status='consumed' WHERE plan_id=? AND status='active'", (plan_id,))
        conn.execute("UPDATE recovery_plans SET status='ordered' WHERE id=?", (plan_id,))
        log(conn, user, "order created", "orders", cur.lastrowid, f"linked replenishment order {linked or 'none'}")
        conn.commit()
        return jsonify(id=cur.lastrowid, linked_order_id=linked, demo=DEMO_LABEL), 201
    except sqlite3.Error as exc:
        conn.rollback()
        return error(f"Order creation failed: {exc}", 409)


@api.get("/orders")
@auth
def list_orders(conn, user):
    if user["role"] == "admin":
        rows = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 100")
    elif user["role"] == "courier":
        rows = conn.execute(
            "SELECT DISTINCT o.* FROM orders o JOIN shipments s ON s.order_id=o.id "
            "WHERE s.courier_id=? ORDER BY o.id DESC", (user["id"],))
    else:
        rows = conn.execute("SELECT * FROM orders WHERE buyer_id=? OR seller_id=? ORDER BY id DESC", (user["id"], user["id"]))
    return jsonify(orders=[order_view(conn, r, user) for r in rows])


@api.get("/orders/<int:order_id>")
@auth
def get_order(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    return jsonify(order=order_view(conn, order, user))


@api.post("/orders/<int:order_id>/payment")
@auth
def demo_payment(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    if order["buyer_id"] != user["id"] and user["role"] != "admin":
        return error("Only the buyer may initiate demo payment", 403)
    payment = conn.execute("SELECT * FROM payments WHERE order_id=? AND kind='charge' ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
    if not payment:
        return error("Payment record not found", 404)
    if payment["status"] in {"confirmed", "settled"}:
        return error("Demo payment already confirmed", 409)
    action = str(body().get("action", "confirm"))
    if action == "confirm":
        conn.execute("UPDATE payments SET status='confirmed' WHERE id=?", (payment["id"],))
        conn.execute("UPDATE orders SET status='demo paid' WHERE id=?", (order_id,))
    elif action == "dispute":
        conn.execute("UPDATE payments SET status='disputed' WHERE id=?", (payment["id"],))
    else:
        return error("Invalid payment action")
    log(conn, user, f"demo payment {action}", "orders", order_id, "No real funds transferred")
    conn.commit()
    return jsonify(ok=True, status=action, demo=DEMO_LABEL)


@api.get("/orders/<int:order_id>/payments")
@auth
def payment_history(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    return jsonify(payments=[as_dict(r) for r in conn.execute("SELECT * FROM payments WHERE order_id=? ORDER BY id", (order_id,))])


@api.post("/orders/<int:order_id>/shipment")
@auth
def assign_shipment(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    if user["id"] != order["seller_id"] and user["role"] != "admin":
        return error("Only the seller may assign delivery", 403)
    if order["status"] != "demo paid":
        return error("Demo payment must be confirmed before shipment", 409)
    if order["linked_order_id"]:
        replenishment = conn.execute(
            "SELECT status FROM orders WHERE id=?", (order["linked_order_id"],)
        ).fetchone()
        if not replenishment or replenishment["status"] not in {
            "dispatched", "in transit", "arrived", "delivered", "accepted",
        }:
            return error("Donor dispatch is blocked until the reserved replacement is in transit", 409)
    d = body()
    courier_name = str(d.get("courier_name", "")).strip()
    if not courier_name:
        return error("Seller-assigned delivery person is required")
    courier = conn.execute("SELECT * FROM users WHERE name=? AND active=1 AND role='courier'", (courier_name,)).fetchone()
    if not courier:
        return error("Delivery person must be an active courier account")
    try:
        charges = max(0, float(d.get("charges", 0)))
    except (TypeError, ValueError):
        return error("Delivery charges must be a number")
    otp = f"{secrets.randbelow(900000) + 100000}"
    seal = str(d.get("seal_id", "")).strip() or "SEAL-" + secrets.token_hex(3).upper()
    cur = conn.execute(
        "INSERT INTO shipments(order_id,courier_id,courier_name,packaging,pre_dispatch_evidence,charges,eta,status,seal_id,otp_hash,otp_demo,created_at) "
        "VALUES(?,?,?,?,?,?,?,'assigned',?,?,?,?)",
        (order_id, courier["id"] if courier else None, courier_name, str(d.get("packaging", "")),
         str(d.get("pre_dispatch_evidence", "")), charges, str(d.get("eta", "unknown")), seal,
         hashlib.sha256(otp.encode()).hexdigest(), otp, now()),
    )
    conn.execute("INSERT INTO tracking_events(shipment_id,status,detail,created_at) VALUES(?,?,?,?)",
                 (cur.lastrowid, "assigned", f"{courier_name} assigned by seller", now()))
    conn.execute("UPDATE orders SET status='dispatched' WHERE id=?", (order_id,))
    log(conn, user, "shipment assigned", "orders", order_id, courier_name)
    conn.commit()
    return jsonify(id=cur.lastrowid, otp_demo=otp, demo=DEMO_LABEL), 201


@api.post("/orders/<int:order_id>/tracking")
@auth
def add_tracking(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id=? ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
    if not shipment:
        return error("Shipment not found", 404)
    if user["id"] not in (order["seller_id"], shipment["courier_id"]) and user["role"] != "admin":
        return error("Only seller, assigned courier or admin may update tracking", 403)
    status = str(body().get("status", ""))
    if status not in {"packed", "in transit", "delayed", "arrived"}:
        return error("Invalid tracking status; delivery requires buyer OTP confirmation")
    conn.execute("INSERT INTO tracking_events(shipment_id,status,detail,created_at) VALUES(?,?,?,?)",
                 (shipment["id"], status, str(body().get("detail", "")), now()))
    conn.execute("UPDATE shipments SET status=? WHERE id=?", (status, shipment["id"]))
    log(conn, user, "shipment tracking updated", "orders", order_id, status)
    conn.commit()
    return jsonify(ok=True)


@api.get("/orders/<int:order_id>/tracking")
@auth
def get_tracking(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id=? ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
    if not shipment:
        return jsonify(events=[])
    clean = as_dict(shipment)
    clean.pop("otp_hash", None)
    clean.pop("otp_demo", None)
    return jsonify(shipment=clean, events=[as_dict(r) for r in conn.execute(
        "SELECT * FROM tracking_events WHERE shipment_id=? ORDER BY id", (shipment["id"],))])


@api.post("/orders/<int:order_id>/receipt")
@auth
def confirm_receipt(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    if user["id"] != order["buyer_id"] and user["role"] != "admin":
        return error("Only the buyer may confirm receipt", 403)
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id=? ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
    if not shipment:
        return error("Shipment not found", 404)
    otp = str(body().get("otp", ""))
    if hashlib.sha256(otp.encode()).hexdigest() != shipment["otp_hash"]:
        return error("Invalid delivery OTP", 400)
    conn.execute("UPDATE orders SET status='delivered' WHERE id=?", (order_id,))
    conn.execute("UPDATE shipments SET status='delivered' WHERE id=?", (shipment["id"],))
    conn.execute("INSERT INTO tracking_events(shipment_id,status,detail,created_at) VALUES(?,?,?,?)",
                 (shipment["id"], "delivered", "Authorized receipt OTP confirmed", now()))
    log(conn, user, "receipt confirmed", "orders", order_id, "Chat becomes read-only")
    conn.commit()
    return jsonify(ok=True)


def create_replan(conn, order, return_id=None, failed_part_id=None):
    """Create a fresh case with the failed source excluded; never auto-order."""
    if not order["case_id"]:
        return None, 0
    case = conn.execute("SELECT * FROM recovery_cases WHERE id=?", (order["case_id"],)).fetchone()
    if not case:
        return None, 0
    buyer = conn.execute("SELECT name FROM users WHERE id=?", (case["buyer_id"],)).fetchone()
    excluded = [failed_part_id if failed_part_id is not None else order["source_part_id"]]
    result = core_plans(engine_rows(conn), case["part_model"], buyer["name"], case["downtime_rate"],
                        [part_id for part_id in excluded if part_id],
                        required_specs=parse_json(case["required_specs_json"], {"model": case["part_model"]}))
    cur = conn.execute(
        "INSERT INTO recovery_cases(buyer_id,part_model,required_specs_json,machine_model,quantity,location,urgency,downtime_rate,status,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,'replan',?)",
        (case["buyer_id"], case["part_model"], case["required_specs_json"], case["machine_model"], case["quantity"],
         case["location"], case["urgency"], case["downtime_rate"], now()),
    )
    saved = save_plan_results(conn, cur.lastrowid, result)
    if return_id:
        conn.execute("UPDATE returns SET replan_case_id=? WHERE id=?", (cur.lastrowid, return_id))
    return cur.lastrowid, len(saved)


@api.post("/orders/<int:order_id>/failure")
@auth
def delivery_failure(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id=? ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
    if user["role"] != "admin" and user["id"] not in (order["seller_id"], shipment["courier_id"] if shipment else None):
        return error("Only the seller or assigned courier may report delivery failure", 403)
    if order["status"] != "dispatched" or not shipment:
        return error("A dispatched shipment is required before reporting delivery failure", 409)
    reason = str(body().get("reason", "")).strip()
    if not reason:
        return error("Failure reason is required")
    try:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not current or current["status"] != "dispatched":
            conn.rollback()
            return error("Order is no longer in a dispatched state", 409)
        parent = conn.execute("SELECT * FROM orders WHERE linked_order_id=?", (order_id,)).fetchone()
        pre_dispatch_replenishment_failure = bool(
            parent and parent["status"] in {"reserved", "demo paid"}
        )
        if pre_dispatch_replenishment_failure:
            conn.execute(
                "UPDATE parts SET quantity=quantity+?,updated_at=? WHERE id=?",
                (parent["quantity"] or 1, now(), parent["source_part_id"]),
            )
            conn.execute("UPDATE orders SET status='cancelled' WHERE id=?", (parent["id"],))
            conn.execute(
                "UPDATE payments SET status='cancelled' WHERE order_id=? AND status IN ('initiated','confirmed')",
                (parent["id"],),
            )
            conn.execute("UPDATE recovery_plans SET status='cancelled' WHERE id=?", (parent["plan_id"],))
            conn.execute(
                "UPDATE reservations SET status='released' WHERE plan_id=? AND status='active'",
                (parent["plan_id"],),
            )
        conn.execute("UPDATE orders SET status='delivery failed' WHERE id=?", (order_id,))
        conn.execute("UPDATE shipments SET status='delivery failed' WHERE id=?", (shipment["id"],))
        conn.execute(
            "UPDATE payments SET status='disputed' WHERE order_id=? AND status='confirmed'",
            (order_id,),
        )
        conn.execute(
            "INSERT INTO tracking_events(shipment_id,status,detail,created_at) VALUES(?,?,?,?)",
            (shipment["id"], "delivery failed", reason[:500], now()),
        )
        failed_part_id = current["source_part_id"]
        replan_order = parent if parent else current
        replan_id, alternatives = create_replan(conn, replan_order, failed_part_id=failed_part_id)
        donor_risk = bool(parent and not pre_dispatch_replenishment_failure)
        log(
            conn, user, "delivery failure reported", "orders", order_id,
            f"{reason[:350]}; replan case {replan_id}; donor risk {donor_risk}",
        )
        if donor_risk:
            log(conn, user, "donor risk flagged", "recovery_plans", parent["plan_id"],
                "Replacement delivery failed after donor dispatch; replan required.")
        conn.commit()
        return jsonify(
            ok=True, status="delivery failed", replan_case_id=replan_id,
            alternatives=alternatives, donor_risk=donor_risk,
            note="Alternate plans require fresh buyer approval; no replacement order was created.",
        )
    except sqlite3.Error:
        conn.rollback()
        return error("Delivery failure could not be recorded", 409)


@api.post("/orders/<int:order_id>/inspection")
@auth
def buyer_inspection(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    if user["id"] != order["buyer_id"] and user["role"] != "admin":
        return error("Only the buyer may inspect and accept", 403)
    if order["status"] != "delivered":
        return error("Receipt must be confirmed before inspection", 409)
    d = body()
    accepted = bool(d.get("accepted"))
    if accepted:
        try:
            rating = int(d.get("rating", 0) or 0)
        except (TypeError, ValueError):
            return error("Rating must be a number")
        if not 1 <= rating <= 5:
            return error("Rating must be between 1 and 5")
        conn.execute("UPDATE orders SET status='accepted' WHERE id=?", (order_id,))
        conn.execute("UPDATE payments SET status='settled' WHERE order_id=? AND status='confirmed'", (order_id,))
        conn.execute(
            "INSERT INTO recommendations(buyer_id,seller_id,seller_company_id,order_id,rating,quality,delivery,returns,verified,created_at) "
            "VALUES(?,?,?,?,?,?,?,0,1,?)",
            (order["buyer_id"], order["seller_id"], order["seller_company_id"], order_id, rating,
             min(5, rating), min(5, rating), now()),
        )
        log(conn, user, "order accepted", "orders", order_id, "Demo settlement triggered after acceptance")
        conn.commit()
        return jsonify(ok=True, accepted=True)
    if conn.execute("SELECT 1 FROM returns WHERE order_id=?", (order_id,)).fetchone():
        return error("A return already exists for this order", 409)
    cur = conn.execute(
        "INSERT INTO returns(order_id,requester_id,reason,evidence,status,refund_status,pickup_status,created_at) "
        "VALUES(?,?,?,?,'requested','under review','not scheduled',?)",
        (order_id, order["buyer_id"], str(d.get("reason", "inspection failed")), str(d.get("evidence", "")), now()),
    )
    replan_id, count = create_replan(conn, order, cur.lastrowid)
    conn.execute("UPDATE orders SET status='inspection failed' WHERE id=?", (order_id,))
    log(conn, user, "inspection failed", "orders", order_id, f"automatic replan case {replan_id}, {count} alternatives")
    conn.commit()
    return jsonify(ok=True, accepted=False, replan_case_id=replan_id,
                   note="Return recorded and alternate search rerun; no replacement order created automatically.")


@api.route("/orders/<int:order_id>/chat", methods=["GET", "POST"])
@auth
def order_chat(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    shipment = conn.execute("SELECT * FROM shipments WHERE order_id=? ORDER BY id DESC LIMIT 1", (order_id,)).fetchone()
    is_courier = bool(shipment and shipment["courier_id"] == user["id"])
    is_participant = user["id"] in (order["buyer_id"], order["seller_id"]) or is_courier
    if not is_participant and user["role"] != "admin":
        return error("Only buyer, seller, assigned courier or admin may review chat", 403)
    if request.method == "POST":
        if order["status"] in {"delivered", "accepted", "inspection failed", "cancelled"}:
            return error("Chat is read-only after delivery", 409)
        if user["role"] == "admin":
            return error("Admin review is read-only", 403)
        d = body()
        message = str(d.get("body", "")).strip()
        attachment = str(d.get("attachment", "")).strip()
        if not message and not attachment:
            return error("Message cannot be empty")
        conn.execute(
            "INSERT INTO messages(order_id,sender_id,sender_name,body,attachment,kind,created_at) VALUES(?,?,?,?,?,?,?)",
            (order_id, user["id"], user["name"], message[:2000], attachment, str(d.get("kind", "text")), now()),
        )
        log(conn, user, "chat message sent", "orders", order_id)
        conn.commit()
    rows = conn.execute("SELECT * FROM messages WHERE order_id=? ORDER BY id", (order_id,)).fetchall()
    return jsonify(messages=[as_dict(r) for r in rows],
                   read_only=order["status"] in {"delivered", "accepted", "inspection failed", "return requested", "cancelled"},
                   allowed=bool(is_participant), demo=DEMO_LABEL)


@api.post("/orders/<int:order_id>/return")
@auth
def request_return(conn, user, order_id):
    order, problem = order_access(conn, user, order_id)
    if problem:
        return problem
    if user["id"] != order["buyer_id"] and user["role"] != "admin":
        return error("Only the buyer may request a return", 403)
    if order["status"] not in {"delivered", "accepted", "inspection failed"}:
        return error("Receipt or inspection must precede a return", 409)
    if conn.execute("SELECT 1 FROM returns WHERE order_id=?", (order_id,)).fetchone():
        return error("A return already exists for this order", 409)
    d = body()
    reason = str(d.get("reason", ""))
    if reason not in {"wrong product", "defective", "incompatible", "damaged", "inspection failed"}:
        return error("Reason must be wrong product, defective, incompatible or damaged")
    evidence = str(d.get("evidence", "")).strip()
    if not evidence:
        return error("Return evidence is required")
    cur = conn.execute(
        "INSERT INTO returns(order_id,requester_id,reason,evidence,status,refund_status,pickup_status,created_at) "
        "VALUES(?,?,?,?,'requested','under review','not scheduled',?)",
        (order_id, order["buyer_id"], reason, evidence, now()),
    )
    conn.execute("UPDATE orders SET status='return requested' WHERE id=?", (order_id,))
    replan_id, count = create_replan(conn, order, cur.lastrowid)
    log(conn, user, "return requested with automatic replan", "orders", order_id,
        f"{reason}; case {replan_id}, {count} alternatives")
    conn.commit()
    return jsonify(ok=True, replan_case_id=replan_id,
                   note="Alternative plans require fresh buyer approval; no replacement order is created automatically.", demo=DEMO_LABEL)


@api.route("/returns", methods=["GET", "POST"])
@auth
def returns_view(conn, user):
    if request.method == "POST":
        return request_return(conn, user, int(body().get("order_id", 0) or 0))
    if user["role"] == "admin":
        rows = conn.execute("SELECT * FROM returns ORDER BY id DESC")
    else:
        rows = conn.execute(
            "SELECT r.* FROM returns r JOIN orders o ON o.id=r.order_id WHERE o.buyer_id=? OR o.seller_id=? ORDER BY r.id DESC",
            (user["id"], user["id"]))
    result = []
    for row in rows:
        item = as_dict(row)
        order = conn.execute("SELECT * FROM orders WHERE id=?", (row["order_id"],)).fetchone()
        item["buyer"] = order_view(conn, order)["buyer"] if order else "unknown"
        item["seller"] = order_view(conn, order)["seller"] if order else "unknown"
        result.append(item)
    return jsonify(returns=result)


@api.post("/returns/<int:return_id>/seller-response")
@auth
def seller_response(conn, user, return_id):
    row = conn.execute("SELECT * FROM returns WHERE id=?", (return_id,)).fetchone()
    if not row:
        return error("Return not found", 404)
    order = conn.execute("SELECT * FROM orders WHERE id=?", (row["order_id"],)).fetchone()
    if user["id"] != order["seller_id"] and user["role"] != "admin":
        return error("Only the seller may respond", 403)
    decision = str(body().get("decision", ""))
    if decision not in {"accept", "reject", "pickup scheduled", "dispute"}:
        return error("Invalid seller decision")
    status = "approved" if decision in ("accept", "pickup scheduled") else "disputed" if decision == "dispute" else "rejected"
    refund = "pending refund" if decision in ("accept", "pickup scheduled") else "disputed" if decision == "dispute" else "denied"
    pickup = "scheduled" if decision == "pickup scheduled" else row["pickup_status"]
    conn.execute("UPDATE returns SET seller_response=?,status=?,refund_status=?,pickup_status=? WHERE id=?",
                 (decision, status, refund, pickup, return_id))
    log(conn, user, "seller return response", "returns", return_id, decision)
    conn.commit()
    return jsonify(ok=True)


@api.post("/returns/<int:return_id>/refund")
@auth
def demo_refund(conn, user, return_id):
    if user["role"] != "admin":
        return error("Admin only", 403)
    row = conn.execute("SELECT * FROM returns WHERE id=?", (return_id,)).fetchone()
    if not row:
        return error("Return not found", 404)
    if conn.execute("SELECT 1 FROM payments WHERE order_id=? AND kind='refund' AND status='demo refunded'",
                    (row["order_id"],)).fetchone():
        return error("Demo refund already issued for this order", 409)
    paid = conn.execute(
        "SELECT COALESCE(SUM(amount),0) n FROM payments WHERE order_id=? AND kind='charge' AND status IN ('confirmed','settled')",
        (row["order_id"],)).fetchone()["n"]
    if paid <= 0:
        paid = conn.execute("SELECT amount FROM orders WHERE id=?", (row["order_id"],)).fetchone()["amount"]
    conn.execute("UPDATE returns SET refund_status='demo refunded',status='approved' WHERE id=?", (return_id,))
    conn.execute("INSERT INTO payments(order_id,amount,status,demo_reference,kind,created_at) VALUES(?,?,'demo refunded',?,'refund',?)",
                 (row["order_id"], paid, "REFUND-" + secrets.token_hex(4).upper(), now()))
    log(conn, user, "demo refund issued", "returns", return_id, f"{paid} demo units; no real funds transferred")
    conn.commit()
    return jsonify(ok=True, amount=paid, demo=DEMO_LABEL)


# --- Ranking and admin ---------------------------------------------------
def ranking(conn):
    rows = conn.execute(
        "SELECT c.id AS company_id,c.name,seller_id,COUNT(*) AS verified_events,ROUND(AVG(r.rating),2) AS rating,"
        "ROUND(AVG(r.quality),2) AS quality,ROUND(AVG(r.delivery),2) AS delivery,ROUND(AVG(r.returns),2) AS return_rate "
        "FROM recommendations r JOIN companies c ON c.id=r.seller_company_id WHERE r.verified=1 "
        "GROUP BY c.id,c.name,seller_id ORDER BY rating DESC,verified_events DESC"
    ).fetchall()
    return [as_dict(r) for r in rows]


@api.get("/ranking")
@auth
def company_ranking(conn, user):
    return jsonify(ranking=ranking(conn), note="Verified customer events only. No demand forecasting or production advice.")


@api.post("/admin/companies/<int:company_id>/decision")
@auth
def company_decision(conn, user, company_id):
    denial = audit_admin(conn, user)
    if denial:
        return denial
    decision = str(body().get("decision", ""))
    if decision not in {"approve", "reject"}:
        return error("Decision must be approve or reject")
    status = "approved" if decision == "approve" else "rejected"
    cur = conn.execute("UPDATE companies SET approval_status=?,verification_status=? WHERE id=?",
                       (status, "demo verified" if decision == "approve" else "rejected", company_id))
    if cur.rowcount != 1:
        return error("Company not found", 404)
    conn.execute("UPDATE users SET approved=? WHERE company_id=?", (1 if decision == "approve" else 0, company_id))
    log(conn, user, f"company {decision}", "companies", company_id)
    conn.commit()
    return jsonify(ok=True)


@api.get("/admin/audit")
@auth
def admin_audit(conn, user):
    denial = audit_admin(conn, user)
    if denial:
        return denial
    return jsonify(audit=[as_dict(r) for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 500")])


@api.post("/admin/fraud")
@auth
def admin_fraud(conn, user):
    denial = audit_admin(conn, user)
    if denial:
        return denial
    d = body()
    if not d.get("company_id") or not str(d.get("reason", "")).strip():
        return error("company_id and reason are required")
    try:
        company_id = int(d["company_id"])
    except (TypeError, ValueError):
        return error("company_id must be a number")
    if not conn.execute("SELECT 1 FROM companies WHERE id=?", (company_id,)).fetchone():
        return error("Company not found", 404)
    cur = conn.execute("INSERT INTO fraud_flags(company_id,entity,entity_id,reason,status,created_at) VALUES(?,?,?,?, 'open',?)",
                       (company_id, str(d.get("entity", ""))[:100], str(d.get("entity_id", ""))[:100], str(d["reason"])[:500], now()))
    log(conn, user, "fraud flag created", "fraud_flags", cur.lastrowid)
    conn.commit()
    return jsonify(id=cur.lastrowid, ok=True), 201


@api.post("/admin/complaints")
@auth
def admin_complaint(conn, user):
    d = body()
    if user["role"] == "admin":
        try:
            company_id = int(d.get("company_id", 0) or 0)
        except (TypeError, ValueError):
            return error("company_id must be a number")
        if not company_id or not conn.execute("SELECT 1 FROM companies WHERE id=?", (company_id,)).fetchone():
            return error("Select an existing company for the complaint")
    else:
        company = require_company(conn, user)
        if isinstance(company, tuple):
            return company
        company_id = company["id"]
    if not str(d.get("reason", "")).strip():
        return error("Complaint reason is required")
    cur = conn.execute("INSERT INTO complaints(company_id,order_id,reason,status,created_at) VALUES(?,?,?,'open',?)",
                       (company_id, d.get("order_id") or None, str(d["reason"])[:500], now()))
    log(conn, user, "complaint filed", "complaints", cur.lastrowid)
    conn.commit()
    return jsonify(id=cur.lastrowid, ok=True), 201


@api.post("/admin/complaints/<int:complaint_id>/status")
@auth
def complaint_status(conn, user, complaint_id):
    denial = audit_admin(conn, user)
    if denial:
        return denial
    status = str(body().get("status", ""))
    if status not in {"open", "investigating", "resolved"}:
        return error("Invalid status")
    cur = conn.execute("UPDATE complaints SET status=? WHERE id=?", (status, complaint_id))
    if cur.rowcount != 1:
        return error("Complaint not found", 404)
    log(conn, user, "complaint status updated", "complaints", complaint_id, status)
    conn.commit()
    return jsonify(ok=True)
