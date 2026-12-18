import React, { useEffect, useMemo, useState } from 'react'
import { ArrowRight, Factory, Package, Search, ShoppingCart, Tag } from 'lucide-react'
import { api, formatMoney } from '../api.js'
import { Button } from '../components/ui.jsx'
import './MarketplaceHome.css'

function categoryFor(model = '') {
  const value = model.toLowerCase()
  if (/bearing|br\d|620\d/.test(value)) return 'Bearings'
  if (value.includes('pump')) return 'Pumps'
  if (value.includes('belt')) return 'Belts'
  if (value.includes('motor')) return 'Motors'
  if (value.includes('gear')) return 'Gears'
  return 'Other parts'
}

function PartImage({ model }) {
  const [failed, setFailed] = useState(false)
  const value = (model || '').toLowerCase()
  const image = value.includes('pump') ? 'pump.jpg'
    : /bearing|br\d|620\d/.test(value) ? 'bearing.jpg'
      : value.includes('belt') ? 'spare-parts.jpg'
        : value.includes('motor') ? 'motor.jpg' : 'gear.jpg'

  return (
    <div className="home-part-image">
      {failed ? <Package size={38} aria-hidden="true" /> : (
        <img src={`/images/${image}`} alt="Illustrative spare part" loading="lazy" onError={() => setFailed(true)} />
      )}
      <span>Illustrative image</span>
    </div>
  )
}

export default function MarketplaceHome({ onNavigate, onRequireLogin, session }) {
  const [parts, setParts] = useState([])
  const [companies, setCompanies] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([api.get('catalogue?available=1'), api.get('companies')])
      .then(([catalogue, directory]) => {
        if (!active) return
        setParts(catalogue.parts || [])
        setCompanies(directory.companies || [])
      })
      .catch(err => {
        if (active) setError(err.message)
      })
    return () => { active = false }
  }, [])

  const categories = useMemo(() => {
    const grouped = new Map()
    parts.forEach(part => {
      const label = categoryFor(part.model)
      if (!grouped.has(label)) grouped.set(label, part)
    })
    return [...grouped.entries()]
  }, [parts])

  function requestPurchase(part) {
    const options = { purchasePartId: part.id }
    if (!session) onRequireLogin('catalogue', options)
    else onNavigate('catalogue', options)
  }

  return (
    <section className="market-home" aria-label="Spare parts marketplace">
      {error && <p className="market-home-error" role="status">Marketplace listings could not be loaded: {error}</p>}

      <div className="market-home-heading">
        <div>
          <span className="market-home-eyebrow">BROWSE THE MARKETPLACE</span>
          <h2>Available spare parts</h2>
          <p>Published listings from approved suppliers. Availability is shown without exposing private stock quantities.</p>
        </div>
        <Button variant="secondary" icon={ArrowRight} onClick={() => onNavigate('catalogue')}>View all spare parts</Button>
      </div>

      <div className="market-home-categories" aria-label="Product categories">
        <strong><Tag size={17} /> Product categories</strong>
        {categories.length ? categories.map(([label, part]) => (
          <button key={label} onClick={() => onNavigate('catalogue', { search: part.model })}>
            {label}<span>{part.model}</span>
          </button>
        )) : <span className="market-home-muted">Categories appear with published listings.</span>}
      </div>

      {parts.length ? (
        <div className="market-home-products">
          {parts.slice(0, 4).map(part => (
            <article className="market-home-card" key={part.id}>
              <PartImage model={part.model} />
              <div className="market-home-card-body">
                <div className="market-home-card-meta">
                  <span>{categoryFor(part.model)}</span><span className="market-home-available">Available</span>
                </div>
                <h3>{part.name || part.model}</h3>
                <p className="market-home-model">Model: {part.model || 'Unknown'}</p>
                <button className="market-home-supplier" onClick={() => onNavigate('companies', { companyId: part.company_id })}>
                  <Factory size={16} /> {part.company_name || 'Supplier'} <ArrowRight size={14} />
                </button>
                <div className="market-home-card-bottom">
                  <strong>{part.price != null ? formatMoney(part.price) : 'Price on request'}</strong>
                  <Button size="sm" icon={ShoppingCart} onClick={() => requestPurchase(part)}>Request</Button>
                </div>
                <small className="market-home-condition">Condition: {part.condition || 'Unknown'}</small>
              </div>
            </article>
          ))}
        </div>
      ) : !error ? <div className="market-home-empty"><Package size={28} /><p>No available public listings yet.</p></div> : null}

      <div className="market-home-companies">
        <div className="market-home-heading">
          <div>
            <span className="market-home-eyebrow">SUPPLIER NETWORK</span>
            <h2>Supplier companies</h2>
          </div>
          <Button variant="ghost" onClick={() => onNavigate('companies')}>Browse companies <ArrowRight size={16} /></Button>
        </div>
        <div className="market-home-company-list">
          {companies.slice(0, 4).map(company => (
            <button key={company.id} onClick={() => onNavigate('companies', { companyId: company.id })}>
              <span className="market-home-company-icon"><Factory size={20} /></span>
              <span><strong>{company.name}</strong><small>{company.business_type || 'Supplier'} · {company.listing_count} published listings</small></span>
              <ArrowRight size={17} />
            </button>
          ))}
          {!companies.length && !error && <p className="market-home-muted">No supplier profiles are currently listed.</p>}
        </div>
      </div>
    </section>
  )
}
