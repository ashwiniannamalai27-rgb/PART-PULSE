import React, { useEffect, useState } from 'react'
import { Filter, Search, ShieldCheck } from 'lucide-react'
import { api, formatMoney } from '../api.js'
import { Badge, Button, DataTable, EmptyState, Field, Input, Loading, Modal, Section, Select, StatusPill } from '../components/ui.jsx'

export default function Catalogue({ notify, onNavigate }) {
  const [filters, setFilters] = useState({ part: '', condition: '', company: '', available: '', min_price: '', max_price: '' })
  const [parts, setParts] = useState([])
  const [passport, setPassport] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function search(event) {
    event?.preventDefault()
    setLoading(true); setError('')
    try {
      const params = new URLSearchParams()
      Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value) })
      const data = await api.get(`catalogue?${params.toString()}`)
      setParts(data.parts || [])
    } catch (err) { setError(err.message) } finally { setLoading(false) }
  }

  useEffect(() => { search() }, [])

  async function openPassport(part) {
    try { setPassport((await api.get(`parts/${part.id}/passport`)).passport) }
    catch (err) { setError(err.message) }
  }

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div><span className="eyebrow">SPARE PART CATALOGUE</span><h1>Search published spare parts</h1><p className="muted">Listings contain only approved passport fields. Private stock counts are not disclosed.</p></div>
        <Button icon={ShieldCheck} onClick={() => onNavigate('emergency')}>Emergency recovery</Button>
      </div>
      {error && <div className="banner banner-error" role="alert">{error}</div>}
      <Section title="Filters" subtitle="Search by part, model, condition, company, price or availability.">
        <form className="filter-grid" onSubmit={search}>
          <Field label="Part / model / machine"><Input value={filters.part} onChange={(e) => setFilters({ ...filters, part: e.target.value })} placeholder="e.g. BR6205" /></Field>
          <Field label="Condition"><Select value={filters.condition} onChange={(e) => setFilters({ ...filters, condition: e.target.value })}><option value="">Any</option>{['new', 'unused old stock', 'used', 'refurbished', 'recovered'].map((c) => <option key={c} value={c}>{c}</option>)}</Select></Field>
          <Field label="Company"><Input value={filters.company} onChange={(e) => setFilters({ ...filters, company: e.target.value })} /></Field>
          <Field label="Availability"><Select value={filters.available} onChange={(e) => setFilters({ ...filters, available: e.target.value })}><option value="">Any</option><option value="1">Surplus available</option></Select></Field>
          <Field label="Min price"><Input type="number" min="0" value={filters.min_price} onChange={(e) => setFilters({ ...filters, min_price: e.target.value })} /></Field>
          <Field label="Max price"><Input type="number" min="0" value={filters.max_price} onChange={(e) => setFilters({ ...filters, max_price: e.target.value })} /></Field>
          <div className="align-end"><Button type="submit" disabled={loading} icon={Search}>{loading ? 'Searching…' : 'Search catalogue'}</Button></div>
        </form>
      </Section>

      <Section title={`Results (${parts.length})`}>
        {loading ? <Loading /> : <DataTable columns={[
          { key: 'model', label: 'Part', render: (r) => <strong>{r.model}</strong> },
          { key: 'company_name', label: 'Company' },
          { key: 'condition', label: 'Condition', render: (r) => <Badge>{r.condition}</Badge> },
          { key: 'price', label: 'Price', render: (r) => formatMoney(r.price) },
          { key: 'eta_hours', label: 'ETA', render: (r) => `${r.eta_hours || 'unknown'}h` },
          { key: 'status', label: 'Status', render: (r) => <StatusPill status={r.status} /> },
          { key: 'action', label: '', render: (r) => <Button size="sm" variant="secondary" onClick={() => openPassport(r)}>Passport</Button> },
        ]} rows={parts} emptyText="No published parts match these filters." compact />}
      </Section>

      <Modal open={Boolean(passport)} title={`Digital product passport · ${passport?.model || ''}`} onClose={() => setPassport(null)} wide>
        {passport && <div className="passport">
          <div className="passport-header"><div><span className="eyebrow">PRODUCT IDENTIFIER</span><strong>{passport.product_identifier}</strong></div><StatusPill status={passport.status} /></div>
          <dl className="detail-grid detail-grid-four">
            <Detail label="Manufacturer / company" value={passport.company?.name} />
            <Detail label="Model number" value={passport.model} />
            <Detail label="Condition" value={passport.condition} />
            <Detail label="Quantity" value={passport.quantity} />
            <Detail label="Manufacturing date" value={passport.manufacture_date} />
            <Detail label="Previous usage hours" value={passport.usage_hours} />
            <Detail label="Source" value={passport.source} />
            <Detail label="Price" value={formatMoney(passport.price)} />
            <Detail label="Delivery cost" value={formatMoney(passport.delivery_cost)} />
            <Detail label="Inspection evidence" value={passport.evidence} />
            <Detail label="Return eligibility" value={passport.return_terms} />
            <Detail label="Specifications" value={JSON.stringify(passport.specs)} />
          </dl>
          <h4>Compatibility</h4>
          <div className="list-stack">{passport.compatibility?.map((c, i) => (
            <div className="list-row" key={i}><span>{c.machine_model} · {c.manual_reference || 'no manual reference'}</span><StatusPill status={c.verified ? 'verified' : 'unverified'} /></div>
          ))}</div>
          {passport.unknown_fields?.length > 0 && <p className="muted">Explicitly unknown: {passport.unknown_fields.join(', ')}. No values were invented.</p>}
        </div>}
      </Modal>
    </div>
  )
}

function Detail({ label, value }) {
  return <div><dt>{label}</dt><dd>{value && value !== 'unknown' ? String(value) : <span className="unknown">unknown</span>}</dd></div>
}
