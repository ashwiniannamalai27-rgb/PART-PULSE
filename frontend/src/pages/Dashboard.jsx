import React, { useState } from 'react'
import { AlertTriangle, ArrowRight, Banknote, Boxes, Building2, ClipboardList, PackageCheck, RotateCcw, ShieldCheck, Truck, Wallet } from 'lucide-react'
import { api, formatDateTime, formatMoney } from '../api.js'
import { Button, EmptyState, Field, InfoBanner, Input, Section, StatCard, StatusPill } from '../components/ui.jsx'

export default function Dashboard({ data, refresh, onNavigate, notify }) {
  const [otp, setOtp] = useState('')
  const [demoOtp, setDemoOtp] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const isAdmin = data.role === 'admin'
  const metrics = data.metrics || {}

  const verificationStatus = (data.company?.verification_status || 'pending').toLowerCase()
  const isVerified = verificationStatus === 'demo verified'
  const isRejected = verificationStatus === 'rejected'

  async function run(action, success) {
    setBusy(true); setError('')
    try {
      await action()
      if (success) notify(success)
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  if (isAdmin) {
    return (
      <div className="page-stack">
        <div className="page-heading">
          <div>
            <span className="eyebrow">ADMIN CONTROL ROOM</span>
            <h1>Platform oversight</h1>
            <p className="muted">Verification, monitoring and audit across the demo network.</p>
          </div>
          <Button icon={ClipboardList} onClick={() => onNavigate('admin')}>Open admin console</Button>
        </div>
        <div className="stat-grid">
          <StatCard icon={Building2} label="Companies" value={data.companies?.length ?? 0} />
          <StatCard icon={ShieldCheck} label="Pending approvals" value={data.pending_companies?.length ?? 0} tone="warning" />
          <StatCard icon={ClipboardList} label="Orders monitored" value={data.orders?.length ?? 0} />
          <StatCard icon={AlertTriangle} label="Open disputes" value={(data.disputes?.length ?? 0) + (data.complaints?.length ?? 0)} tone="danger" />
        </div>
        <Section title="Recent platform activity" subtitle="Audit entries are appended by application actions.">
          <pre className="log-view">
            {(data.audit || []).slice(0, 12).map((row) => `${formatDateTime(row.created_at)} · ${row.actor_name} · ${row.action}`).join('\n') || 'No audit entries yet.'}
          </pre>
        </Section>
      </div>
    )
  }

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div>
          <span className="eyebrow">PRIVATE COMPANY WORKSPACE</span>
          <h1>{data.company?.name || data.user}</h1>
          <p className="muted">Data below is scoped to your company. Verification: <StatusPill status={data.company?.verification_status} /></p>
        </div>
        <Button icon={ArrowRight} onClick={() => onNavigate('emergency')}>New emergency recovery</Button>
      </div>

      {error && <div className="banner banner-error" role="alert">{error}</div>}
      <InfoBanner>Estimated downtime savings shown here are a demo calculation, not a measured industrial outcome.</InfoBanner>

      <div className="stat-grid">
        <StatCard icon={Boxes} label="Inventory items" value={metrics.inventory ?? 0} note="Private to your company" />
        <StatCard icon={ClipboardList} label="Active orders" value={metrics.active_orders ?? 0} tone="warning" />
        <StatCard icon={PackageCheck} label="Purchased parts" value={metrics.purchases ?? 0} />
        <StatCard icon={Truck} label="Supplied parts" value={metrics.supplies ?? 0} />
        <StatCard icon={Wallet} label="Payments recorded" value={data.payments?.length ?? 0} />
        <StatCard icon={RotateCcw} label="Returns" value={metrics.returns ?? 0} tone="danger" />
        <StatCard icon={Banknote} label="Est. downtime savings" value={formatMoney(metrics.savings)} note="Demo estimate" tone="teal" />
        <StatCard icon={ShieldCheck} label="Accepted recommendations" value={data.accepted_count ?? 0} />
      </div>

      <div className="two-column">
        <Section title="Emergency recovery cases" subtitle="Created by your company. Plans and approvals live in the recovery workspace." actions={<Button variant="secondary" size="sm" onClick={() => onNavigate('emergency')}>Open</Button>}>
          {!data.cases?.length ? <EmptyState title="No recovery cases yet" description="Start a case when a machine is down." /> : (
            <div className="list-stack">
              {data.cases.map((item) => (
                <div className="list-row" key={item.id}>
                  <div><strong>{item.part_model}</strong><p className="muted">{item.machine_model} · {formatDateTime(item.created_at)}</p></div>
                  <div className="row-right"><StatusPill status={item.status} /><Button size="sm" variant="secondary" onClick={() => onNavigate('emergency', { caseId: item.id })}>View plans</Button></div>
                </div>
              ))}
            </div>
          )}
        </Section>

        <Section title="Active orders" subtitle="Approved, reserved and in-flight recovery orders." actions={<Button variant="secondary" size="sm" onClick={() => onNavigate('orders')}>All orders</Button>}>
          {!data.orders?.length ? <EmptyState title="No orders yet" description="Approve and reserve a plan to create an order." /> : (
            <div className="list-stack">
              {data.orders.slice(0, 6).map((order) => (
                <div className="list-row" key={order.id}>
                  <div><strong>#{order.id} · {order.part_model}</strong><p className="muted">{order.buyer} → {order.seller} · {formatMoney(order.amount)}</p></div>
                  <StatusPill status={order.status} />
                </div>
              ))}
            </div>
          )}
        </Section>
      </div>

      <div className="two-column">
        <Section title="Incoming & outgoing shipments" subtitle="Seller-managed delivery monitored by the platform.">
          {!data.shipments?.length ? <EmptyState title="No shipments yet" description="Sellers assign delivery after demo payment." /> : (
            <div className="list-stack">
              {data.shipments.map((shipment) => (
                <div className="list-row" key={shipment.id}>
                  <div><strong>{shipment.part_model}</strong><p className="muted">{shipment.courier_name} · ETA {shipment.eta}</p></div>
                  <StatusPill status={shipment.status} />
                </div>
              ))}
            </div>
          )}
        </Section>

        <Section title="Payments & refunds" subtitle="Demo ledger entries only. No invoice or tax document is generated; no real funds are handled.">
          {!data.payments?.length ? <EmptyState title="No payment entries" description="Demo payment appears after ordering." /> : (
            <div className="list-stack">
              {data.payments.map((payment) => (
                <div className="list-row" key={payment.id}>
                  <div><strong>{payment.kind}</strong><p className="muted">{payment.demo_reference} · {formatMoney(payment.amount)}</p></div>
                  <StatusPill status={payment.status} />
                </div>
              ))}
            </div>
          )}
        </Section>
      </div>

      {isVerified ? (
        <div className="banner banner-success" role="status">
          <span><strong>Company verified</strong> — GSTIN/Udyam, contact OTP, and bank status checks are complete in demo mode.</span>
          <ShieldCheck size={18} />
        </div>
      ) : isRejected ? (
        <div className="banner banner-error" role="alert">
          <span><strong>Verification rejected</strong> — Please review your registration details or contact the admin to re-apply.</span>
          <AlertTriangle size={18} />
        </div>
      ) : (
        <Section
          title="Complete your verification"
          subtitle="Status: Pending. Simulated checks required for trust badge and demo onboarding. Never enter real bank credentials."
        >
          <div className="verification-grid">
            <Button variant="secondary" disabled={busy} onClick={() => run(() => api.post('verification/demo-government', {}), 'Government check simulated.')} icon={ShieldCheck}>
              Simulate GSTIN / Udyam check
            </Button>
            <Button variant="secondary" disabled={busy} onClick={async () => {
              try {
                const result = await api.post('verification/demo-otp', {})
                setDemoOtp(result.otp)
                notify(`Demo OTP generated: ${result.otp}`)
              } catch (err) {
                setError(err.message)
              }
            }}>
              Generate demo contact OTP
            </Button>
            <Field label="Demo OTP" hint={demoOtp ? `Generated code: ${demoOtp}` : undefined}>
              <Input inputMode="numeric" value={otp} onChange={(e) => setOtp(e.target.value)} placeholder={demoOtp || '6-digit code'} />
            </Field>
            <Button variant="secondary" disabled={busy || !otp} onClick={() => run(async () => {
              await api.post('verification/demo-otp/confirm', { otp })
              setOtp('')
              setDemoOtp('')
            }, 'Contact verified in demo mode.')}>
              Confirm OTP
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => run(() => api.post('verification/demo-bank', { status: 'verified' }), 'Bank status simulated; no credentials collected.')} icon={Banknote}>
              Simulate bank status
            </Button>
          </div>
        </Section>
      )}
    </div>
  )
}