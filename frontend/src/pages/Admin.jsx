import React, { useEffect, useState } from 'react'
import { AlertTriangle, ClipboardCheck, FileCheck2, ShieldAlert } from 'lucide-react'
import { api, formatDateTime } from '../api.js'
import { Button, EmptyState, Field, Input, Loading, Section, Select, StatusPill, Tabs, Textarea } from '../components/ui.jsx'

export default function Admin({ notify }) {
  const [data, setData] = useState(null)
  const [audit, setAudit] = useState([])
  const [tab, setTab] = useState('verification')
  const [fraud, setFraud] = useState({ company_id: '', reason: '', entity: '', entity_id: '' })
  const [complaintReason, setComplaintReason] = useState('')
  const [complaintCompany, setComplaintCompany] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true); setError('')
    try {
      const [dashboard, logs] = await Promise.all([api.get('dashboard'), api.get('admin/audit')])
      setData(dashboard); setAudit(logs.audit || [])
    } catch (err) { setError(err.message) } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [])

  async function act(action, success) {
    setBusy(true); setError('')
    try { await action(); notify(success); await load() }
    catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  if (loading) return <Loading label="Loading admin console…" />
  if (error) return <div className="banner banner-error" role="alert">{error}</div>
  if (!data) return <EmptyState title="Admin data unavailable" />

  return (
    <div className="page-stack">
      <div className="page-heading"><div><span className="eyebrow">ADMIN CONSOLE</span><h1>Verification, monitoring and audit</h1><p className="muted">Role: admin. Actions are written to the audit log.</p></div><Button variant="secondary" onClick={load}>Refresh</Button></div>
      <Tabs active={tab} onChange={setTab} tabs={[
        { id: 'verification', label: 'Company verification' }, { id: 'orders', label: 'Order monitoring' },
        { id: 'disputes', label: 'Disputes & complaints' }, { id: 'fraud', label: 'Fraud flags' }, { id: 'audit', label: 'Audit log' },
      ]} />

      {tab === 'verification' && <Section title="Pending companies" subtitle="Demo verification statuses are simulated; approval is controlled here.">
        {!data.pending_companies?.length ? <EmptyState title="No pending companies" /> : <div className="list-stack">{data.pending_companies.map((company) => (
          <div className="list-row" key={company.id}>
            <div><strong>{company.name}</strong><p className="muted">{company.business_type} · GSTIN {company.gstin || '—'} · Udyam {company.udyam || '—'} · contact {company.contact_verified ? 'verified' : 'pending'} · bank {company.bank_status}</p></div>
            <div className="row-right"><StatusPill status={company.verification_status} />
              <Button size="sm" disabled={busy} onClick={() => act(() => api.post(`admin/companies/${company.id}/decision`, { decision: 'approve' }), `${company.name} approved.`)} icon={FileCheck2}>Approve</Button>
              <Button size="sm" variant="danger" disabled={busy} onClick={() => act(() => api.post(`admin/companies/${company.id}/decision`, { decision: 'reject' }), `${company.name} rejected.`)}>Reject</Button></div>
          </div>
        ))}</div>}
      </Section>}

      {tab === 'orders' && <Section title="All orders" subtitle="Admin can review order state but cannot bypass role-specific workflow actions.">
        <div className="list-stack">{data.orders?.map((order) => (
          <div className="list-row" key={order.id}><div><strong>#{order.id} · {order.part_model}</strong><p className="muted">{order.buyer} → {order.seller} · amount {order.amount}</p></div><StatusPill status={order.status} /></div>
        )) || <EmptyState title="No orders" />}</div>
      </Section>}

      {tab === 'disputes' && <>
        <Section title="Payment / refund disputes"><EmptyState title="Dispute review" description="Disputes appear here after a buyer or seller flags a payment or return." />
          {data.disputes?.map((item) => <div className="list-row" key={item.id}><strong>Return #{item.id}</strong><StatusPill status={item.refund_status} /></div>)}</Section>
        <Section title="Product complaints" subtitle="Companies may file complaints; admin updates status.">
          <form className="inline-form" onSubmit={(e) => { e.preventDefault(); act(() => api.post('admin/complaints', { company_id: Number(complaintCompany), reason: complaintReason }), 'Complaint filed.'); setComplaintReason('') }}>
            <Field label="Company" required><Select value={complaintCompany} onChange={(e) => setComplaintCompany(e.target.value)} required>
              <option value="">Select company</option>{(data.companies || []).map((company) => <option key={company.id} value={company.id}>{company.name}</option>)}
            </Select></Field>
            <Field label="New complaint reason"><Input value={complaintReason} onChange={(e) => setComplaintReason(e.target.value)} required /></Field><Button type="submit" disabled={busy || !complaintCompany}>File complaint</Button>
          </form>
          <div className="list-stack">{data.complaints?.map((item) => (
            <div className="list-row" key={item.id}><div><strong>Complaint #{item.id}</strong><p className="muted">{item.reason}</p></div>
              <div className="row-right"><StatusPill status={item.status} /><Select value={item.status} onChange={(e) => act(() => api.post(`admin/complaints/${item.id}/status`, { status: e.target.value }), 'Complaint status updated.')}>
                <option>open</option><option>investigating</option><option>resolved</option></Select></div></div>
          )) || <EmptyState title="No complaints" />}</div>
        </Section>
      </>}

      {tab === 'fraud' && <Section title="Fraud flags" subtitle="Records review reasons without exposing sensitive company data.">
        <form className="form-stack form-grid inline-form" onSubmit={(e) => { e.preventDefault(); act(() => api.post('admin/fraud', fraud), 'Fraud flag created.'); setFraud({ company_id: '', reason: '', entity: '', entity_id: '' }) }}>
          <Field label="Company ID" required><Input type="number" min="1" value={fraud.company_id} onChange={(e) => setFraud({ ...fraud, company_id: e.target.value })} required /></Field>
          <Field label="Entity"><Input value={fraud.entity} onChange={(e) => setFraud({ ...fraud, entity: e.target.value })} /></Field>
          <Field label="Entity ID"><Input value={fraud.entity_id} onChange={(e) => setFraud({ ...fraud, entity_id: e.target.value })} /></Field>
          <Field label="Reason" required><Textarea rows={2} value={fraud.reason} onChange={(e) => setFraud({ ...fraud, reason: e.target.value })} required /></Field>
          <div className="span-2"><Button type="submit" disabled={busy} icon={ShieldAlert}>Create flag</Button></div>
        </form>
        <div className="list-stack">{data.fraud?.map((item) => <div className="list-row" key={item.id}><div><strong>Flag #{item.id}</strong><p className="muted">{item.reason}</p></div><StatusPill status={item.status} /></div>) || <EmptyState title="No fraud flags" />}</div>
      </Section>}

      {tab === 'audit' && <Section title="Audit log" subtitle={`${audit.length} recent entries.`}>
        <div className="log-view">{audit.map((item) => `${formatDateTime(item.created_at)} · ${item.actor_name} · ${item.action} · ${item.entity}#${item.entity_id}`).join('\n') || 'No audit entries.'}</div>
      </Section>}
    </div>
  )
}
