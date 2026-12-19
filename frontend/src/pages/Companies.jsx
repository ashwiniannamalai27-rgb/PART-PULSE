import React, { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Factory, Package, ShieldCheck } from 'lucide-react'
import { api, formatMoney } from '../api.js'
import { Button, Loading } from '../components/ui.jsx'

export default function Companies({ companyId, onNavigate, onRequireLogin }) {
  const [companies, setCompanies] = useState([])
  const [profile, setProfile] = useState(null)
  const [parts, setParts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    setError('')
    const request = companyId
      ? api.get(`companies/${companyId}`).then(data => {
          if (active) {
            setProfile(data.company)
            setParts(data.parts || [])
          }
        })
      : api.get('companies').then(data => {
          if (active) {
            setProfile(null)
            setParts([])
            setCompanies(data.companies || [])
          }
        })
    request.catch(err => { if (active) setError(err.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [companyId])

  if (loading) return <Loading />

  if (error) {
    return <div className="page-stack"><div className="banner banner-error" role="alert">{error}</div><Button variant="secondary" onClick={() => onNavigate('companies')}>Company directory</Button></div>
  }

  if (companyId) {
    return (
      <div className="page-stack">
        <Button variant="ghost" icon={ArrowLeft} onClick={() => onNavigate('companies')}>All companies</Button>
        <section className="section-card">
          <span className="eyebrow">PUBLIC SUPPLIER PROFILE</span>
          <div className="company-profile-heading">
            <span className="company-profile-icon"><Factory size={28} /></span>
            <div><h1>{profile?.name || 'Company'}</h1><p>{profile?.business_type || 'Industrial supplier'}</p></div>
          </div>
          <div className="banner banner-info"><ShieldCheck size={18} /> Published listings only. Private inventory quantities, reserves and internal evidence are not shown.</div>
          <div className="detail-grid detail-grid-two">
            <div><dt>Manufactured products</dt><dd>{profile?.manufactured_products?.length ? profile.manufactured_products.join(', ') : 'Not specified'}</dd></div>
            <div><dt>Industrial use cases</dt><dd>{profile?.industrial_use_cases?.length ? profile.industrial_use_cases.join(', ') : 'Not specified'}</dd></div>
          </div>
        </section>
        <section className="section-card">
          <div className="section-heading"><div><h2>Available parts</h2><p>{parts.length} public listing{parts.length === 1 ? '' : 's'}</p></div></div>
          {parts.length ? <div className="company-profile-products">
            {parts.map(part => (
              <article className="company-profile-part" key={part.id}>
                <div className="company-profile-part-icon"><Package size={23} /></div>
                <div className="company-profile-part-info"><strong>{part.name || part.model}</strong><span>Model: {part.model || 'Unknown'}</span><span>Condition: {part.condition || 'Unknown'}</span></div>
                <div className="company-profile-part-price">{part.price != null ? formatMoney(part.price) : 'Price on request'}</div>
                <Button size="sm" icon={ArrowRight} onClick={() => onNavigate('catalogue', { search: part.model })}>View listing</Button>
                <Button size="sm" variant="secondary" onClick={() => onRequireLogin('catalogue', { purchasePartId: part.id })}>Request</Button>
              </article>
            ))}
          </div> : <p className="muted">No available public listings.</p>}
        </section>
      </div>
    )
  }

  return (
    <div className="page-stack">
      <section className="section-card company-directory-intro">
        <span className="eyebrow">PART PULSE SUPPLIER NETWORK</span>
        <h1>Industrial companies</h1>
        <p>Browse public profiles of approved suppliers with currently available published listings.</p>
      </section>
      {companies.length ? <div className="company-directory-grid">
        {companies.map(company => (
          <button className="company-directory-card" key={company.id} onClick={() => onNavigate('companies', { companyId: company.id })}>
            <span className="company-profile-icon"><Factory size={25} /></span>
            <span className="company-directory-copy"><strong>{company.name}</strong><small>{company.business_type || 'Supplier'}</small><small>{company.listing_count} published listings</small></span>
            <ArrowRight size={19} />
          </button>
        ))}
      </div> : <div className="section-card"><p className="muted">No supplier profiles are currently listed.</p></div>}
    </div>
  )
}
