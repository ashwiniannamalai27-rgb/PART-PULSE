"""Core recovery planning and reservation helpers.

The planner operates on dictionaries so it can be used by the demo API and by
tests without coupling the core rules to a particular database adapter.
"""

from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import math
import re


_PUBLIC_HIDDEN_FIELDS = ("id", "company", "part", "machine", "status")


def _normalized(value):
    if value is None:
        return None
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def _nonnegative_number(row, field, fallback=None, default=None):
    value = row.get(field)
    if value is None and fallback:
        value = row.get(fallback)
    if value is None:
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def _token_similarity(query, candidate):
    query = _normalized(query)
    candidate = _normalized(candidate)
    if not query or not candidate:
        return 0.0
    if query == candidate:
        return 1.0
    query_tokens = re.findall(r"[a-z0-9]+", query)
    candidate_tokens = re.findall(r"[a-z0-9]+", candidate)
    if not query_tokens or not candidate_tokens:
        return SequenceMatcher(None, query, candidate).ratio()
    token_scores = [
        max(
            SequenceMatcher(None, token, candidate_token).ratio()
            for candidate_token in candidate_tokens
        )
        for token in query_tokens
    ]
    coverage = sum(score >= 0.76 for score in token_scores) / len(query_tokens)
    token_score = 0.75 * coverage + 0.25 * sum(token_scores) / len(token_scores)
    substring_score = (
        min(len(query), len(candidate)) / max(len(query), len(candidate))
        if query in candidate or candidate in query else 0.0
    )
    return max(SequenceMatcher(None, query, candidate).ratio(), token_score, substring_score)


def _identification_queries(query):
    if not isinstance(query, dict):
        return [("query", str(query or ""), 1.0)] if str(query or "").strip() else []
    aliases = (
        ("part", ("part", "part_name", "name"), 1.0),
        ("model", ("model", "model_number", "part_model"), 1.2),
        ("machine", ("machine", "machine_model"), 0.8),
        ("specifications", ("specifications", "specs", "technical_specifications"), 0.9),
    )
    queries = []
    for kind, keys, weight in aliases:
        for key in keys:
            value = query.get(key)
            if isinstance(value, dict):
                value = " ".join(
                    "{} {}".format(name, item)
                    for name, item in value.items() if item is not None
                )
            if value is not None and str(value).strip():
                queries.append((kind, str(value), weight))
                break
    return queries


def compatible(required, offered):
    """Compare specified requirements without treating missing data as a match."""
    offered = offered or {}
    mismatch = [
        key for key, value in (required or {}).items()
        if key in offered
        and _normalized(offered[key]) is not None
        and _normalized(offered[key]) != _normalized(value)
    ]
    unknown = [
        key for key in (required or {})
        if key not in offered or _normalized(offered[key]) is None
    ]
    reasons = []
    if mismatch:
        reasons.append("Mandatory specification mismatch: " + ", ".join(sorted(mismatch)))
    if unknown:
        reasons.append("Required specifications are unknown: " + ", ".join(sorted(unknown)))
    return {
        "mismatch": mismatch,
        "unknown": unknown,
        "eligible": not mismatch and not unknown,
        "engineer_approval_required": True,
        "reasons": reasons,
    }


def identify_candidates(query, rows, limit=5, threshold=0.45):
    """Rank records from supplied identifiers without inferring missing specifications."""
    queries = _identification_queries(query)
    if not queries:
        return []
    candidates = []
    for row in rows:
        specs = row.get("specs") or {}
        fields = {
            "part": row.get("part_name") or row.get("part"),
            "model": row.get("model_number") or row.get("model") or specs.get("model"),
            "machine": row.get("machine_model") or row.get("machine"),
            "specifications": " ".join(
                "{} {}".format(key, value)
                for key, value in specs.items() if value is not None
            ),
        }
        best_scores = []
        evidence = []
        for query_kind, query_text, weight in queries:
            field_scores = []
            for field, raw_value in fields.items():
                if raw_value is None:
                    continue
                score = _token_similarity(query_text, raw_value)
                field_scores.append((score, field, raw_value))
            if not field_scores:
                best_scores.append((0.0, weight))
                continue
            score, field, raw_value = max(field_scores, key=lambda match: match[0])
            best_scores.append((score, weight))
            if score >= threshold:
                evidence.append({
                    "field": field,
                    "value": str(raw_value),
                    "matched_query": query_kind,
                    "confidence": round(score, 4),
                })
        confidence = (
            sum(score * weight for score, weight in best_scores)
            / sum(weight for _, weight in best_scores)
        )
        if confidence >= threshold:
            candidates.append({
                "id": row.get("id"),
                "part": row.get("part_name") or row.get("part"),
                "model": row.get("model_number") or row.get("model") or specs.get("model"),
                "confidence": round(confidence, 4),
                "evidence": evidence,
                "manual_confirmation_required": True,
            })
    return sorted(candidates, key=lambda item: (-item["confidence"], str(item["id"])))[:limit]


