import React, { useEffect, useState } from 'react'
import { ClipboardList, FileSpreadsheet, FileText, Pencil, Plus, ScanLine, Trash2 } from 'lucide-react'
import { api } from '../api.js'
import { Badge, Button, ConfirmDialog, DataTable, EmptyState, Field, Input, Loading, Modal, Section, Select, StatusPill, Tabs, Textarea } from '../components/ui.jsx'

const emptyPart = {
  model: '', name: '', specs: '{}', quantity: 0, reserve: 0, price: 0, delivery_cost: 0, eta_hours: 0,
  safe_hours: 0, condition: 'new', manufacture_date: 'unknown', usage_hours: 'unknown', evidence: '',
  source: 'company record', status: 'active', return_terms: 'Demo: 7-day inspection window', criticality: 'normal',
}

export default function Inventory({ notify }) {
  const [tab, setTab] = useState('parts')
  const [parts, setParts] = useState([])
  const [history, setHistory] = useState([])
  const [machines, setMachines] = useState([])
  const [staged, setStaged] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [edit, setEdit] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [partForm, setPartForm] = useState(emptyPart)
  const [machineForm, setMachineForm] = useState({ model: '', serial_number: '', status: 'active', last_used: 'unknown', owner_permission: 'not requested' })
  const [importSource, setImportSource] = useState('excel')
  const [busy, setBusy] = useState(false)

  async function load() {
    setLoading(true); setError('')
    try {
      const [inventory, machineData, importData] = await Promise.all([
        api.get('inventory'), api.get('machines'), api.get('import'),
      ])
      setParts(inventory.parts || []); setHistory(inventory.history || [])
      setMachines(machineData.machines || []); setStaged(importData.rows || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  async function run(action, success) {
    setBusy(true); setError('')
    try {
      await action()
      if (success) notify(success)
      await load()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  function toPayload(form) {
    let specs
    try { specs = JSON.parse(form.specs || '{}') } catch { throw new Error('Specs must be valid JSON') }
    return {
      ...form, specs, quantity: Number(form.quantity), reserve: Number(form.reserve), price: Number(form.price),
      delivery_cost: Number(form.delivery_cost), eta_hours: Number(form.eta_hours), safe_hours: Number(form.safe_hours),
    }
  }

  async function upload(event) {
    const file = event.target.files?.[0]
    if (!file) return
    const payload = new FormData(); payload.append('file', file); payload.append('source', importSource)
    await run(() => api.upload('import', payload), `${importSource === 'ocr' ? 'OCR' : 'Spreadsheet'} rows staged for human review.`)
    event.target.value = ''
  }

  async function review(row, decision) {
    const reviewed = {
      model: row.reviewed?.model ?? row.raw?.model ?? '',
      quantity: row.reviewed?.quantity ?? row.raw?.quantity ?? 0,
      reserve: row.reviewed?.reserve ?? row.raw?.reserve ?? 0,
      price: row.reviewed?.price ?? row.raw?.price ?? 0,
      condition: row.reviewed?.condition ?? row.raw?.condition ?? 'unknown',
    }
    await run(() => api.post(`import/${row.id}/review`, { decision, reviewed }),
      decision === 'approve' ? 'Approved row published to inventory.' : 'Row rejected.')
  }

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div><span className="eyebrow">INVENTORY & MACHINE REGISTRY</span><h1>Private inventory management</h1><p className="muted">Only your company can view or change these records. Deactivation preserves history.</p></div>
        <Button icon={Plus} onClick={() => { setPartForm(emptyPart); setEdit('new') }}>Add spare part</Button>
      </div>
      {error && <div className="banner banner-error" role="alert">{error}</div>}
      {loading ? <Loading /> : (
        <>
          <Tabs active={tab} onChange={setTab} tabs={[
            { id: 'parts', label: `Spare parts (${parts.length})` },
            { id: 'machines', label: `Machines (${machines.length})` },
            { id: 'import', label: `Import review (${staged.length})` },
            { id: 'history', label: 'History' },
          ]} />

          {tab === 'parts' && <Section title="Spare parts" subtitle="Stock, reserve, condition and passport evidence.">
            <DataTable columns={[
              { key: 'model', label: 'Model', render: (r) => <strong>{r.model}</strong> },
              { key: 'condition', label: 'Condition', render: (r) => <Badge>{r.condition}</Badge> },
              { key: 'quantity', label: 'Stock' },
              { key: 'reserve', label: 'Reserve' },
              { key: 'price', label: 'Price', render: (r) => `₹${r.price}` },
              { key: 'status', label: 'Status', render: (r) => <StatusPill status={r.status} /> },
              { key: 'actions', label: 'Actions', render: (r) => <div className="row-right">
                <Button size="sm" variant="secondary" icon={Pencil} onClick={() => { setPartForm({ ...emptyPart, ...r, specs: JSON.stringify(r.specs || {}) }); setEdit(r) }}>Edit</Button>
                <Button size="sm" variant="ghost" icon={Trash2} onClick={() => setConfirm(r)}>Deactivate</Button>
              </div> },
            ]} rows={parts} emptyText="Add spare parts or import a reviewed spreadsheet." compact />
          </Section>}

          {tab === 'machines' && <Section title="Machine registry" subtitle="Includes status, last used and owner permission for hidden-source discovery.">
            <form className="form-stack form-grid inline-form" onSubmit={(e) => {
              e.preventDefault(); run(() => api.post('machines', machineForm), 'Machine added.')
            }}>
              <Field label="Machine model" required><Input value={machineForm.model} onChange={(e) => setMachineForm({ ...machineForm, model: e.target.value })} required /></Field>
              <Field label="Serial number"><Input value={machineForm.serial_number} onChange={(e) => setMachineForm({ ...machineForm, serial_number: e.target.value })} /></Field>
              <Field label="Status"><Select value={machineForm.status} onChange={(e) => setMachineForm({ ...machineForm, status: e.target.value })}><option value="active">Active</option><option value="unused">Unused</option><option value="retired">Retired</option><option value="under repair">Under repair</option></Select></Field>
              <Field label="Last used"><Input value={machineForm.last_used} onChange={(e) => setMachineForm({ ...machineForm, last_used: e.target.value })} /></Field>
              <Field label="Owner permission"><Input value={machineForm.owner_permission} onChange={(e) => setMachineForm({ ...machineForm, owner_permission: e.target.value })} /></Field>
              <div className="align-end"><Button type="submit" disabled={busy} icon={Plus}>Add machine</Button></div>
            </form>
            <DataTable columns={[
              { key: 'model', label: 'Model' }, { key: 'serial_number', label: 'Serial' },
              { key: 'status', label: 'Status', render: (r) => <StatusPill status={r.status} /> },
              { key: 'last_used', label: 'Last used' }, { key: 'owner_permission', label: 'Permission' },
            ]} rows={machines} emptyText="No machines registered." compact />
          </Section>}

          {tab === 'import' && <Section title="Excel / OCR import staging" subtitle="Nothing is published until a human reviews and approves each row.">
            <div className="import-controls">
              <Field label="Source"><Select value={importSource} onChange={(e) => setImportSource(e.target.value)}><option value="excel">Excel / CSV</option><option value="ocr">Paper inventory OCR</option></Select></Field>
              <label className={`btn btn-primary btn-md file-button ${busy ? 'disabled' : ''}`}>{importSource === 'ocr' ? <ScanLine size={16} /> : <FileSpreadsheet size={16} />} Upload file
                <input type="file" accept={importSource === 'ocr' ? 'image/*' : '.csv,.xlsx,.xls'} onChange={upload} disabled={busy} />
              </label>
            </div>
            <p className="muted">Excel import needs <code>openpyxl</code>; CSV works without it. OCR needs Tesseract installed in the backend environment. Both remain staged until reviewed.</p>
            {!staged.length ? <EmptyState title="No staged rows" description="Upload a spreadsheet or paper inventory image to begin review." icon={FileText} /> : (
              <div className="list-stack">
                {staged.map((row) => <ImportRow key={row.id} row={row} onReview={review} disabled={busy} />)}
              </div>
            )}
          </Section>}

          {tab === 'history' && <Section title="Inventory history" subtitle="All edits and import publications are recorded.">
            <DataTable columns={[
              { key: 'created_at', label: 'Time', render: (r) => new Date(r.created_at).toLocaleString() },
              { key: 'model', label: 'Part' }, { key: 'action', label: 'Action' },
              { key: 'detail', label: 'Detail' },
            ]} rows={history} emptyText="No inventory changes recorded." compact />
          </Section>}
        </>
      )}

      <Modal open={Boolean(edit)} title={edit === 'new' ? 'Add spare part' : `Edit ${edit?.model}`} onClose={() => setEdit(null)} wide>
        <form className="form-stack form-grid" onSubmit={(e) => {
          e.preventDefault()
          const payload = toPayload(partForm)
          const action = edit === 'new' ? api.post('inventory', payload) : api.put(`inventory/${edit.id}`, payload)
          run(action, edit === 'new' ? 'Spare part added.' : 'Spare part updated.')
          setEdit(null)
        }}>
          <Field label="Model" required><Input value={partForm.model} onChange={(e) => setPartForm({ ...partForm, model: e.target.value })} required /></Field>
          <Field label="Name"><Input value={partForm.name} onChange={(e) => setPartForm({ ...partForm, name: e.target.value })} /></Field>
          <Field label="Quantity"><Input type="number" min="0" value={partForm.quantity} onChange={(e) => setPartForm({ ...partForm, quantity: e.target.value })} /></Field>
          <Field label="Minimum reserve"><Input type="number" min="0" value={partForm.reserve} onChange={(e) => setPartForm({ ...partForm, reserve: e.target.value })} /></Field>
          <Field label="Price"><Input type="number" min="0" value={partForm.price} onChange={(e) => setPartForm({ ...partForm, price: e.target.value })} /></Field>
          <Field label="Delivery cost"><Input type="number" min="0" value={partForm.delivery_cost} onChange={(e) => setPartForm({ ...partForm, delivery_cost: e.target.value })} /></Field>
          <Field label="Condition"><Select value={partForm.condition} onChange={(e) => setPartForm({ ...partForm, condition: e.target.value })}>{['new', 'unused old stock', 'used', 'refurbished', 'recovered', 'unknown'].map((v) => <option key={v} value={v}>{v}</option>)}</Select></Field>
          <Field label="Status"><Select value={partForm.status} onChange={(e) => setPartForm({ ...partForm, status: e.target.value })}><option value="active">Active</option><option value="potential">Potential</option><option value="inactive">Inactive</option></Select></Field>
          <Field label="Manufacture date"><Input value={partForm.manufacture_date} onChange={(e) => setPartForm({ ...partForm, manufacture_date: e.target.value })} /></Field>
          <Field label="Previous usage hours"><Input value={partForm.usage_hours} onChange={(e) => setPartForm({ ...partForm, usage_hours: e.target.value })} /></Field>
          <Field label="Source"><Input value={partForm.source} onChange={(e) => setPartForm({ ...partForm, source: e.target.value })} /></Field>
          <Field label="Criticality"><Select value={partForm.criticality} onChange={(e) => setPartForm({ ...partForm, criticality: e.target.value })}>{['normal', 'critical', 'low'].map((v) => <option key={v}>{v}</option>)}</Select></Field>
          <Field label="Safe hours"><Input type="number" min="0" value={partForm.safe_hours} onChange={(e) => setPartForm({ ...partForm, safe_hours: e.target.value })} /></Field>
          <Field label="ETA hours"><Input type="number" min="0" value={partForm.eta_hours} onChange={(e) => setPartForm({ ...partForm, eta_hours: e.target.value })} /></Field>
          <Field label="Inspection evidence" className="span-2"><Textarea rows={2} value={partForm.evidence} onChange={(e) => setPartForm({ ...partForm, evidence: e.target.value })} /></Field>
          <Field label="Return terms" className="span-2"><Input value={partForm.return_terms} onChange={(e) => setPartForm({ ...partForm, return_terms: e.target.value })} /></Field>
          <Field label="Specifications (JSON)" className="span-2"><Textarea rows={3} value={partForm.specs} onChange={(e) => setPartForm({ ...partForm, specs: e.target.value })} /></Field>
          <div className="modal-actions span-2"><Button type="button" variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button type="submit" disabled={busy}>Save part</Button></div>
        </form>
      </Modal>

      <ConfirmDialog open={Boolean(confirm)} title={`Deactivate ${confirm?.model}?`} description="The part will no longer appear in search. Historical records are preserved and stock is not physically deleted."
        confirmLabel="Deactivate" onCancel={() => setConfirm(null)} busy={busy}
        onConfirm={() => { run(() => api.delete(`inventory/${confirm.id}`), 'Part deactivated.'); setConfirm(null) }} />
    </div>
  )
}

function ImportRow({ row, onReview, disabled }) {
  const raw = row.raw || {}
  const [reviewed, setReviewed] = useState({
    model: row.reviewed?.model ?? raw.model ?? '', quantity: row.reviewed?.quantity ?? raw.quantity ?? raw.qty ?? 0,
    reserve: row.reviewed?.reserve ?? raw.reserve ?? 0, price: row.reviewed?.price ?? raw.price ?? 0,
    condition: row.reviewed?.condition ?? raw.condition ?? 'unknown',
  })
  return (
    <div className="import-row">
      <div className="import-raw"><small>Extracted · {row.source}</small><code>{JSON.stringify(raw)}</code></div>
      <div className="import-review">
        <Field label="Model"><Input value={reviewed.model} onChange={(e) => setReviewed({ ...reviewed, model: e.target.value })} /></Field>
        <Field label="Qty"><Input type="number" value={reviewed.quantity} onChange={(e) => setReviewed({ ...reviewed, quantity: e.target.value })} /></Field>
        <Field label="Reserve"><Input type="number" value={reviewed.reserve} onChange={(e) => setReviewed({ ...reviewed, reserve: e.target.value })} /></Field>
        <Field label="Price"><Input type="number" value={reviewed.price} onChange={(e) => setReviewed({ ...reviewed, price: e.target.value })} /></Field>
        <Field label="Condition"><Input value={reviewed.condition} onChange={(e) => setReviewed({ ...reviewed, condition: e.target.value })} /></Field>
        <div className="button-row align-end">
          <Button size="sm" disabled={disabled} onClick={() => onReview({ ...row, reviewed }, 'approve')}>Approve</Button>
          <Button size="sm" variant="ghost" disabled={disabled} onClick={() => onReview(row, 'reject')}>Reject</Button>
        </div>
      </div>
    </div>
  )
}
