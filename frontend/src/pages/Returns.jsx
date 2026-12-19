import React, { useEffect, useState } from 'react'
import { CheckCircle2, RefreshCcw, RotateCcw, Wallet } from 'lucide-react'
import { api, formatDateTime, formatMoney } from '../api.js'
import { Badge, Button, EmptyState, Loading, Section, StatusPill } from '../components/ui.jsx'

export default function Returns({ session, notify, onNavigate }) {
  const [returns, setReturns] = useState([])
  const [cases, setCases] = useState([])
  const [plans, setPlans] = useState({})
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [returnData, dashboard] = await Promise.all([api.get('returns'), api.get('dashboard')])
      setReturns(returnData.returns || [])
      setCases((dashboard.cases || []).filter((item) => item.status === 'replan' || item.status === 'plans proposed'))
      const entries = await Promise.all(
        (dashboard.cases || []).map(async (item) => {
          try {
            return [item.id, (await api.get(`recovery/cases/${item.id}/plans`)).plans || []]
          } catch {
            return [item.id, []]
          }
        })
      )
      setPlans(Object.fromEntries(entries))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function act(action, success) {
    setBusy(true)
    setError('')
    try {
      await action()
      notify(success)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const isAdmin = session?.role === 'admin'

  return (
    <div className="page-stack pp-returns-page">
      <style>{`
        .pp-returns-page {
          display: flex;
          flex-direction: column;
          gap: 24px;
        }

        /* Header alignment */
        .pp-returns-header {
          display: flex;
          align-items: flex-end;
          justify-content: space-between;
          gap: 20px;
          padding-bottom: 18px;
          border-bottom: 1px solid #e2e8f0;
          flex-wrap: wrap;
        }

        .pp-returns-header-copy {
          max-width: 720px;
        }

        .pp-returns-header-copy .eyebrow {
          display: inline-block;
          margin-bottom: 6px;
          color: #0f766e;
          font-size: 11px;
          font-weight: 800;
          letter-spacing: 1.5px;
        }

        .pp-returns-header-copy h1 {
          margin: 0 0 8px 0;
          font-size: clamp(24px, 3vw, 32px);
          line-height: 1.2;
          color: #071825;
        }

        .pp-returns-header-copy p {
          margin: 0;
          color: #64748b;
          font-size: 14px;
          line-height: 1.6;
        }

        /* Return request cards */
        .pp-returns-list {
          display: flex;
          flex-direction: column;
          gap: 14px;
        }

        .pp-return-card {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 20px;
          padding: 18px 20px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 14px;
          box-shadow: 0 2px 10px rgba(7, 24, 37, 0.03);
          transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }

        .pp-return-card:hover {
          border-color: #99f6e4;
          box-shadow: 0 8px 24px rgba(7, 24, 37, 0.06);
        }

        .pp-return-info {
          display: flex;
          flex-direction: column;
          gap: 6px;
          min-width: 0;
          flex: 1;
        }

        .pp-return-title-row {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 10px;
        }

        .pp-return-title-row strong {
          font-size: 15px;
          color: #071825;
        }

        .pp-return-meta {
          margin: 0;
          font-size: 13px;
          color: #475569;
          line-height: 1.5;
        }

        .pp-return-submeta {
          margin: 0;
          display: flex;
          flex-wrap: wrap;
          gap: 14px;
          font-size: 12px;
          color: #64748b;
        }

        .pp-return-submeta span strong {
          color: #334155;
          font-weight: 600;
        }

        .pp-return-actions {
          display: flex;
          flex-direction: column;
          align-items: flex-end;
          gap: 10px;
          flex-shrink: 0;
        }

        .pp-status-group {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          justify-content: flex-end;
          gap: 8px;
        }

        .pp-btn-group {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          justify-content: flex-end;
          gap: 8px;
        }

        /* Replan case cards */
        .pp-replan-list {
          display: flex;
          flex-direction: column;
          gap: 18px;
        }

        .pp-replan-card {
          padding: 20px;
          background: #f8fafc;
          border: 1px solid #e2e8f0;
          border-radius: 16px;
        }

        .pp-replan-head {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 16px;
          padding-bottom: 14px;
          margin-bottom: 16px;
          border-bottom: 1px solid #e2e8f0;
          flex-wrap: wrap;
        }

        .pp-replan-head strong {
          display: block;
          font-size: 16px;
          color: #071825;
          margin-bottom: 4px;
        }

        .pp-replan-head p {
          margin: 0;
          font-size: 13px;
          color: #64748b;
        }

        /* Plan grid inside replan cards */
        .pp-plan-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(290px, 1fr));
          gap: 16px;
        }

        .pp-plan-card {
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          gap: 12px;
          padding: 16px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 12px;
          transition: transform 0.2s ease, border-color 0.2s ease;
        }

        .pp-plan-card:hover {
          transform: translateY(-2px);
          border-color: #5eead4;
        }

        .pp-plan-head {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
        }

        .pp-plan-body {
          display: flex;
          flex-direction: column;
          gap: 4px;
        }

        .pp-plan-route {
          margin: 0;
          font-size: 14px;
          font-weight: 600;
          color: #0f172a;
        }

        .pp-plan-metrics {
          margin: 0;
          display: flex;
          align-items: center;
          gap: 12px;
          font-size: 13px;
          color: #0f766e;
          font-weight: 600;
        }

        .pp-plan-actions {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          padding-top: 8px;
          border-top: 1px dashed #e2e8f0;
        }

        .pp-plan-hint {
          margin: 0;
          font-size: 11.5px;
          line-height: 1.45;
          color: #64748b;
          background: #f1f5f9;
          padding: 8px 10px;
          border-radius: 8px;
        }

        .pp-empty-inline {
          margin: 0;
          font-size: 13px;
          color: #64748b;
          padding: 12px;
          background: #ffffff;
          border: 1px dashed #cbd5e1;
          border-radius: 10px;
        }

        /* Responsive adjustments */
        @media (max-width: 820px) {
          .pp-return-card {
            flex-direction: column;
            align-items: flex-start;
          }

          .pp-return-actions {
            width: 100%;
            align-items: flex-start;
            padding-top: 12px;
            border-top: 1px solid #f1f5f9;
          }

          .pp-status-group,
          .pp-btn-group {
            justify-content: flex-start;
          }
        }

        @media (max-width: 600px) {
          .pp-returns-header {
            align-items: flex-start;
          }

          .pp-plan-grid {
            grid-template-columns: 1fr;
          }
        }
      `}</style>

      <div className="pp-returns-header">
        <div className="pp-returns-header-copy">
          <span className="eyebrow">RETURNS &amp; REPLANNING</span>
          <h1>Return, refund and replacement workflow</h1>
          <p>
            Alternate search runs automatically; every replacement requires a fresh approval before purchase.
          </p>
        </div>
        <Button variant="secondary" onClick={load} icon={RefreshCcw}>
          Refresh
        </Button>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          {error}
        </div>
      )}

      <Section title="Return requests" subtitle="Evidence, seller response, pickup and demo refund status.">
        {loading ? (
          <Loading />
        ) : !returns.length ? (
          <EmptyState title="No returns" description="Returns appear after inspection failure or buyer request." />
        ) : (
          <div className="pp-returns-list">
            {returns.map((item) => (
              <div className="pp-return-card" key={item.id}>
                <div className="pp-return-info">
                  <div className="pp-return-title-row">
                    <strong>
                      Return #{item.id} · Order #{item.order_id}
                    </strong>
                  </div>
                  <p className="pp-return-meta">
                    {item.reason} · {formatDateTime(item.created_at)}
                  </p>
                  <div className="pp-return-submeta">
                    <span>
                      Evidence: <strong>{item.evidence || 'provided'}</strong>
                    </span>
                    <span>
                      Seller response: <strong>{item.seller_response || 'pending'}</strong>
                    </span>
                    <span>
                      Pickup: <strong>{item.pickup_status}</strong>
                    </span>
                  </div>
                </div>

                <div className="pp-return-actions">
                  <div className="pp-status-group">
                    <StatusPill status={item.status} />
                    <StatusPill status={item.refund_status} />
                  </div>
                  <div className="pp-btn-group">
                    {(session?.role === 'admin' || session?.user === item.seller) && (
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() =>
                          act(
                            () => api.post(`returns/${item.id}/seller-response`, { decision: 'pickup scheduled' }),
                            'Return pickup scheduled by seller.'
                          )
                        }
                        icon={RotateCcw}
                      >
                        Schedule pickup
                      </Button>
                    )}
                    {isAdmin && (
                      <Button
                        size="sm"
                        disabled={busy}
                        onClick={() =>
                          act(() => api.post(`returns/${item.id}/refund`, {}), 'Demo refund recorded. No real funds moved.')
                        }
                        icon={Wallet}
                      >
                        Issue demo refund
                      </Button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Section
        title="Automatic alternate recovery plans"
        subtitle="Generated by the core replanning search with the failed source excluded."
      >
        {!cases.length ? (
          <EmptyState
            title="No replan cases"
            description="A return with an associated recovery case creates alternatives automatically."
          />
        ) : (
          <div className="pp-replan-list">
            {cases.map((item) => (
              <div className="pp-replan-card" key={item.id}>
                <div className="pp-replan-head">
                  <div>
                    <strong>
                      Case #{item.id} · {item.part_model}
                    </strong>
                    <p>
                      Status: {item.status} · Created {formatDateTime(item.created_at)}
                    </p>
                  </div>
                  <Button size="sm" variant="secondary" onClick={() => onNavigate('emergency', { caseId: item.id })}>
                    Open workspace
                  </Button>
                </div>

                {!plans[item.id]?.length ? (
                  <p className="pp-empty-inline">No alternate safe plan found.</p>
                ) : (
                  <div className="pp-plan-grid">
                    {plans[item.id].map((plan) => (
                      <article className="pp-plan-card" key={plan.id}>
                        <div className="pp-plan-head">
                          <Badge tone={plan.status === 'primary' ? 'success' : 'info'}>{plan.status}</Badge>
                          <StatusPill status={plan.status} />
                        </div>

                        <div className="pp-plan-body">
                          <p className="pp-plan-route">
                            {plan.kind} · Source #{plan.source} {plan.replacement ? `→ Replacement #${plan.replacement}` : ''}
                          </p>
                          <p className="pp-plan-metrics">
                            <span>{plan.hours}h ETA</span>
                            <span>{formatMoney(plan.cost)}</span>
                          </p>
                        </div>

                        <div className="pp-plan-actions">
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={busy}
                            onClick={() =>
                              act(
                                () =>
                                  api.post(`plans/${plan.id}/approve`, {
                                    decision: 'approve',
                                    role: 'buyer',
                                    note: 'Replan approval',
                                  }),
                                'Alternate plan approved.'
                              )
                            }
                            icon={CheckCircle2}
                          >
                            Approve
                          </Button>
                          <Button
                            size="sm"
                            disabled={busy || plan.status !== 'reserved'}
                            onClick={() =>
                              act(
                                () => api.post('orders', { plan_id: plan.id }),
                                'Replacement order created after fresh approval.'
                              )
                            }
                            icon={RefreshCcw}
                          >
                            Create replacement order
                          </Button>
                        </div>

                        {plan.status !== 'reserved' && (
                          <p className="pp-plan-hint">
                            Open the emergency workspace to record the required approvals and reserve this plan before ordering.
                          </p>
                        )}
                      </article>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  )
}