def identify_from_text(extracted_text, rows, limit=5):
    """Match extracted OCR text; OCR itself is not simulated."""
    if not str(extracted_text or "").strip():
        return {
            "candidates": [],
            "manual_identification_required": True,
            "message": "No identifier text was extracted; enter a part name or model manually.",
        }
    candidates = identify_candidates(extracted_text, rows, limit=limit)
    result = {
        "candidates": candidates,
        "manual_identification_required": not candidates,
    }
    if not candidates:
        result["message"] = "No confident catalog match was found; enter identifiers manually."
    return result


def confirm_discovered_component(
    component, physical_evidence, inspection_passed, compatibility_result, owner_approved
):
    """Promote a potential source only after each required verification is present."""
    missing = []
    if not physical_evidence or not str(physical_evidence).strip():
        missing.append("physical evidence")
    if not inspection_passed:
        missing.append("inspection")
    if not (compatibility_result or {}).get("eligible"):
        missing.append("compatibility")
    if not owner_approved:
        missing.append("owner approval")
    result = dict(component)
    result["verification"] = {
        "physical_evidence": bool(physical_evidence and str(physical_evidence).strip()),
        "inspection_passed": bool(inspection_passed),
        "compatible": bool((compatibility_result or {}).get("eligible")),
        "owner_approved": bool(owner_approved),
    }
    if missing:
        result["status"] = "potential"
        result["missing_requirements"] = missing
        return result
    result["status"] = "verified"
    result["evidence"] = str(physical_evidence).strip()
    result["missing_requirements"] = []
    return result


def discover_machine_components(part, buyer, machines, bom_components):
    """Find potential matches from permissioned non-active machines and verified BOMs."""
    bom_matches = [
        bom for bom in bom_components
        if bom.get("verified")
        and _normalized(bom.get("part_model")) == _normalized(part)
    ]
    discoveries = []
    for machine in machines:
        if machine.get("company") == buyer or not machine.get("permission"):
            continue
        if machine.get("status") not in {"unused", "retired", "under_repair"}:
            continue
        for bom in bom_matches:
            if _normalized(machine.get("model")) != _normalized(bom.get("machine_model")):
                continue
            discoveries.append({
                "company": machine.get("company"),
                "machine_id": machine.get("id"),
                "machine_model": machine.get("model"),
                "machine_status": machine.get("status"),
                "part": bom.get("part_model"),
                "specs": dict(bom.get("specs") or {}),
                "manual_reference": bom.get("manual_reference"),
                "status": "potential",
                "orderable": False,
            })
    return discoveries


def respond_to_discovery(request_record, response, evidence=None, inventory_verified=False):
    """Record a targeted response without treating an unverified claim as stock."""
    if response not in {"available", "needs_check", "unavailable"}:
        raise ValueError("Response must be available, needs_check, or unavailable.")
    if response == "available" and not evidence:
        raise ValueError("Availability claims require physical or inventory evidence.")
    result = dict(request_record)
    result.update({
        "response": response,
        "evidence": evidence,
        "inventory_verified": bool(inventory_verified),
        "status": "pending_verification" if response == "available" else response,
        "orderable": False,
    })
    return result


