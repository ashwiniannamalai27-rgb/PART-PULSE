
import React, { useEffect, useState } from 'react'
import {
  Search, ShieldCheck, ShoppingCart,
  Package, Factory, Truck, SlidersHorizontal,
  ArrowRight
} from 'lucide-react'

import { api, formatMoney } from '../api.js'

import {
  Badge, Button, Field, Input, Loading,
  Modal, Section, Select, StatusPill
} from '../components/ui.jsx'

import './Catalogue.css'
import { partImageFor } from '../imageRegistry.js'

function ProductImage({ part }) {
  const [failed, setFailed] = useState(false)
  const image = partImageFor(part.model, part.name)

  return (
    <div className="market-image">
      {failed ? (
        <Package size={65} />
      ) : (
        <img
          src={image}
          alt={`${part.model} illustrative spare part`}
          loading="lazy"
          onError={() => setFailed(true)}
        />
      )}
      <span className="market-image-label">
        Illustrative image
      </span>
    </div>
  )
}

export default function Catalogue({ notify, onNavigate, onRequireLogin, session, navigationOptions = {} }) {
  const [filters, setFilters] = useState({
    part: navigationOptions.search || '',
    condition: '',
    company: '',
    available: '',
    min_price: '',
    max_price: ''
  })

  const [parts, setParts] = useState([])
  const [passport, setPassport] = useState(null)
  const [selectedPart, setSelectedPart] = useState(null)
  const [quantity, setQuantity] = useState('1')
  const [machine, setMachine] = useState('')
  const [address, setAddress] = useState('')
  const [loading, setLoading] = useState(false)
  const [purchaseBusy, setPurchaseBusy] = useState(false)
  const [purchaseError, setPurchaseError] = useState('')
  const [error, setError] = useState('')
  const [showFilters, setShowFilters] = useState(false)

  async function search(event) {
    event?.preventDefault()
    setLoading(true)
    setError('')

    try {
      const params = new URLSearchParams()

      Object.entries(filters).forEach(([key, value]) => {
        if (value) params.set(key, value)
      })

      const data = await api.get(
        `catalogue?${params.toString()}`
      )

      setParts(data.parts || [])
      if (navigationOptions.purchasePartId) {
        const requestedPart = (data.parts || []).find(
          part => Number(part.id) === Number(navigationOptions.purchasePartId)
        )
        if (requestedPart && session) openPurchase(requestedPart)
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    search()
  }, [])

  function updateFilter(key, value) {
    setFilters(previous => ({
      ...previous,
      [key]: value
    }))
  }

  async function openPassport(part) {
    try {
      const data = await api.get(
        `parts/${part.id}/passport`
      )

      setPassport(data.passport)
    } catch (err) {
      setError(err.message)
    }
  }

  function openPurchase(part) {
    if (!session) {
      onRequireLogin('catalogue', { purchasePartId: part.id })
      return
    }
    setPurchaseError('')
    setSelectedPart(part)
    setQuantity('1')
    setMachine('')
    setAddress('')
  }

  async function submitPurchaseRequest() {
    if (!selectedPart || !validQuantity || purchaseBusy) return
    setPurchaseBusy(true)
    setPurchaseError('')
    try {
      const response = await api.post('purchase-requests', {
        part_id: selectedPart.id,
        quantity: Number(quantity),
        machine_model: machine,
        delivery_address: address,
      })
      if (!response?.id || !response?.status) {
        throw new Error('The server did not confirm the purchase request.')
      }
      notify(
        `Purchase request #${response.id} created (${response.status}). ${
          response.note || 'Supplier approval is required before stock is reserved.'
        }`
      )
      setSelectedPart(null)
      onNavigate('orders')
    } catch (err) {
      setPurchaseError(err.message)
    } finally {
      setPurchaseBusy(false)
    }
  }

  const validQuantity =
    Number.isInteger(Number(quantity)) &&
    Number(quantity) > 0

  const knownPrice =
    selectedPart?.price != null &&
    selectedPart.price !== '' &&
    Number.isFinite(Number(selectedPart.price))

  const estimatedCost =
    knownPrice && validQuantity
      ? Number(selectedPart.price) * Number(quantity)
      : null

  return (
    <div className="page-stack market-page">

      {/* Marketplace header */}

      <section className="market-hero">
        <div>
          <span className="market-eyebrow">
            PART PULSE MARKETPLACE
          </span>

          <h1>Find the right spare part.</h1>

          <p>
            Discover published industrial spare parts,
            compare suppliers and review verified
            product information.
          </p>
        </div>

        <Button
          icon={ShieldCheck}
          onClick={() => onNavigate('emergency')}
        >
          Find missing part
        </Button>
      </section>

      {error && (
        <div className="banner banner-error" role="alert">
          {error}
        </div>
      )}

      {/* Search */}

      <form className="market-search" onSubmit={search}>
        <Search size={22} />

        <input
          aria-label="Search spare parts"
          placeholder="Search by part name or model number..."
          value={filters.part}
          onChange={e =>
            updateFilter('part', e.target.value)
          }
        />

        <Button type="submit" disabled={loading}>
          {loading ? 'Searching...' : 'Search'}
        </Button>

        <Button
          type="button"
          variant="secondary"
          icon={SlidersHorizontal}
          onClick={() => setShowFilters(!showFilters)}
        >
          Filters
        </Button>
      </form>

      {/* Advanced filters */}

      {showFilters && (
        <Section title="Advanced filters">
          <form className="filter-grid" onSubmit={search}>

            <Field label="Condition">
              <Select
                value={filters.condition}
                onChange={e =>
                  updateFilter('condition', e.target.value)
                }
              >
                <option value="">Any condition</option>

                {[
                  'new',
                  'unused old stock',
                  'used',
                  'refurbished',
                  'recovered'
                ].map(condition => (
                  <option key={condition} value={condition}>
                    {condition}
                  </option>
                ))}
              </Select>
            </Field>

            <Field label="Supplier company">
              <Input
                value={filters.company}
                onChange={e =>
                  updateFilter('company', e.target.value)
                }
                placeholder="Factory name"
              />
            </Field>

            <Field label="Availability">
              <Select
                value={filters.available}
                onChange={e =>
                  updateFilter('available', e.target.value)
                }
              >
                <option value="">Any</option>
                <option value="1">Surplus available</option>
              </Select>
            </Field>

            <Field label="Minimum price">
              <Input
                type="number"
                min="0"
                value={filters.min_price}
                onChange={e =>
                  updateFilter('min_price', e.target.value)
                }
              />
            </Field>

            <Field label="Maximum price">
              <Input
                type="number"
                min="0"
                value={filters.max_price}
                onChange={e =>
                  updateFilter('max_price', e.target.value)
                }
              />
            </Field>

            <Button type="submit" disabled={loading}>
              Apply filters
            </Button>

          </form>
        </Section>
      )}

      {/* Product results */}

      <div className="market-results-heading">
        <div>
          <h2>Available listings</h2>
          <p className="muted">
            {parts.length} published spare parts found
          </p>
        </div>

        <span className="market-privacy">
          <ShieldCheck size={16} />
          Private inventory protected
        </span>
      </div>

      {loading ? (
        <Loading />
      ) : parts.length === 0 ? (
        <div className="market-empty">
          <Package size={55} />

          <h2>No matching spare parts</h2>

          <p>
            Try another search or use emergency recovery
            to discover potential hidden sources.
          </p>

          <Button onClick={() => onNavigate('emergency')}>
            Explore recovery options
          </Button>
        </div>
      ) : (
        <div className="market-grid">

          {parts.map(part => (
            <article className="market-card" key={part.id}>

              <ProductImage part={part} />

              <div className="market-card-content">

                <div className="market-card-badges">
                  <Badge>
                    {part.condition || 'Unknown condition'}
                  </Badge>

                  <StatusPill status={part.status} />
                </div>

                <h2>{part.model || 'Unknown model'}</h2>

                <button
                  className="market-supplier market-supplier-link"
                  onClick={() => onNavigate('companies', { companyId: part.company_id })}
                >
                  <Factory size={17} />
                  {part.company_name || 'Unknown supplier'}
                  <ArrowRight size={14} />
                </button>

                <div className="market-price">
                  {part.price != null && part.price !== ''
                    ? formatMoney(part.price)
                    : 'Price unknown'}
                </div>

                <div className="market-delivery">
                  <Truck size={18} />

                  {part.eta_hours != null &&
                   part.eta_hours !== ''
                    ? `Estimated delivery: ${part.eta_hours} hours`
                    : 'Delivery estimate unknown'}
                </div>

                <div className="market-availability">
                  {part.available ? 'Available' : 'Availability not confirmed'}
                </div>

                <div className="market-card-actions">

                  <Button
                    variant="secondary"
                    onClick={() => openPassport(part)}
                  >
                    View product details
                  </Button>

                  <Button
                    icon={ShoppingCart}
                    onClick={() => openPurchase(part)}
                  >
                    Request purchase
                  </Button>

                </div>

              </div>
            </article>
          ))}

        </div>
      )}

      {/* Digital product passport */}

      <Modal
        open={Boolean(passport)}
        title={`Digital product passport · ${passport?.model || ''}`}
        onClose={() => setPassport(null)}
        wide
      >
        {passport && (
          <div className="passport">

            <div className="passport-header">
              <div>
                <span className="eyebrow">
                  PRODUCT IDENTIFIER
                </span>
                <strong>
                  {passport.product_identifier}
                </strong>
              </div>

              <StatusPill status={passport.status} />
            </div>

            <dl className="detail-grid detail-grid-four">

              <Detail
                label="Manufacturer / company"
                value={passport.company?.name}
              />

              <Detail
                label="Model number"
                value={passport.model}
              />

              <Detail
                label="Condition"
                value={passport.condition}
              />

              <Detail
                label="Manufacturing date"
                value={passport.manufacture_date}
              />

              <Detail
                label="Previous usage hours"
                value={passport.usage_hours}
              />

              <Detail
                label="Source"
                value={passport.source}
              />

              <Detail
                label="Price"
                value={passport.price == null
                  ? null
                  : formatMoney(passport.price)}
              />

              <Detail
                label="Delivery cost"
                value={passport.delivery_cost == null
                  ? null
                  : formatMoney(passport.delivery_cost)}
              />

              <Detail
                label="Inspection evidence"
                value={passport.evidence}
              />

              <Detail
                label="Return eligibility"
                value={passport.return_terms}
              />

              <Detail
                label="Specifications"
                value={JSON.stringify(passport.specs)}
              />

            </dl>

            <h4>Compatibility</h4>

            <div className="list-stack">
              {passport.compatibility?.map((c, i) => (
                <div className="list-row" key={i}>
                  <span>
                    {c.machine_model} ·
                    {c.manual_reference || 'No manual reference'}
                  </span>

                  <StatusPill
                    status={c.verified
                      ? 'verified'
                      : 'unverified'}
                  />
                </div>
              ))}
            </div>

            {passport.unknown_fields?.length > 0 && (
              <p className="muted">
                Explicitly unknown:
                {' '}{passport.unknown_fields.join(', ')}.
                No values were invented.
              </p>
            )}

          </div>
        )}
      </Modal>

      {/* Purchase request preview */}

      <Modal
        open={Boolean(selectedPart)}
        title="Purchase request"
        onClose={() => setSelectedPart(null)}
        wide
      >
        {selectedPart && (
          <div className="market-purchase">

            <div className="market-purchase-product">

              <ProductImage part={selectedPart} />

              <div>
                <span className="eyebrow">
                  SELECTED SPARE PART
                </span>

                <h2>{selectedPart.model}</h2>

                <p>{selectedPart.company_name}</p>

                <strong>
                  {knownPrice
                    ? formatMoney(selectedPart.price)
                    : 'Price unknown'}
                </strong>
              </div>

            </div>

            <div className="form-stack">

              <Field label="Required quantity">
                <Input
                  type="number"
                  min="1"
                  step="1"
                  value={quantity}
                  onChange={e => setQuantity(e.target.value)}
                />
              </Field>

              <Field label="Machine model">
                <Input
                  value={machine}
                  onChange={e => setMachine(e.target.value)}
                  placeholder="Enter your machine model"
                />
              </Field>

              <Field label="Delivery address (demo only)">
                <Input
                  value={address}
                  onChange={e => setAddress(e.target.value)}
                  placeholder="Enter demo factory address"
                />
              </Field>

            </div>

            <div className="market-summary">

              <h3>Order estimate</h3>

              <div>
                <span>Quantity</span>
                <strong>
                  {validQuantity ? quantity : 'Invalid quantity'}
                </strong>
              </div>

              <div>
                <span>Estimated part cost</span>
                <strong>
                  {estimatedCost != null
                    ? formatMoney(estimatedCost)
                    : 'Unknown'}
                </strong>
              </div>

              <div>
                <span>Delivery charges</span>
                <strong>Pending confirmation</strong>
              </div>

            </div>

            <div className="banner banner-info">
              A purchase request is not an order confirmation. The supplier must
              approve current surplus before stock is reserved. Confirm machine
              compatibility with the supplier before proceeding to payment.
            </div>

            {purchaseError && (
              <div className="banner banner-error" role="alert">
                {purchaseError}
              </div>
            )}

            <div className="button-row">

              <Button
                variant="secondary"
                disabled={purchaseBusy}
                onClick={() => setSelectedPart(null)}
              >
                Cancel
              </Button>

              <Button
                icon={ArrowRight}
                disabled={purchaseBusy}
                onClick={() => {
                  setSelectedPart(null)
                  onNavigate('emergency', {
                    partModel: selectedPart.model,
                    machineModel: machine,
                  })
                }}
              >
                Open recovery workspace
              </Button>

              <Button
                icon={ShoppingCart}
                disabled={purchaseBusy || !validQuantity}
                onClick={submitPurchaseRequest}
              >
                {purchaseBusy ? 'Submitting request…' : 'Submit Purchase Request'}
              </Button>

            </div>

          </div>
        )}
      </Modal>

    </div>
  )
}

function Detail({ label, value }) {
  return (
    <div>
      <dt>{label}</dt>

      <dd>
        {value != null &&
         value !== '' &&
         value !== 'unknown'
          ? String(value)
          : <span className="unknown">Unknown</span>}
      </dd>
    </div>
  )
}
