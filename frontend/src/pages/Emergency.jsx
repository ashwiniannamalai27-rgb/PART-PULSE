import React, { useEffect, useState } from 'react'
import { AlertTriangle, ArrowRight, CheckCircle2, ClipboardCheck, FileSearch, GitBranch, Link2, Network, Search, ShieldCheck, Wallet } from 'lucide-react'
import { api, formatMoney } from '../api.js'
import { Badge, Button, EmptyState, Field, InfoBanner, Input, Loading, Modal, Section, Select, StatusPill, Textarea } from '../components/ui.jsx'

const emptyForm = {
  part_model: 'BR6205', machine_model: 'CNC Lathe', location: 'Plant 1, Bay 4',
  urgency: 'high', quantity: 1, downtime_rate: 1000,
  specs: '{"model":"BR6205"}',
}

export default function Emergency({ session, initialCaseId, initialPartModel, initialMachineModel, notify, onNavigate }) {
  const [form, setForm] = useState({
    ...emptyForm,
    part_model: initialPartModel || emptyForm.part_model,
    machine_model: initialMachineModel || emptyForm.machine_model,
  })
  const [caseId, setCaseId] = useState(initialCaseId || null)
  const [result, setResult] = useState(null)
  const [chains, setChains] = useState([])
  const [discovery, setDiscovery] = useState([])
  const [discoveryInputs, setDiscoveryInputs] = useState({})
  const [identifyText, setIdentifyText] = useState('')
  const [identified, setIdentified] = useState(null)
  const [approvals, setApprovals] = useState({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [orderDialog, setOrderDialog] = useState(null)
  const [engineerApproved, setEngineerApproved] = useState(false)

  const change = (key) => (event) => setForm((previous) => ({ ...previous, [key]: event.target.value }))

  async function loadCase(id) {
    setBusy(true); setError('')
    try {
      const [planData, chainData] = await Promise.all([
        api.get(`recovery/cases/${id}/plans`), api.get(`recovery/cases/${id}/chain`),
      ])
      setResult({ plans: planData.plans, hidden: [] })
      setChains(chainData.chains || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (initialCaseId) { setCaseId(initialCaseId); loadCase(initialCaseId) }
    api.get('discovery').then((data) => setDiscovery(data.requests || [])).catch((err) => setError(err.message))
  }, [initialCaseId])

  async function search(event) {
    event?.preventDefault()
    setBusy(true); setError(''); setResult(null); setChains([])
    try {
      let specs = {}
      try { specs = JSON.parse(form.specs || '{}') } catch { specs = { model: form.part_model } }
      if (!specs.model) specs.model = form.part_model
      const created = await api.post('recovery/cases', {
        ...form, quantity: Number(form.quantity), downtime_rate: Number(form.downtime_rate), specs,
      })
      const id = created.id
      setCaseId(id)
      const data = await api.post(`recovery/cases/${id}/search`, { excluded: [] })
      setResult(data)
      const chain = await api.get(`recovery/cases/${id}/chain`)
      setChains(chain.chains || [])
      notify(data.plans?.length ? `${data.plans.length} feasible recovery plan(s) found.` : 'No safe confirmed plan found.')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function act(action, success) {
    setBusy(true); setError('')
    try {
      await action()
      if (success) notify(success)
      if (caseId) await loadCase(caseId)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function identify() {
    setBusy(true); setError('')
    try {
      const data = await api.post('identify', { text: identifyText })
      setIdentified(data)
      if (data.candidates?.length) setForm((previous) => ({ ...previous, part_model: data.candidates[0].model }))
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  async function identifyFile(event) {
    const file = event.target.files?.[0]
    if (!file) return
    setBusy(true); setError('')
    try {
      const payload = new FormData(); payload.append('file', file)
      const data = await api.upload('identify', payload)
      setIdentified(data)
      if (data.candidates?.length) setForm((previous) => ({ ...previous, part_model: data.candidates[0].model }))
    } catch (err) { setError(err.message) } finally { setBusy(false); event.target.value = '' }
  }

  function updateDiscoveryInput(requestId, key, value) {
    setDiscoveryInputs((previous) => ({
      ...previous,
      [requestId]: { ...(previous[requestId] || {}), [key]: value },
    }))
  }

  async function updateDiscovery(requestId, action, payload, success) {
    setBusy(true); setError('')
    try {
      await api.post(`discovery/${requestId}/${action}`, payload)
      const data = await api.get('discovery')
      setDiscovery(data.requests || [])
      if (success) notify(success)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  function approvalState(planId, role) {
    return approvals[`${planId}:${role}`] || 'approve'
  }

  function chainFor(planId) {
    return chains.find((chain) => chain.plan_id === planId)
  }

  const sourceIsMine = (request) => session?.company && request.source_company_name === session.company

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div><span className="eyebrow">EMERGENCY RECOVERY</span><h1>Machine breakdown workspace</h1><p className="muted">Search verified stock and potential sources using Developer 1’s core planner. No stock is inferred or invented here.</p></div>
        <Button variant="secondary" icon={Search} onClick={() => onNavigate('catalogue')}>Browse catalogue</Button>
      </div>
      {error && <div className="banner banner-error" role="alert">{error}</div>}

      <div className="two-column emergency-layout">
        <Section title="1 · Breakdown details" subtitle="All fields are stored with the recovery case.">
          <form className="form-stack form-grid" onSubmit={search}>
            <Field label="Required spare part / model" required><Input value={form.part_model} onChange={change('part_model')} required /></Field>
            <Field label="Machine model"><Input value={form.machine_model} onChange={change('machine_model')} /></Field>
            <Field label="Quantity"><Input type="number" min="1" value={form.quantity} onChange={change('quantity')} /></Field>
            <Field label="Downtime cost / hour"><Input type="number" min="0" value={form.downtime_rate} onChange={change('downtime_rate')} /></Field>
            <Field label="Location"><Input value={form.location} onChange={change('location')} /></Field>
            <Field label="Urgency"><Select value={form.urgency} onChange={change('urgency')}><option value="critical">Critical</option><option value="high">High</option><option value="normal">Normal</option></Select></Field>
            <Field label="Technical specifications (JSON)" className="span-2" hint="Unknown mandatory specs are not invented; the core engine blocks ambiguous orders."><Textarea rows={3} value={form.specs} onChange={change('specs')} /></Field>
            <div className="span-2"><Button type="submit" size="lg" disabled={busy} icon={Search}>{busy ? 'Searching…' : 'Find recovery plans'}</Button></div>
          </form>
        </Section>

        <Section title="Photo / text identification" subtitle="OCR-supported extraction requires human confirmation.">
          <div className="form-stack">
            <Field label="Model number or extracted inventory text"><Textarea rows={4} value={identifyText} onChange={(e) => setIdentifyText(e.target.value)} placeholder="e.g. BR6205 bearing, qty 4" /></Field>
            <div className="button-row"><Button variant="secondary" disabled={busy} onClick={identify} icon={FileSearch}>Identify from text</Button>
              <label className="btn btn-secondary btn-md file-button">Upload photo <input type="file" accept="image/*" onChange={identifyFile} /></label></div>
            {identified && <div className="result-box"><strong>Extracted candidates</strong>
              {identified.candidates?.length ? identified.candidates.map((candidate) => (
                <p key={candidate.model}><b>{candidate.model}</b> · {candidate.confidence} · human confirmation required</p>
              )) : <p className="muted">No candidate matched stored part models.</p>}
              <small>{identified.note}</small>
            </div>}
          </div>
        </Section>
      </div>

      {busy && <Loading label="Checking recovery options and donor constraints…" />}

      {result && (
        <Section title="2 · Feasible recovery plans" subtitle={caseId ? `Recovery case #${caseId} · ranked by estimated total cost` : ''}>
          {!result.plans?.length ? (
            <EmptyState title="No safe confirmed plan" description="No verified compatible stock satisfies the engine’s constraints. Review potential sources below or add inventory; do not order unverified stock." />
          ) : (
            <div className="plan-grid">
              {result.plans.map((plan, index) => {
                const chain = chainFor(plan.id)
                return (
                  <article className={`plan-card ${index === 0 ? 'plan-primary' : ''}`} key={plan.id}>
                    <div className="plan-head"><div><Badge tone={index === 0 ? 'success' : 'info'}>{index === 0 ? 'Primary' : `Backup ${index}`}</Badge><h3>{plan.kind}</h3></div><StatusPill status={plan.status} /></div>
                    <dl className="detail-grid">
                      <div><dt>Source part</dt><dd>#{plan.source}</dd></div>
                      <div><dt>Replacement</dt><dd>{plan.replacement ? `#${plan.replacement}` : 'None required'}</dd></div>
                      <div><dt>ETA</dt><dd>{plan.hours}h</dd></div>
                      <div><dt>Estimated cost</dt><dd>{formatMoney(plan.cost)}</dd></div>
                    </dl>
                    {chain && <div className="chain-mini"><Network size={16} /><span>{chain.donor_factory?.name || 'unknown donor'} → {chain.replacement_supplier?.name || 'direct'} · reserve: {chain.reservation_status} · approval: {chain.approval_status}</span></div>}
                    <div className="approval-row">
                      <Field label="Approval decision"><Select value={approvalState(plan.id, 'engineer')} onChange={(e) => setApprovals((p) => ({ ...p, [`${plan.id}:engineer`]: e.target.value }))}><option value="approve">Approve</option><option value="reject">Reject</option></Select></Field>
                      <Button size="sm" variant="secondary" disabled={busy} onClick={() => act(() => api.post(`plans/${plan.id}/approve`, { decision: approvalState(plan.id, 'engineer'), role: 'engineer', note: 'Compatibility reviewed' }), 'Engineer approval recorded.')} icon={ClipboardCheck}>Engineer approval</Button>
                      {chain?.replacement_supplier && <Button size="sm" variant="secondary" disabled={busy} onClick={() => act(() => api.post(`plans/${plan.id}/approve`, { decision: approvalState(plan.id, 'engineer'), role: 'donor', note: 'Last-spare release reviewed' }), 'Donor approval recorded.')}>Donor approval</Button>}
                      {chain?.replacement_supplier && <Button size="sm" variant="secondary" disabled={busy} onClick={() => act(() => api.post(`plans/${plan.id}/approve`, { decision: approvalState(plan.id, 'engineer'), role: 'replacement', note: 'Replacement supply reviewed' }), 'Replacement approval recorded.')}>Replacement approval</Button>}
                    </div>
                    <p className="muted">Approvals are recorded only for roles the signed-in account actually holds; the buyer cannot self-approve as engineer.</p>
                    <div className="button-row">
                      <Button variant="secondary" disabled={busy || plan.status === 'reserved' || plan.status === 'ordered'} onClick={() => act(() => api.post(`plans/${plan.id}/reserve`, {}), 'Stock reserved; donor reserve protected.')} icon={ShieldCheck}>{plan.status === 'reserved' ? 'Reserved' : 'Reserve stock'}</Button>
                      <Button disabled={busy || plan.status !== 'reserved'} onClick={() => setOrderDialog(plan)} icon={Wallet}>Create demo order</Button>
                      <Button variant="ghost" disabled={busy} onClick={() => act(() => api.post(`plans/${plan.id}/cancel`, {}), 'Plan cancelled; active reservations released.')}>Cancel plan</Button>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </Section>
      )}

      {result?.hidden?.length > 0 && (
        <Section title="Potential hidden sources" subtitle="Not purchasable. Physical confirmation, inspection, compatibility and owner approval are required.">
          <div className="list-stack">
            {result.hidden.map((lead) => (
              <div className="list-row" key={lead.id}>
                <div><strong>{lead.source_company?.name || 'Unknown company'}</strong><p className="muted">{lead.machine || 'registered machine'} · {lead.condition}</p></div>
                <div className="row-right"><StatusPill status="potential" /><Button size="sm" variant="secondary" disabled={busy} onClick={() => act(() => api.post('discovery', { part_model: form.part_model, source_company_id: lead.source_company?.id, machine_id: null }), 'Targeted discovery request sent.')} icon={ArrowRight}>Request discovery</Button></div>
              </div>
            ))}
          </div>
        </Section>
      )}

      {chains.length > 0 && (
        <Section title="3 · Multi-factory rescue chain" subtitle="Visualization uses only persisted API results; no fabricated chains.">
          <div className="chain-list">
            {chains.map((chain) => (
              <article className="chain-card" key={chain.plan_id}>
                <div className="chain-title"><GitBranch size={18} /><strong>Plan #{chain.plan_id}</strong><Badge>{chain.kind}</Badge></div>
                <div className="chain-nodes">
                  <ChainNode label="Requesting factory" value={chain.requesting_factory?.name} />
                  <span className="chain-arrow">→</span>
                  <ChainNode label="Donor factory" value={chain.donor_factory?.name} />
                  {chain.replacement_supplier && <><span className="chain-arrow">→</span><ChainNode label="Replacement supplier" value={chain.replacement_supplier.name} /></>}
                </div>
                <dl className="detail-grid detail-grid-four">
                  <div><dt>Reservation</dt><dd>{chain.reservation_status}</dd></div>
                  <div><dt>Approval</dt><dd>{chain.approval_status}</dd></div>
                  <div><dt>Donor protection</dt><dd>{chain.donor_protection_status}</dd></div>
                  <div><dt>ETA / cost</dt><dd>{chain.delivery_eta_hours}h · {formatMoney(chain.total_estimated_cost)}</dd></div>
                </dl>
              </article>
            ))}
          </div>
        </Section>
      )}

      <Section title="Discovery workflow" subtitle="Targeted requests and source-company replies. Private stock counts are never disclosed.">
        {!discovery.length ? <EmptyState title="No discovery requests" description="Select a potential hidden source to send a targeted request." /> : (
          <div className="list-stack">
            {discovery.map((request) => (
              <div className="list-row" key={request.id}>
                <div><strong>{request.part_model}</strong><p className="muted">Request #{request.id} · response: {request.response}</p></div>
                <div className="row-right"><StatusPill status={request.status} /></div>
                {sourceIsMine(request) && ['pending', 'responded'].includes(request.status) && (
                  <div className="form-stack">
                    <Field label="Owner response evidence (demo)">
                      <Input value={discoveryInputs[request.id]?.responseEvidence || ''} onChange={(event) => updateDiscoveryInput(request.id, 'responseEvidence', event.target.value)} placeholder="Synthetic demo evidence reference" />
                    </Field>
                    <div className="button-row">
                      <Button size="sm" variant="secondary" disabled={busy} onClick={() => updateDiscovery(request.id, 'respond', { response: 'needs check', evidence: discoveryInputs[request.id]?.responseEvidence || 'Synthetic demo owner review requested' }, 'Owner response recorded.')}>Mark needs check</Button>
                      <Button size="sm" variant="secondary" disabled={busy || !discoveryInputs[request.id]?.responseEvidence} onClick={() => updateDiscovery(request.id, 'respond', { response: 'available', evidence: discoveryInputs[request.id]?.responseEvidence }, 'Potential source response recorded; verification is still required.')}>Mark available</Button>
                      <Button size="sm" variant="ghost" disabled={busy} onClick={() => updateDiscovery(request.id, 'respond', { response: 'not available' }, 'Source marked unavailable.')}>Not available</Button>
                    </div>
                  </div>
                )}
                {sourceIsMine(request) && request.response === 'available' && request.status === 'awaiting verification' && (
                  <div className="form-stack">
                    <Field label="Physical inspection evidence (demo)">
                      <Input value={discoveryInputs[request.id]?.physicalEvidence || ''} onChange={(event) => updateDiscoveryInput(request.id, 'physicalEvidence', event.target.value)} placeholder="Synthetic demo evidence reference" />
                    </Field>
                    <label className="check-row"><input type="checkbox" checked={Boolean(discoveryInputs[request.id]?.inspectionPassed)} onChange={(event) => updateDiscoveryInput(request.id, 'inspectionPassed', event.target.checked)} /> Inspection recorded (demo)</label>
                    <label className="check-row"><input type="checkbox" checked={Boolean(discoveryInputs[request.id]?.ownerApproved)} onChange={(event) => updateDiscoveryInput(request.id, 'ownerApproved', event.target.checked)} /> Owner permission recorded</label>
                    <Button size="sm" variant="secondary" disabled={busy || !discoveryInputs[request.id]?.physicalEvidence || !discoveryInputs[request.id]?.inspectionPassed || !discoveryInputs[request.id]?.ownerApproved} onClick={() => updateDiscovery(request.id, 'verify', { part_id: request.part_id, physical_evidence: discoveryInputs[request.id]?.physicalEvidence, inspection_passed: true, owner_approved: true }, 'Owner verification recorded; independent engineer approval is still required.')}>Submit owner verification</Button>
                  </div>
                )}
                {request.status === 'awaiting engineer approval' && session?.role === 'engineer' && (
                  <div className="button-row">
                    <Button size="sm" variant="secondary" disabled={busy} onClick={() => updateDiscovery(request.id, 'approve', { decision: 'approve' }, 'Engineer approval recorded; source activation follows server validation.')}>Approve compatibility</Button>
                    <Button size="sm" variant="ghost" disabled={busy} onClick={() => updateDiscovery(request.id, 'approve', { decision: 'reject' }, 'Engineer rejected this potential source.')}>Reject</Button>
                  </div>
                )}
                {request.status === 'awaiting engineer approval' && session?.role !== 'engineer' && <p className="muted">Owner evidence is recorded. Awaiting separate Engineer Demo review.</p>}
              </div>
            ))}
          </div>
        )}
      </Section>

      <Modal open={Boolean(orderDialog)} title="Create demo recovery order" onClose={() => setOrderDialog(null)}>
        {orderDialog && <div className="form-stack">
          <InfoBanner>Demo payment only. No real money, card or bank details are used or stored.</InfoBanner>
          <p><strong>Plan:</strong> {orderDialog.kind} · <strong>Estimated total:</strong> {formatMoney(orderDialog.cost)}</p>
          <label className="check-row"><input type="checkbox" checked={engineerApproved} onChange={(e) => setEngineerApproved(e.target.checked)} /> Engineer approval confirmed for inspected specifications</label>
          <div className="modal-actions">
            <Button variant="secondary" onClick={() => setOrderDialog(null)}>Cancel</Button>
            <Button disabled={!engineerApproved || busy} onClick={async () => {
              setBusy(true); setError('')
              try {
                await api.post('orders', { plan_id: orderDialog.id, engineer_approved: engineerApproved })
                notify('Order created. Continue to Orders for demo payment and seller delivery.')
                setOrderDialog(null)
                if (caseId) await loadCase(caseId)
                onNavigate('orders')
              } catch (err) { setError(err.message) } finally { setBusy(false) }
            }} icon={Wallet}>Create order</Button>
          </div>
        </div>}
      </Modal>
    </div>
  )
}

function ChainNode({ label, value }) {
  return <div className="chain-node"><small>{label}</small><strong>{value || 'unknown'}</strong></div>
}