def donor_protection(donor, replacement, transfer_quantity=1):
    """Check that a donor transfer is replenished safely before donor constraints."""
    reasons = []
    transfer_quantity = int(transfer_quantity)
    donor_qty = int(donor.get("qty", 0))
    donor_reserve = int(donor.get("reserve", 0))
    donor_reserved = int(donor.get("reserved_qty", 0))
    replacement_qty = int(replacement.get("qty", 0))
    replacement_reserve = int(replacement.get("reserve", 0))
    replacement_reserved = int(replacement.get("reserved_qty", 0))

    if transfer_quantity <= 0:
        reasons.append("Transfer quantity must be positive.")
    if not donor.get("consent"):
        reasons.append("Donor approval is required.")
    if donor_qty - donor_reserved < transfer_quantity:
        reasons.append("Donor stock is already reserved or unavailable.")
    if donor_qty - donor_reserved < donor_reserve:
        reasons.append("Replacement would not restore the donor minimum reserve.")
    criticality = _normalized(donor.get("criticality"))
    post_transfer_stock = donor_qty - donor_reserved - transfer_quantity
    if criticality in {"critical", "high"} and post_transfer_stock < donor_reserve:
        reasons.append("High-criticality donor stock cannot fall below its reserve before replenishment.")
    safe_hours = _nonnegative_number(donor, "safe_hours")
    replacement_eta = _nonnegative_number(replacement, "eta", fallback="hours")
    maintenance_due = donor.get("maintenance_due")
    maintenance_hours = donor.get("maintenance_due_hours")
    if isinstance(maintenance_due, bool):
        if maintenance_due:
            reasons.append("Donor maintenance is currently due.")
    elif isinstance(maintenance_due, (int, float)):
        if replacement_eta is None or replacement_eta > float(maintenance_due):
            reasons.append("Replacement arrives after the donor maintenance deadline.")
    elif maintenance_due:
        try:
            maintenance_time = _utc_datetime(maintenance_due)
        except (TypeError, ValueError):
            reasons.append("Donor maintenance schedule cannot be evaluated safely.")
        else:
            if replacement_eta is None:
                reasons.append("Replacement ETA is unknown relative to donor maintenance.")
            elif maintenance_time <= datetime.now(timezone.utc) + timedelta(hours=replacement_eta):
                reasons.append("Replacement arrives after the scheduled donor maintenance.")
    if maintenance_hours is not None and (
        replacement_eta is None or replacement_eta > float(maintenance_hours)
    ):
        reasons.append("Replacement arrives after the donor maintenance deadline.")
    if safe_hours is None or replacement_eta is None:
        reasons.append("Safe replenishment window or replacement ETA is unknown.")
    elif replacement_eta > safe_hours:
        reasons.append("Replacement arrives after the donor safe replenishment window.")
    if replacement_qty - replacement_reserved - replacement_reserve < transfer_quantity:
        reasons.append("Replacement supplier has insufficient surplus after its reserve.")
    if not compatible(
        donor.get("specs") or {}, replacement.get("specs") or {}
    )["eligible"]:
        reasons.append("Replacement specifications are missing or incompatible with the donor part.")
    return {"safe": not reasons, "reasons": reasons}


def _public_potential(row):
    public = dict(row)
    for key in public:
        if key not in _PUBLIC_HIDDEN_FIELDS:
            public[key] = {} if key == "specs" else None
    return public


