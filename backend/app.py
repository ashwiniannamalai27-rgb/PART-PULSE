"""PART PULSE Flask entry point.

The application blueprint (application.py) implements the target workflows and
is registered under /api. The small compatibility routes below preserve the
starter API contract while using the new application data layer. Core engine
code remains untouched in engine.py.
"""
from __future__ import annotations

import os

from flask import Flask, jsonify, request, session
from werkzeug.security import generate_password_hash

from application import (
    api as application_api,
    company_for_user,
    core_plans,
    db,
    engine_rows,
    logout_company,
    now,
    save_plan_results,
    safe_hidden,
)
from schema import init_schema, connect

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "local-demo-only-change-me")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
init_schema()
app.register_blueprint(application_api, url_prefix="/api")


@app.before_request
def require_login():
    # Application routes enforce their own auth; these are the legacy aliases.
    public = {"/api/login", "/api/register", "/api/auth/login", "/api/auth/register"}
    segments = request.path.strip("/").split("/")
    public_get = request.method == "GET" and (
        request.path in {"/api/catalogue", "/api/companies"}
        or (len(segments) == 3 and segments[:2] == ["api", "companies"] and segments[2].isdigit())
        or (len(segments) == 4 and segments[:2] == ["api", "parts"]
            and segments[2].isdigit() and segments[3] == "passport")
    )
    if public_get:
        return None
    if request.path.startswith("/api/") and request.path not in public and not session.get("user"):
        return jsonify(error="Login required"), 401
    return None


# --- Legacy-compatible aliases -------------------------------------------
@app.post("/api/login")
def legacy_login():
    from application import login_company
    return login_company()


@app.post("/api/register")
def legacy_register():
    d = request.get_json(silent=True) or {}
    name = str(d.get("name", "")).strip()
    if not name:
        return jsonify(error="Name is required"), 400
    compat = {
        "company_name": name,
        "representative": name,
        "email": str(d.get("email", "demo@partpulse.local")),
        "phone": str(d.get("phone", "+91-00000-00000")),
        "password": str(d.get("password", "")),
        "business_type": str(d.get("business_type", "unknown")),
        "gstin": str(d.get("gstin", "")),
        "udyam": str(d.get("udyam", "")),
    }
    from application import register_company
    # register_company reads request.json; temporarily substitute compatibility payload.
    original = request._get_json_for_legacy if hasattr(request, "_get_json_for_legacy") else None
    request.get_json = lambda *a, **k: compat  # type: ignore[assignment]
    try:
        return register_company()
    finally:
        if original is not None:
            request.get_json = original  # type: ignore[assignment]


@app.post("/api/logout")
def legacy_logout():
    return logout_company()


@app.post("/api/approve")
def legacy_approve():
    if session.get("role", "") != "admin" and session.get("user") != "admin":
        return jsonify(error="Forbidden"), 403
    name = str((request.get_json(silent=True) or {}).get("name", "")).strip()
    conn = db()
    try:
        user = conn.execute("SELECT * FROM users WHERE name=?", (name,)).fetchone()
        if not user:
            return jsonify(error="Account not found"), 404
        conn.execute("UPDATE users SET approved=1 WHERE id=?", (user["id"],))
        if user["company_id"]:
            conn.execute("UPDATE companies SET approval_status='approved',verification_status='demo verified' WHERE id=?",
                         (user["company_id"],))
        conn.commit()
        return jsonify(ok=True)
    finally:
        conn.close()


@app.post("/api/confirm")
def legacy_confirm():
    return jsonify(error="Evidence alone cannot publish potential stock; use targeted discovery verification and independent engineer approval."), 409


@app.post("/api/search")
def legacy_search():
    d = request.get_json(silent=True) or {}
    part_model = str(d.get("part", "")).strip()
    if not part_model:
        return jsonify(error="part is required"), 400
    try:
        rate = max(0, float(d.get("rate", 1000)))
    except (TypeError, ValueError):
        return jsonify(error="rate must be a number"), 400
    conn = db()
    try:
        result = core_plans(engine_rows(conn), part_model, session.get("user", ""), rate, d.get("excluded", []))
        return jsonify(plans=result["plans"], hidden=safe_hidden(result.get("hidden", []), conn))
    finally:
        conn.close()


