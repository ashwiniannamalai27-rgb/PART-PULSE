import React, { useEffect, useState } from 'react'
import { FileSpreadsheet, FileText, Pencil, Plus, ScanLine, Trash2 } from 'lucide-react'
import { api } from '../api.js'
import { Badge, Button, ConfirmDialog, DataTable, EmptyState, Field, Input, Loading, Modal, Section, Select, StatusPill, Tabs, Textarea } from '../components/ui.jsx'

const emptyPart = {
  model: '', name: '', specs: '{}', quantity: 0, reserve: 0, price: 0, delivery_cost: 0, eta_hours: 0,
  safe_hours: 0, condition: 'new', manufacture_date: 'unknown', usage_hours: 'unknown', evidence: '',
  source: 'company record', status: 'active', return_terms: 'Demo: 7-day inspection window', criticality: 'normal',
}

const emptyMachine = {
  model: '', serial_number: '', status: 'active', last_used: 'unknown', owner_permission: 'not requested',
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
  const [machineEdit, setMachineEdit] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [companyProfile, setCompanyProfile] = useState(null)
  const [companyForm, setCompanyForm] = useState({ business_type: '', manufactured_products: '', industrial_use_cases: '' })
  const [partForm, setPartForm] = useState(emptyPart)
  const [machineForm, setMachineForm] = useState(emptyMachine)
  const [importSource, setImportSource] = useState('excel')
  const [busy, setBusy] = useState(false)

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [inventory, machineData, importData, me] = await Promise.all([
        api.get('inventory'),
        api.get('machines'),
        api.get('import'),
        api.get('auth/me'),
      ])
      setParts(inventory.parts || [])
      setHistory(inventory.history || [])
      setMachines(machineData.machines || [])
      setStaged(importData.rows || [])
      const profile = me.company_profile
      setCompanyProfile(profile)
      setCompanyForm({
        business_type: profile?.business_type || '',
        manufactured_products: (profile?.manufactured_products || []).join('\n'),
        industrial_use_cases: (profile?.industrial_use_cases || []).join('\n'),
      })
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function run(action, success) {
    setBusy(true)
    setError('')
    try {
      await action()
      if (success) notify(success)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  function toPayload(form) {
    let specs
    try {
      specs = JSON.parse(form.specs || '{}')
    } catch {
      throw new Error('Specs must be valid JSON')
    }
    return {
      ...form,
      specs,
      quantity: Number(form.quantity),
      reserve: Number(form.reserve),
      price: Number(form.price),
      delivery_cost: Number(form.delivery_cost),
      eta_hours: Number(form.eta_hours),
      safe_hours: Number(form.safe_hours),
    }
  }

  async function upload(event) {
    const file = event.target.files?.[0]
    if (!file) return
    const payload = new FormData()
    payload.append('file', file)
    payload.append('source', importSource)
    await run(
      () => api.upload('import', payload),
      `${importSource === 'ocr' ? 'OCR' : 'Spreadsheet'} rows staged for human review.`
    )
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
    await run(
      () => api.post(`import/${row.id}/review`, { decision, reviewed }),
      decision === 'approve' ? 'Approved row published to inventory.' : 'Row rejected.'
    )
  }

  async function saveCompanyProfile(event) {
    event.preventDefault()
    const toList = (value) => value.split(/[\n,]/).map((item) => item.trim()).filter(Boolean)
    await run(() => api.put('company/profile', {
      business_type: companyForm.business_type,
      manufactured_products: toList(companyForm.manufactured_products),
      industrial_use_cases: toList(companyForm.industrial_use_cases),
    }), 'Company profile updated.')
  }

  return (
    <div className="page-stack pp-inv-page">
      <style>{`
        .pp-inv-page {
          display: flex;
          flex-direction: column;
          gap: 24px;
        }

        /* Header */
        .pp-inv-header {
          display: flex;
          align-items: flex-end;
          justify-content: space-between;
          gap: 20px;
          padding-bottom: 18px;
          border-bottom: 1px solid #e2e8f0;
          flex-wrap: wrap;
        }

        .pp-inv-header .eyebrow {
          display: inline-block;
          margin-bottom: 6px;
          color: #0f766e;
          font-size: 11px;
          font-weight: 800;
          letter-spacing: 1.5px;
        }

        .pp-inv-header h1 {
          margin: 0 0 8px 0;
          font-size: clamp(24px, 3vw, 32px);
          line-height: 1.2;
          color: #071825;
        }

        .pp-inv-header p {
          margin: 0;
          max-width: 720px;
          color: #64748b;
          font-size: 14px;
          line-height: 1.6;
        }

        /* Table action buttons */
        .pp-inv-actions {
          display: flex;
          align-items: center;
          justify-content: flex-end;
          gap: 8px;
          flex-wrap: wrap;
        }

        /* Machine inline form */
        .pp-inv-machine-form {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 14px;
          padding: 18px;
          margin-bottom: 20px;
          background: #f8fafc;
          border: 1px solid #e2e8f0;
          border-radius: 14px;
          align-items: end;
        }

        .pp-inv-form-end {
          display: flex;
          align-items: flex-end;
          justify-content: flex-start;
        }

        /* Import controls */
        .pp-inv-import-bar {
          display: flex;
          align-items: flex-end;
          gap: 16px;
          flex-wrap: wrap;
          padding: 16px 18px;
          margin-bottom: 12px;
          background: #f8fafc;
          border: 1px solid #e2e8f0;
          border-radius: 14px;
        }

        .pp-inv-import-bar .file-button {
          position: relative;
          overflow: hidden;
          display: inline-flex;
          align-items: center;
          gap: 8px;
          cursor: pointer;
        }

        .pp-inv-import-bar .file-button input[type="file"] {
          position: absolute;
          inset: 0;
          opacity: 0;
          cursor: pointer;
        }

        .pp-inv-import-bar .file-button.disabled {
          opacity: 0.6;
          pointer-events: none;
        }

        .pp-inv-note {
          margin: 0 0 18px 0;
          font-size: 13px;
          color: #64748b;
          line-height: 1.5;
        }

        .pp-inv-note code {
          background: #f1f5f9;
          padding: 2px 6px;
          border-radius: 5px;
          font-size: 12px;
          color: #0f172a;
        }

        /* Import review cards */
        .pp-inv-import-list {
          display: flex;
          flex-direction: column;
          gap: 14px;
        }

        .pp-inv-import-row {
          padding: 16px 18px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 14px;
          box-shadow: 0 2px 10px rgba(7, 24, 37, 0.03);
          display: flex;
          flex-direction: column;
          gap: 12px;
        }

        .pp-inv-import-raw {
          display: flex;
          flex-direction: column;
          gap: 4px;
          padding: 10px 12px;
          background: #f8fafc;
          border: 1px solid #e2e8f0;
          border-radius: 10px;
        }

        .pp-inv-import-raw small {
          font-size: 11px;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.5px;
          color: #0f766e;
        }

        .pp-inv-import-raw code {
          font-size: 12px;
          color: #334155;
          word-break: break-word;
        }

        .pp-inv-import-grid {
          display: grid;
          grid-template-columns: 1.5fr 0.7fr 0.8fr 0.9fr 1.1fr auto;
          gap: 12px;
          align-items: end;
        }

        .pp-inv-import-btns {
          display: flex;
          align-items: center;
          gap: 8px;
        }

        /* Modal form grid */
        .pp-inv-modal-grid {
          display: grid;
          grid-template-columns: repeat(2, minmax(0, 1fr));
          gap: 14px;
        }

        .pp-inv-modal-grid .span-2 {
          grid-column: span 2;
        }

        .pp-inv-modal-actions {
          display: flex;
          justify-content: flex-end;
          gap: 10px;
          padding-top: 12px;
          border-top: 1px solid #e2e8f0;
        }

        /* Responsive */
        @media (max-width: 1024px) {
          .pp-inv-import-grid {
            grid-template-columns: repeat(3, minmax(0, 1fr));
          }
          .pp-inv-machine-form {
            grid-template-columns: repeat(2, minmax(0, 1fr));
          }
        }

        @media (max-width: 640px) {
          .pp-inv-machine-form,
          .pp-inv-import-grid,
          .pp-inv-modal-grid {
            grid-template-columns: 1fr;
          }
          .pp-inv-modal-grid .span-2 {
            grid-column: span 1;
          }
          .pp-inv-actions {
            justify-content: flex-start;
          }
        }
      `}</style>

      <div className="pp-inv-header">
        <div>
          <span className="eyebrow">INVENTORY &amp; MACHINE REGISTRY</span>
          <h1>Private inventory management</h1>
          <p>Only your company can view or change these records. Deactivation preserves history.</p>
        </div>
        <Button icon={Plus} onClick={() => { setPartForm(emptyPart); setEdit('new') }}>
          Add spare part
        </Button>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <Loading />
      ) : (
        <>
          <Section title="Company profile" subtitle="Public capability details help buyers identify relevant suppliers.">
            <form className="form-grid" onSubmit={saveCompanyProfile}>
              <Field label="Business type">
                <Input value={companyForm.business_type} onChange={(e) => setCompanyForm({ ...companyForm, business_type: e.target.value })} required />
              </Field>
              <Field label="Manufactured products" hint="One product per line.">
                <Textarea rows={2} value={companyForm.manufactured_products} onChange={(e) => setCompanyForm({ ...companyForm, manufactured_products: e.target.value })} />
              </Field>
              <Field label="Industrial use cases" hint="One application per line.">
                <Textarea rows={2} value={companyForm.industrial_use_cases} onChange={(e) => setCompanyForm({ ...companyForm, industrial_use_cases: e.target.value })} />
              </Field>
              <div><Button type="submit" disabled={busy || !companyProfile}>Save company profile</Button></div>
            </form>
          </Section>
          <Tabs
            active={tab}
            onChange={setTab}
            tabs={[
              { id: 'parts', label: `Spare parts (${parts.length})` },
              { id: 'machines', label: `Machines (${machines.length})` },
              { id: 'import', label: `Import review (${staged.length})` },
              { id: 'history', label: 'History' },
            ]}
          />

          {tab === 'parts' && (
            <Section title="Spare parts" subtitle="Stock, reserve, condition and passport evidence.">
              <DataTable
                columns={[
                  { key: 'model', label: 'Model', render: (r) => <strong>{r.model}</strong> },
                  { key: 'condition', label: 'Condition', render: (r) => <Badge>{r.condition}</Badge> },
                  { key: 'quantity', label: 'Stock' },
                  { key: 'reserve', label: 'Reserve' },
                  { key: 'price', label: 'Price', render: (r) => `₹${r.price}` },
                  { key: 'status', label: 'Status', render: (r) => <StatusPill status={r.status} /> },
                  {
                    key: 'actions',
                    label: 'Actions',
                    render: (r) => (
                      <div className="pp-inv-actions">
                        <Button
                          size="sm"
                          variant="secondary"
                          icon={Pencil}
                          onClick={() => {
                            setPartForm({ ...emptyPart, ...r, specs: JSON.stringify(r.specs || {}) })
                            setEdit(r)
                          }}
                        >
                          Edit
                        </Button>
                        <Button size="sm" variant="ghost" icon={Trash2} onClick={() => setConfirm(r)}>
                          Deactivate
                        </Button>
                      </div>
                    ),
                  },
                ]}
                rows={parts}
                emptyText="Add spare parts or import a reviewed spreadsheet."
                compact
              />
            </Section>
          )}

          {tab === 'machines' && (
            <Section
              title="Machine registry"
              subtitle="Includes status, last used and owner permission for hidden-source discovery."
            >
              <form
                className="pp-inv-machine-form"
                onSubmit={(e) => {
                  e.preventDefault()
                  const action = machineEdit
                    ? api.put(`machines/${machineEdit.id}`, machineForm)
                    : api.post('machines', machineForm)
                  run(async () => {
                    await action
                    setMachineEdit(null)
                    setMachineForm(emptyMachine)
                  }, machineEdit ? 'Machine updated.' : 'Machine added.')
                }}
              >
                <Field label="Machine model" required>
                  <Input
                    value={machineForm.model}
                    onChange={(e) => setMachineForm({ ...machineForm, model: e.target.value })}
                    required
                  />
                </Field>
                <Field label="Serial number">
                  <Input
                    value={machineForm.serial_number}
                    onChange={(e) => setMachineForm({ ...machineForm, serial_number: e.target.value })}
                  />
                </Field>
                <Field label="Status">
                  <Select
                    value={machineForm.status}
                    onChange={(e) => setMachineForm({ ...machineForm, status: e.target.value })}
                  >
                    <option value="active">Active</option>
                    <option value="unused">Unused</option>
                    <option value="retired">Retired</option>
                    <option value="under repair">Under repair</option>
                  </Select>
                </Field>
                <Field label="Last used">
                  <Input
                    value={machineForm.last_used}
                    onChange={(e) => setMachineForm({ ...machineForm, last_used: e.target.value })}
                  />
                </Field>
                <Field label="Owner permission">
                  <Input
                    value={machineForm.owner_permission}
                    onChange={(e) => setMachineForm({ ...machineForm, owner_permission: e.target.value })}
                  />
                </Field>
                <div className="pp-inv-form-end">
                  <Button type="submit" disabled={busy} icon={Plus}>
                    {machineEdit ? 'Save machine' : 'Add machine'}
                  </Button>
                  {machineEdit && <Button type="button" variant="secondary" onClick={() => { setMachineEdit(null); setMachineForm(emptyMachine) }}>Cancel edit</Button>}
                </div>
              </form>

              <DataTable
                columns={[
                  { key: 'model', label: 'Model', render: (r) => <strong>{r.model}</strong> },
                  { key: 'serial_number', label: 'Serial' },
                  { key: 'status', label: 'Status', render: (r) => <StatusPill status={r.status} /> },
                  { key: 'last_used', label: 'Last used' },
                  { key: 'owner_permission', label: 'Permission' },
                  { key: 'actions', label: 'Actions', render: (r) => (
                    <div className="pp-inv-actions">
                      <Button size="sm" variant="secondary" icon={Pencil} onClick={() => { setMachineForm({ ...emptyMachine, ...r }); setMachineEdit(r) }}>Edit</Button>
                      <Button size="sm" variant="ghost" icon={Trash2} disabled={busy || r.status === 'retired'} onClick={() => run(() => api.delete(`machines/${r.id}`), 'Machine retired.')}>Retire</Button>
                    </div>
                  ) },
                ]}
                rows={machines}
                emptyText="No machines registered."
                compact
              />
            </Section>
          )}

          {tab === 'import' && (
            <Section
              title="Excel / OCR import staging"
              subtitle="Nothing is published until a human reviews and approves each row."
            >
              <div className="pp-inv-import-bar">
                <Field label="Source">
                  <Select value={importSource} onChange={(e) => setImportSource(e.target.value)}>
                    <option value="excel">Excel / CSV</option>
                    <option value="ocr">Paper inventory OCR</option>
                  </Select>
                </Field>
                <label className={`btn btn-primary btn-md file-button ${busy ? 'disabled' : ''}`}>
                  {importSource === 'ocr' ? <ScanLine size={16} /> : <FileSpreadsheet size={16} />} Upload file
                  <input
                    type="file"
                    accept={importSource === 'ocr' ? 'image/*' : '.csv,.xlsx,.xls'}
                    onChange={upload}
                    disabled={busy}
                  />
                </label>
              </div>
              <p className="pp-inv-note">
                Excel import needs <code>openpyxl</code>; CSV works without it. OCR needs Tesseract installed in the
                backend environment. Both remain staged until reviewed.
              </p>

              {!staged.length ? (
                <EmptyState
                  title="No staged rows"
                  description="Upload a spreadsheet or paper inventory image to begin review."
                  icon={FileText}
                />
              ) : (
                <div className="pp-inv-import-list">
                  {staged.map((row) => (
                    <ImportRow key={row.id} row={row} onReview={review} disabled={busy} />
                  ))}
                </div>
              )}
            </Section>
          )}

          {tab === 'history' && (
            <Section title="Inventory history" subtitle="All edits and import publications are recorded.">
              <DataTable
                columns={[
                  { key: 'created_at', label: 'Time', render: (r) => new Date(r.created_at).toLocaleString() },
                  { key: 'model', label: 'Part', render: (r) => <strong>{r.model}</strong> },
                  { key: 'action', label: 'Action' },
                  { key: 'detail', label: 'Detail' },
                ]}
                rows={history}
                emptyText="No inventory changes recorded."
                compact
              />
            </Section>
          )}
        </>
      )}

      <Modal
        open={Boolean(edit)}
        title={edit === 'new' ? 'Add spare part' : `Edit ${edit?.model}`}
        onClose={() => setEdit(null)}
        wide
      >
        <form
          className="pp-inv-modal-grid"
          onSubmit={(e) => {
            e.preventDefault()
            const payload = toPayload(partForm)
            const action = edit === 'new' ? api.post('inventory', payload) : api.put(`inventory/${edit.id}`, payload)
            run(action, edit === 'new' ? 'Spare part added.' : 'Spare part updated.')
            setEdit(null)
          }}
        >
          <Field label="Model" required>
            <Input value={partForm.model} onChange={(e) => setPartForm({ ...partForm, model: e.target.value })} required />
          </Field>
          <Field label="Name">
            <Input value={partForm.name} onChange={(e) => setPartForm({ ...partForm, name: e.target.value })} />
          </Field>
          <Field label="Quantity">
            <Input type="number" min="0" value={partForm.quantity} onChange={(e) => setPartForm({ ...partForm, quantity: e.target.value })} />
          </Field>
          <Field label="Minimum reserve">
            <Input type="number" min="0" value={partForm.reserve} onChange={(e) => setPartForm({ ...partForm, reserve: e.target.value })} />
          </Field>
          <Field label="Price">
            <Input type="number" min="0" value={partForm.price} onChange={(e) => setPartForm({ ...partForm, price: e.target.value })} />
          </Field>
          <Field label="Delivery cost">
            <Input type="number" min="0" value={partForm.delivery_cost} onChange={(e) => setPartForm({ ...partForm, delivery_cost: e.target.value })} />
          </Field>
          <Field label="Condition">
            <Select value={partForm.condition} onChange={(e) => setPartForm({ ...partForm, condition: e.target.value })}>
              {['new', 'unused old stock', 'used', 'refurbished', 'recovered', 'unknown'].map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Status">
            <Select value={partForm.status} onChange={(e) => setPartForm({ ...partForm, status: e.target.value })}>
              <option value="active">Active</option>
              <option value="potential">Potential</option>
              <option value="inactive">Inactive</option>
            </Select>
          </Field>
          <Field label="Manufacture date">
            <Input value={partForm.manufacture_date} onChange={(e) => setPartForm({ ...partForm, manufacture_date: e.target.value })} />
          </Field>
          <Field label="Previous usage hours">
            <Input value={partForm.usage_hours} onChange={(e) => setPartForm({ ...partForm, usage_hours: e.target.value })} />
          </Field>
          <Field label="Source">
            <Input value={partForm.source} onChange={(e) => setPartForm({ ...partForm, source: e.target.value })} />
          </Field>
          <Field label="Criticality">
            <Select value={partForm.criticality} onChange={(e) => setPartForm({ ...partForm, criticality: e.target.value })}>
              {['normal', 'critical', 'low'].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </Select>
          </Field>
          <Field label="Safe hours">
            <Input type="number" min="0" value={partForm.safe_hours} onChange={(e) => setPartForm({ ...partForm, safe_hours: e.target.value })} />
          </Field>
          <Field label="ETA hours">
            <Input type="number" min="0" value={partForm.eta_hours} onChange={(e) => setPartForm({ ...partForm, eta_hours: e.target.value })} />
          </Field>
          <Field label="Inspection evidence" className="span-2">
            <Textarea rows={2} value={partForm.evidence} onChange={(e) => setPartForm({ ...partForm, evidence: e.target.value })} />
          </Field>
          <Field label="Return terms" className="span-2">
            <Input value={partForm.return_terms} onChange={(e) => setPartForm({ ...partForm, return_terms: e.target.value })} />
          </Field>
          <Field label="Specifications (JSON)" className="span-2">
            <Textarea rows={3} value={partForm.specs} onChange={(e) => setPartForm({ ...partForm, specs: e.target.value })} />
          </Field>
          <div className="pp-inv-modal-actions span-2">
            <Button type="button" variant="secondary" onClick={() => setEdit(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              Save part
            </Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(confirm)}
        title={`Deactivate ${confirm?.model}?`}
        description="The part will no longer appear in search. Historical records are preserved and stock is not physically deleted."
        confirmLabel="Deactivate"
        onCancel={() => setConfirm(null)}
        busy={busy}
        onConfirm={() => {
          run(() => api.delete(`inventory/${confirm.id}`), 'Part deactivated.')
          setConfirm(null)
        }}
      />
    </div>
  )
}

function ImportRow({ row, onReview, disabled }) {
  const raw = row.raw || {}
  const [reviewed, setReviewed] = useState({
    model: row.reviewed?.model ?? raw.model ?? '',
    quantity: row.reviewed?.quantity ?? raw.quantity ?? raw.qty ?? 0,
    reserve: row.reviewed?.reserve ?? raw.reserve ?? 0,
    price: row.reviewed?.price ?? raw.price ?? 0,
    condition: row.reviewed?.condition ?? raw.condition ?? 'unknown',
  })

  return (
    <div className="pp-inv-import-row">
      <div className="pp-inv-import-raw">
        <small>Extracted · {row.source}</small>
        <code>{JSON.stringify(raw)}</code>
      </div>
      <div className="pp-inv-import-grid">
        <Field label="Model">
          <Input value={reviewed.model} onChange={(e) => setReviewed({ ...reviewed, model: e.target.value })} />
        </Field>
        <Field label="Qty">
          <Input type="number" value={reviewed.quantity} onChange={(e) => setReviewed({ ...reviewed, quantity: e.target.value })} />
        </Field>
        <Field label="Reserve">
          <Input type="number" value={reviewed.reserve} onChange={(e) => setReviewed({ ...reviewed, reserve: e.target.value })} />
        </Field>
        <Field label="Price">
          <Input type="number" value={reviewed.price} onChange={(e) => setReviewed({ ...reviewed, price: e.target.value })} />
        </Field>
        <Field label="Condition">
          <Input value={reviewed.condition} onChange={(e) => setReviewed({ ...reviewed, condition: e.target.value })} />
        </Field>
        <div className="pp-inv-import-btns">
          <Button size="sm" disabled={disabled} onClick={() => onReview({ ...row, reviewed }, 'approve')}>
            Approve
          </Button>
          <Button size="sm" variant="ghost" disabled={disabled} onClick={() => onReview(row, 'reject')}>
            Reject
          </Button>
        </div>
      </div>
    </div>
  )
}