def plans(rows, part, buyer, rate, excluded=(), required_specs=None):
    """Build safe direct and conditional proposals from current inventory evidence."""
    excluded = set(excluded or ())
    rate = max(0.0, float(rate))
    required = dict(required_specs or {})
    required.setdefault("model", part)
    candidates = [
        row for row in rows
        if _normalized(row.get("part")) == _normalized(part)
        and row.get("company") != buyer
        and row.get("id") not in excluded
    ]
    result = []
    hidden = []
    rejected = []
    verified = []
    for row in candidates:
        if row.get("status") != "verified":
            hidden.append(_public_potential(row))
            continue
        fit = compatible(required, row.get("specs"))
        if not fit["eligible"]:
            rejected.append({
                "source": row.get("id"),
                "reason": "; ".join(fit["reasons"]),
                "compatibility": fit,
            })
            continue
        metrics = {
            "hours": _nonnegative_number(row, "hours"),
            "price": _nonnegative_number(row, "price"),
            "delivery": _nonnegative_number(row, "delivery"),
            "additional": _nonnegative_number(row, "additional_cost", default=0.0),
        }
        if any(value is None for value in metrics.values()):
            rejected.append({
                "source": row.get("id"),
                "reason": "Required recovery ETA or cost data is missing or invalid.",
            })
            continue
        verified.append((row, metrics))
        qty = int(row.get("qty", 0))
        reserve = int(row.get("reserve", 0))
        reserved = int(row.get("reserved_qty", 0))
        if qty - reserve - reserved <= 0:
            continue
        hours = metrics["hours"]
        additional = metrics["additional"]
        cost = (
            metrics["price"] + metrics["delivery"]
            + rate * hours + additional
        )
        result.append({
            "kind": "direct",
            "source": row.get("id"),
            "replacement": None,
            "hours": hours,
            "cost": cost,
            "cost_breakdown": {
                "part": metrics["price"],
                "transport": metrics["delivery"],
                "downtime": rate * hours,
                "additional": additional,
            },
            "compatibility": fit,
            "approval_required": ["engineer", "buyer", "supplier"],
        })

    for donor, donor_metrics in verified:
        if int(donor.get("qty", 0)) - int(donor.get("reserved_qty", 0)) <= 0:
            continue
        if (
            int(donor.get("qty", 0)) - int(donor.get("reserve", 0))
            - int(donor.get("reserved_qty", 0)) > 0
        ):
            continue
        for replacement, replacement_metrics in verified:
            if replacement.get("company") == donor.get("company"):
                continue
            protection = donor_protection(donor, replacement)
            if not protection["safe"]:
                rejected.append({
                    "source": donor.get("id"),
                    "replacement": replacement.get("id"),
                    "reason": "; ".join(protection["reasons"]),
                })
                continue
            hours = donor_metrics["hours"]
            replacement_hours = _nonnegative_number(replacement, "eta", fallback="hours")
            donor_fit = compatible(required, donor.get("specs"))
            cost = (
                donor_metrics["price"] + donor_metrics["delivery"]
                + replacement_metrics["price"] + replacement_metrics["delivery"]
                + rate * hours
                + donor_metrics["additional"] + replacement_metrics["additional"]
            )
            result.append({
                "kind": "conditional chain",
                "source": donor.get("id"),
                "replacement": replacement.get("id"),
                "hours": hours,
                "replacement_hours": replacement_hours,
                "cost": cost,
                "cost_breakdown": {
                    "part": donor_metrics["price"] + replacement_metrics["price"],
                    "transport": donor_metrics["delivery"] + replacement_metrics["delivery"],
                    "downtime": rate * hours,
                    "additional": donor_metrics["additional"] + replacement_metrics["additional"],
                },
                "compatibility": donor_fit,
                "donor_protection": protection,
                "approval_required": ["engineer", "buyer", "donor", "replacement_supplier"],
                "replacement_must_be_reserved_before_dispatch": True,
            })

    result.sort(key=lambda plan: (plan["cost"], plan["hours"], str(plan["source"])))
    direct_costs = [plan["cost"] for plan in result if plan["kind"] == "direct"]
    baseline = min(direct_costs) if direct_costs else None
    for plan in result:
        plan["estimated_savings_vs_direct_only"] = (
            round(baseline - plan["cost"], 2) if baseline is not None else None
        )
    return {
        "plans": result,
        "primary": result[0] if result else None,
        "backups": result[1:],
        "baseline": {
            "definition": "Lowest feasible direct-stock-only plan using the same cost formula.",
            "cost": baseline,
        },
        "hidden": hidden,
        "rejected": rejected,
        "no_safe_plan": not result,
    }


def _utc_datetime(value):
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def approvals_satisfied(approvals, required_roles):
    """Require an affirmative, independent decision for every participating role."""
    decisions = {
        approval.get("role"): approval.get("decision")
        for approval in approvals or ()
    }
    missing = [
        role for role in required_roles
        if decisions.get(role) not in (True, "approved")
    ]
    return {"approved": not missing, "missing_roles": missing}


def dispatch_allowed(plan, approvals, replacement_reserved=False):
    required = list(plan.get("approval_required", ()))
    approval_result = approvals_satisfied(approvals, required)
    reasons = []
    if not approval_result["approved"]:
        reasons.append("Required approvals are missing: " + ", ".join(approval_result["missing_roles"]))
    if plan.get("kind") == "conditional chain" and not replacement_reserved:
        reasons.append("Replacement stock must be reserved before donor dispatch.")
    return {"allowed": not reasons, "reasons": reasons}


def replan_after_failure(
    rows, part, buyer, rate, failed_source, failure_stage, required_specs=None
):
    """Recalculate options after a failure; replacement orders still require approval."""
    if failure_stage not in {"before_dispatch", "after_dispatch", "delivery", "inspection", "return"}:
        raise ValueError("Unsupported recovery failure stage.")
    result = plans(
        rows, part, buyer, rate, excluded={failed_source}, required_specs=required_specs
    )
    return {
        "failure_stage": failure_stage,
        "excluded_sources": [failed_source],
        "donor_risk": failure_stage in {"after_dispatch", "delivery", "inspection", "return"},
        "release_undispatched_reservations": failure_stage == "before_dispatch",
        "replacement_order_requires_approval": True,
        "recovery": result,
        "notification_required": True,
    }


