import unittest
import json
import os
import sqlite3
import tempfile
import threading

from engine import (
    approvals_satisfied,
    cancel_reservations,
    compatible,
    confirm_discovered_component,
    discover_machine_components,
    dispatch_allowed,
    donor_protection,
    expire_reservations,
    identify_candidates,
    identify_from_text,
    handle_supplier_cancellation,
    plans,
    replan_after_failure,
    respond_to_discovery,
    reserve_plan,
)

def stock(i, company, qty, reserve, hours, status='verified'):
    return dict(id=i,company=company,part='X',qty=qty,reserve=reserve,hours=hours,status=status,price=100,delivery=10,consent=True,safe_hours=10,specs={'model':'X'})

class EngineTests(unittest.TestCase):
    def test_mismatch(self):
        self.assertFalse(compatible({'model':'X'},{'model':'Y'})['eligible'])
    def test_unknown(self):
        self.assertFalse(compatible({'model':'X','size':5},{'model':'X'})['eligible'])
    def test_chain_and_direct(self):
        p=plans([stock(1,'B',1,1,1),stock(2,'C',4,1,5)],'X','A',100)['plans']
        self.assertEqual({x['kind'] for x in p},{'direct','conditional chain'})
    def test_unsafe_replacement(self):
        p=plans([stock(1,'B',1,1,1),stock(2,'C',4,1,15)],'X','A',100)['plans']
        self.assertEqual([x['kind'] for x in p],['direct'])
    def test_scheduled_maintenance_before_replenishment_rejects_chain(self):
        donor = stock(1, 'B', 1, 1, 1)
        donor['maintenance_due'] = 2
        replacement = stock(2, 'C', 4, 1, 5)
        result = donor_protection(donor, replacement)
        self.assertFalse(result['safe'])
        self.assertIn('maintenance', ' '.join(result['reasons']).lower())

    def test_critical_donor_cannot_temporarily_breach_minimum_reserve(self):
        donor = stock(1, 'B', 1, 1, 1)
        donor['criticality'] = 'critical'
        replacement = stock(2, 'C', 4, 1, 5)
        result = donor_protection(donor, replacement)
        self.assertFalse(result['safe'])
        self.assertTrue(any('criticality' in reason for reason in result['reasons']))
    def test_hidden(self):
        p=plans([stock(1,'B',1,0,1,'potential')],'X','A',100)
        self.assertFalse(p['plans']); self.assertEqual(len(p['hidden']),1)
        self.assertIn('qty', p['hidden'][0])
        self.assertIsNone(p['hidden'][0]['qty'])
        self.assertEqual(p['hidden'][0]['specs'], {})
    def test_excluded(self):
        self.assertFalse(plans([stock(1,'B',2,0,1)],'X','A',100,[1])['plans'])

    def test_legacy_plans_call_and_response_shape_remain_available(self):
        source = stock(1, 'B', 3, 0, 2)
        result = plans([source], 'X', 'A', 100, [])
        self.assertTrue({'plans', 'hidden'}.issubset(result))
        plan = result['plans'][0]
        self.assertTrue({'kind', 'source', 'replacement', 'hours', 'cost'}.issubset(plan))
        self.assertEqual(
            (plan['kind'], plan['source'], plan['replacement'], plan['hours'], plan['cost']),
            ('direct', 1, None, 2.0, 310.0),
        )
        json.dumps(result)

    def test_all_unverified_legacy_sources_remain_in_hidden_results(self):
        row = stock(1, 'B', 1, 0, 1, 'awaiting_inspection')
        row['evidence'] = 'private inspection report'
        result = plans([row], 'X', 'A', 100)
        self.assertEqual(len(result['hidden']), 1)
        self.assertEqual(result['hidden'][0]['status'], 'awaiting_inspection')
        self.assertEqual(set(result['hidden'][0]), set(row))
        self.assertIsNone(result['hidden'][0]['evidence'])

    def test_compatibility_reports_unknown_and_requires_engineer_approval(self):
        result = compatible({'model': 'X', 'material': 'steel'}, {'model': 'X'})
        self.assertEqual(result['unknown'], ['material'])
        self.assertFalse(result['eligible'])
        self.assertTrue(result['engineer_approval_required'])

    def test_incompatible_stock_is_rejected_with_reason(self):
        row = stock(1, 'B', 3, 0, 1)
        row['specs']['material'] = 'aluminum'
        result = plans([row], 'X', 'A', 100, required_specs={'model': 'X', 'material': 'steel'})
        self.assertFalse(result['plans'])
        self.assertIn('mismatch', result['rejected'][0]['reason'])

    def test_missing_eta_or_price_is_not_assumed_to_be_zero(self):
        row = stock(1, 'B', 3, 0, 1)
        row.pop('price')
        row.pop('hours')
        result = plans([row], 'X', 'A', 100)
        self.assertFalse(result['plans'])
        self.assertIn('missing or invalid', result['rejected'][0]['reason'])

    def test_identification_returns_evidence_and_manual_fallback(self):
        rows = [stock(1, 'B', 2, 0, 1)]
        candidates = identify_candidates('X', rows)
        self.assertEqual(candidates[0]['id'], 1)
        self.assertTrue(candidates[0]['evidence'])
        self.assertTrue(identify_from_text('', rows)['manual_identification_required'])
        self.assertTrue(
            identify_from_text('unmatched identifier', rows)['manual_identification_required']
        )

    def test_identification_matches_model_number_and_structured_specifications(self):
        row = stock(1, 'B', 2, 0, 1)
        row.update(part='Deep groove bearing', model='6205-2RS', machine='Pump M4')
        row['specs'] = {'model': '6205-2RS', 'material': 'stainless steel', 'bore': '25 mm'}
        result = identify_candidates(
            {'model_number': '6205-2RS', 'specifications': {'material': 'stainless steel'}},
            [row],
        )
        self.assertEqual(result[0]['id'], 1)
        self.assertEqual(result[0]['model'], '6205-2RS')
        self.assertTrue({item['matched_query'] for item in result[0]['evidence']} >= {'model', 'specifications'})

    def test_identification_supports_noisy_multiword_text_without_inventing_specs(self):
        row = stock(1, 'B', 2, 0, 1)
        row.update(part='Deep groove ball bearing', model='BR6205', machine='Pump M4')
        row['specs'] = {'model': 'BR6205', 'bore': '25 mm'}
        result = identify_candidates('deep groove bearing BR6205', [row])
        self.assertEqual(result[0]['id'], 1)
        self.assertEqual(result[0]['evidence'][0]['value'], 'Deep groove ball bearing')
        self.assertNotIn('material', result[0])


    def test_discovered_component_requires_all_verification(self):
        component = {'id': 4, 'status': 'potential'}
        compatibility = compatible({'model': 'X'}, {'model': 'X'})
        pending = confirm_discovered_component(component, 'photo ref', True, compatibility, False)
        self.assertEqual(pending['status'], 'potential')
        self.assertIn('owner approval', pending['missing_requirements'])
        verified = confirm_discovered_component(component, 'photo ref', True, compatibility, True)
        self.assertEqual(verified['status'], 'verified')

    def test_machine_discovery_requires_verified_bom_and_owner_permission(self):
        machines = [
            {'id': 1, 'company': 'B', 'model': 'Pump-1', 'status': 'retired', 'permission': True},
            {'id': 2, 'company': 'C', 'model': 'Pump-1', 'status': 'active', 'permission': True},
            {'id': 3, 'company': 'D', 'model': 'Pump-1', 'status': 'retired', 'permission': False},
        ]
        bom = [{'machine_model': 'Pump-1', 'part_model': 'X', 'verified': True, 'specs': {'model': 'X'}}]
        found = discover_machine_components('X', 'A', machines, bom)
        self.assertEqual([item['machine_id'] for item in found], [1])
        self.assertFalse(found[0]['orderable'])

    def test_discovery_reply_is_not_stock_until_verified(self):
        with self.assertRaises(ValueError):
            respond_to_discovery({'id': 1}, 'available')
        response = respond_to_discovery({'id': 1}, 'available', evidence='record-1', inventory_verified=True)
        self.assertEqual(response['status'], 'pending_verification')
        self.assertFalse(response['orderable'])

    def test_chain_requires_independent_approvals_and_reserved_replacement(self):
        proposal = plans(
            [stock(1, 'B', 1, 1, 1), stock(2, 'C', 4, 1, 5)], 'X', 'A', 100
        )['plans']
        chain = next(item for item in proposal if item['kind'] == 'conditional chain')
        approvals = [{'role': role, 'decision': 'approved'} for role in chain['approval_required']]
        self.assertFalse(dispatch_allowed(chain, approvals)['allowed'])
        self.assertTrue(dispatch_allowed(chain, approvals, replacement_reserved=True)['allowed'])
        self.assertFalse(approvals_satisfied(approvals[:-1], chain['approval_required'])['approved'])

    def test_seed_style_br6205_scenario_has_surplus_direct_and_safe_chain(self):
        donor = stock(1, 'Factory B', 1, 1, 1)
        supplier = stock(2, 'Factory C', 5, 1, 8)
        for row in (donor, supplier):
            row.update(part='BR6205', price=850, delivery=100, safe_hours=12)
            row['specs'] = {'model': 'BR6205', 'material': 'steel', 'bore': '25 mm'}
        result = plans([donor, supplier], 'BR6205', 'Factory A', 1000)
        self.assertEqual({item['kind'] for item in result['plans']}, {'direct', 'conditional chain'})
        direct = next(item for item in result['plans'] if item['kind'] == 'direct')
        chain = next(item for item in result['plans'] if item['kind'] == 'conditional chain')
        self.assertEqual(direct['source'], 2)
        self.assertEqual(direct['cost'], 8950)
        self.assertEqual((chain['source'], chain['replacement']), (1, 2))
        self.assertEqual(chain['cost'], 2900)
        self.assertTrue(chain['donor_protection']['safe'])

    def make_reservation_db(self):
        handle, path = tempfile.mkstemp(suffix='.sqlite')
        os.close(handle)
        connection = sqlite3.connect(path, timeout=5)
        connection.execute('CREATE TABLE parts(id INTEGER PRIMARY KEY, quantity INTEGER, reserve INTEGER)')
        connection.execute(
            'CREATE TABLE reservations(id INTEGER PRIMARY KEY, plan_id INTEGER, part_id INTEGER, '
            'quantity INTEGER, expires_at TEXT, status TEXT)'
        )
        connection.execute('INSERT INTO parts VALUES(1, 3, 1)')
        connection.commit()
        return connection, path

    def test_reservation_expiry_and_idempotent_cancellation(self):
        connection, path = self.make_reservation_db()
        try:
            first = reserve_plan(connection, 10, [{'part_id': 1, 'quantity': 1}],
                                  '2030-01-01T00:00:00+00:00', now='2029-01-01T00:00:00+00:00')
            retry = reserve_plan(connection, 10, [{'part_id': 1, 'quantity': 1}],
                                  '2030-01-01T00:00:00+00:00', now='2029-01-01T00:00:00+00:00')
            self.assertEqual(first, retry)
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM reservations').fetchone()[0], 1)
            self.assertEqual(expire_reservations(connection, '2031-01-01T00:00:00+00:00'), 1)
            self.assertEqual(cancel_reservations(connection, 10), 0)
            reserve_plan(connection, 11, [{'part_id': 1, 'quantity': 1}],
                         '2032-01-01T00:00:00+00:00', now='2031-01-01T00:00:00+00:00')
            self.assertEqual(cancel_reservations(connection, 11), 1)
            self.assertEqual(cancel_reservations(connection, 11), 0)
        finally:
            connection.close()
            os.remove(path)

    def test_reservations_are_atomic_and_do_not_oversell_concurrently(self):
        connection, path = self.make_reservation_db()
        connection.close()
        barrier = threading.Barrier(2)
        outcomes = []
        lock = threading.Lock()

        def attempt(plan_id):
            db = sqlite3.connect(path, timeout=5)
            barrier.wait()
            try:
                reserve_plan(db, plan_id, [{'part_id': 1, 'quantity': 2}],
                             '2030-01-01T00:00:00+00:00', now='2029-01-01T00:00:00+00:00')
                outcome = 'reserved'
            except ValueError:
                outcome = 'rejected'
            finally:
                db.close()
            with lock:
                outcomes.append(outcome)

        workers = [threading.Thread(target=attempt, args=(i,)) for i in (1, 2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        try:
            self.assertCountEqual(outcomes, ['reserved', 'rejected'])
            db = sqlite3.connect(path)
            self.assertEqual(db.execute(
                "SELECT COALESCE(SUM(quantity), 0) FROM reservations WHERE status='reserved'"
            ).fetchone()[0], 2)
            db.close()
        finally:
            os.remove(path)

    def test_replanning_excludes_failed_supplier_and_reports_no_safe_plan(self):
        rows = [stock(1, 'B', 2, 0, 1), stock(2, 'C', 2, 0, 2)]
        replanned = plans(rows, 'X', 'A', 100, excluded=[1])
        self.assertEqual({item['source'] for item in replanned['plans']}, {2})
        none = plans(rows, 'X', 'A', 100, excluded=[1, 2])
        self.assertTrue(none['no_safe_plan'])
        self.assertIsNone(none['primary'])

    def test_failure_replanning_flags_risk_without_auto_order(self):
        rows = [stock(1, 'B', 2, 0, 1), stock(2, 'C', 2, 0, 2)]
        result = replan_after_failure(rows, 'X', 'A', 100, 1, 'after_dispatch')
        self.assertTrue(result['donor_risk'])
        self.assertTrue(result['replacement_order_requires_approval'])
        self.assertEqual(result['recovery']['plans'][0]['source'], 2)

    def test_chain_supplier_cancellation_before_and_after_donor_dispatch(self):
        chain = {'kind': 'conditional chain', 'source': 1, 'replacement': 2}
        before = handle_supplier_cancellation(chain, 2, donor_dispatched=False)
        self.assertEqual(before['state'], 'cancelled')
        self.assertTrue(before['release_undispatched_reservations'])
        self.assertFalse(before['donor_risk'])
        after = handle_supplier_cancellation(chain, 2, donor_dispatched=True)
        self.assertEqual(after['state'], 'donor_risk')
        self.assertFalse(after['release_undispatched_reservations'])
        self.assertTrue(after['preserve_dispatched_physical_commitments'])
        self.assertTrue(after['replacement_order_requires_approval'])