@app.post("/api/order")
def legacy_order():
    d = request.get_json(silent=True) or {}
    if not d.get("engineer_approved"):
        return jsonify(error="Engineer approval required"), 400
    conn = db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        user = conn.execute("SELECT * FROM users WHERE name=?", (session.get("user"),)).fetchone()
        if not user:
            conn.rollback()
            return jsonify(error="Login required"), 401
        part_model = str(d.get("part", "")).strip()
        options = core_plans(engine_rows(conn), part_model, user["name"], 1000)["plans"]
        selected = next((p for p in options if p["source"] == int(d.get("source", 0) or 0)
                         and p["replacement"] == d.get("replacement")), None)
        if not selected:
            conn.rollback()
            return jsonify(error="Plan no longer available"), 409
        if selected["replacement"] is not None:
            conn.rollback()
            return jsonify(error="Conditional plans require the current approval and reservation workflow."), 409
        case = conn.execute(
            "INSERT INTO recovery_cases(buyer_id,part_model,required_specs_json,machine_model,quantity,location,urgency,downtime_rate,status,created_at) "
            "VALUES(?,?,?,?,1,'unknown','high',1000,'ordered',?)",
            (user["id"], part_model, '{"model":"' + part_model + '"}', "unknown", now()),
        )
        saved = save_plan_results(conn, case.lastrowid, {"plans": [selected]})
        plan_id = saved[0]["id"]
        conn.execute("UPDATE recovery_plans SET status='reserved' WHERE id=?", (plan_id,))
        source = conn.execute("SELECT * FROM parts WHERE id=?", (selected["source"],)).fetchone()
        held = conn.execute(
            "SELECT COALESCE(SUM(quantity),0) AS quantity FROM reservations "
            "WHERE part_id=? AND status='active' AND (expires_at='' OR expires_at>?)",
            (selected["source"], now()),
        ).fetchone()["quantity"]
        if not source or source["status"] not in {"active", "verified"} or source["quantity"] - source["reserve"] - held < 1:
            conn.rollback()
            return jsonify(error="Stock no longer available"), 409
        seller = conn.execute("SELECT id FROM users WHERE company_id=? AND role='company' AND approved=1 AND active=1 LIMIT 1",
                              (source["company_id"],)).fetchone()
        if not seller:
            conn.rollback()
            return jsonify(error="Seller account not found"), 409
        cur = conn.execute(
            "INSERT INTO orders(plan_id,case_id,buyer_id,seller_id,seller_company_id,source_part_id,replacement_part_id,"
            "status,amount,part_model,engineering_approved,created_at) VALUES(?,?,?,?,?,?,?,'reserved',?,?,1,?)",
            (plan_id, case.lastrowid, user["id"], seller["id"], source["company_id"], source["id"],
             selected.get("replacement"), selected["cost"], part_model, now()),
        )
        changed = conn.execute(
            "UPDATE parts SET quantity=quantity-1,updated_at=? WHERE id=? AND quantity-reserve>=?",
            (now(), source["id"], held + 1),
        )
        if changed.rowcount != 1:
            conn.rollback()
            return jsonify(error="Stock no longer available"), 409
        conn.commit()
        return jsonify(id=cur.lastrowid)
    except Exception:
        conn.rollback()
        return jsonify(error="Order creation failed"), 409
    finally:
        conn.close()


@app.route("/api/order/<int:order_id>/chat", methods=["GET", "POST"])
def legacy_chat(order_id):
    from application import order_chat
    return order_chat(order_id)


@app.post("/api/order/<int:order_id>/status")
def legacy_status(order_id):
    d = request.get_json(silent=True) or {}
    target = str(d.get("status", ""))
    conn = db()
    try:
        order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not order:
            return jsonify(error="Not found"), 404
        user = conn.execute("SELECT * FROM users WHERE name=?", (session.get("user"),)).fetchone()
        seller_ok = user and user["id"] == order["seller_id"] and target in ("dispatched", "delivered")
        buyer_ok = user and user["id"] == order["buyer_id"] and target in ("accepted", "return requested")
        if not (seller_ok or buyer_ok):
            return jsonify(error="Invalid transition"), 403
        if target == "return requested":
            from application import request_return
            original = request.get_json
            request.get_json = lambda *a, **k: {"reason": "incompatible", "evidence": "legacy status request"}  # type: ignore[assignment]
            try:
                return request_return(order_id)
            finally:
                request.get_json = original  # type: ignore[assignment]
        conn.execute("UPDATE orders SET status=? WHERE id=?", (target, order_id))
        if target == "accepted":
            from application import order_view
            return jsonify(order=order_view(conn, conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone(), user))
        conn.commit()
        return jsonify(ok=True)
    finally:
        conn.close()


if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 5000)))