def handle_supplier_cancellation(plan, failed_supplier, donor_dispatched):
    """Describe safe cancellation handling for a linked plan without auto-ordering."""
    if plan.get("kind") != "conditional chain":
        raise ValueError("Supplier cancellation handling requires a conditional rescue chain.")
    participants = {plan.get("source"), plan.get("replacement")}
    if failed_supplier not in participants:
        raise ValueError("The cancelled supplier is not part of this recovery plan.")
    if plan.get("kind") == "conditional chain" and donor_dispatched:
        state = "donor_risk"
    else:
        state = "cancelled"
    return {
        "state": state,
        "failed_supplier": failed_supplier,
        "release_undispatched_reservations": not donor_dispatched,
        "preserve_dispatched_physical_commitments": bool(donor_dispatched),
        "donor_risk": state == "donor_risk",
        "replan_required": True,
        "exclude_failed_supplier": True,
        "replacement_order_requires_approval": True,
    }


def _begin_immediate(connection):
    if connection.in_transaction:
        raise RuntimeError("Reservation operations require a connection with no active transaction.")
    connection.execute("BEGIN IMMEDIATE")


def reserve_plan(connection, plan_id, items, expires_at, now=None):
    """Atomically reserve every item in a plan using the documented SQLite schema."""
    expiry = _utc_datetime(expires_at)
    current = _utc_datetime(now or datetime.now(timezone.utc))
    if expiry <= current:
        raise ValueError("Reservation expiry must be in the future.")
    if not items:
        raise ValueError("At least one stock item is required.")
    requested = {}
    for item in items:
        part_id = item["part_id"]
        quantity = item["quantity"]
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Reservation quantities must be positive integers.")
        requested[part_id] = requested.get(part_id, 0) + quantity
    normalized_items = list(requested.items())

    _begin_immediate(connection)
    try:
        now_text = current.isoformat()
        expiry_text = expiry.isoformat()
        connection.execute(
            "UPDATE reservations SET status='expired' "
            "WHERE status='reserved' AND expires_at <= ?",
            (now_text,),
        )
        existing = connection.execute(
            "SELECT id, part_id, quantity, expires_at, status FROM reservations "
            "WHERE plan_id=? ORDER BY id",
            (plan_id,),
        ).fetchall()
        if existing:
            existing_items = sorted(
                (row[1], int(row[2])) for row in existing if row[4] == "reserved"
            )
            if (
                len(existing_items) == len(existing)
                and existing_items == sorted(normalized_items)
                and all(_utc_datetime(row[3]) == expiry for row in existing)
            ):
                ids = [row[0] for row in existing]
                connection.commit()
                return ids
            raise ValueError("This plan already has reservations in a different state.")
        for part_id, quantity in normalized_items:
            part = connection.execute(
                "SELECT quantity, reserve FROM parts WHERE id=?", (part_id,)
            ).fetchone()
            if part is None:
                raise ValueError("Stock item does not exist: {}".format(part_id))
            reserved = connection.execute(
                "SELECT COALESCE(SUM(quantity), 0) FROM reservations "
                "WHERE part_id=? AND status='reserved' AND expires_at > ?",
                (part_id, now_text),
            ).fetchone()[0]
            if int(part[0]) - int(part[1]) - int(reserved) < quantity:
                raise ValueError("Insufficient unreserved stock for item {}.".format(part_id))
        reservation_ids = []
        for part_id, quantity in normalized_items:
            cursor = connection.execute(
                "INSERT INTO reservations(plan_id, part_id, quantity, expires_at, status) "
                "VALUES(?, ?, ?, ?, 'reserved')",
                (plan_id, part_id, quantity, expiry_text),
            )
            reservation_ids.append(cursor.lastrowid)
        connection.commit()
        return reservation_ids
    except Exception:
        connection.rollback()
        raise


def cancel_reservations(connection, plan_id):
    """Release undispatched reservations for a plan; repeated calls are safe."""
    _begin_immediate(connection)
    try:
        cursor = connection.execute(
            "UPDATE reservations SET status='cancelled' "
            "WHERE plan_id=? AND status='reserved'",
            (plan_id,),
        )
        connection.commit()
        return cursor.rowcount
    except Exception:
        connection.rollback()
        raise


def expire_reservations(connection, now=None):
    """Expire elapsed reservations without changing physical stock quantities."""
    current = _utc_datetime(now or datetime.now(timezone.utc)).isoformat()
    _begin_immediate(connection)
    try:
        cursor = connection.execute(
            "UPDATE reservations SET status='expired' "
            "WHERE status='reserved' AND expires_at <= ?",
            (current,),
        )
        connection.commit()
        return cursor.rowcount
    except Exception:
        connection.rollback()
        raise
