import React, { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Banknote, CheckCircle2, MessageSquare, PackageCheck, RefreshCcw, Truck, XCircle } from 'lucide-react'
import { api, formatDateTime, formatMoney } from '../api.js'
import { Badge, Button, EmptyState, Field, Input, Loading, Modal, Section, Select, StatusPill, Textarea } from '../components/ui.jsx'

export default function Orders({ session, notify, onNavigate }) {
  const [orders, setOrders] = useState([])
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [tracking, setTracking] = useState(null)
  const [chatOrder, setChatOrder] = useState(null)
  const [messages, setMessages] = useState([])
  const [chatText, setChatText] = useState('')
  const [chatMeta, setChatMeta] = useState({ read_only: false })
  const [otpInput, setOtpInput] = useState('')
  const [lastOtp, setLastOtp] = useState('')
  const [shipmentForm, setShipmentForm] = useState({
    courier_name: 'Courier Demo',
    packaging: 'Sealed industrial carton',
    pre_dispatch_evidence: 'photo-reviewed',
    charges: 100,
    eta: '2 hours',
    seal_id: '',
  })
  const [returnForm, setReturnForm] = useState({ reason: 'incompatible', evidence: '' })
  const [confirmReturn, setConfirmReturn] = useState(false)
  const [failureDialog, setFailureDialog] = useState(false)
  const [failureReason, setFailureReason] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const chatTimer = useRef(null)

  async function load() {
    setLoading(true)
    setError('')
    try {
      setOrders((await api.get('orders')).orders || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function open(order) {
    setSelected(order)
    setError('')
    try {
      const [data, track] = await Promise.all([
        api.get(`orders/${order.id}`),
        api.get(`orders/${order.id}/tracking`),
      ])
      setDetail(data.order)
      setTracking(track)
    } catch (err) {
      setError(err.message)
    }
  }

  async function run(action, success) {
    setBusy(true)
    setError('')
    try {
      const result = await action()
      if (success) notify(success)
      await load()
      if (selected) await open(selected)
      return result
    } catch (err) {
      setError(err.message)
      return null
    } finally {
      setBusy(false)
    }
  }

  async function openChat(order) {
    setChatOrder(order)
    setChatText('')
    try {
      const data = await api.get(`orders/${order.id}/chat`)
      setMessages(data.messages || [])
      setChatMeta(data)
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    if (!chatOrder) return undefined
    chatTimer.current = setInterval(async () => {
      try {
        const data = await api.get(`orders/${chatOrder.id}/chat`)
        setMessages(data.messages || [])
        setChatMeta(data)
      } catch {
        /* polling retry */
      }
    }, 5000)
    return () => clearInterval(chatTimer.current)
  }, [chatOrder])

  const isBuyer = (order) => session?.user === order.buyer
  const isSeller = (order) => session?.user === order.seller

  return (
    <div className="page-stack pp-orders-page">
      <style>{`
        .pp-orders-page {
          display: flex;
          flex-direction: column;
          gap: 24px;
        }

        /* Header */
        .pp-orders-header {
          display: flex;
          align-items: flex-end;
          justify-content: space-between;
          gap: 20px;
          padding-bottom: 18px;
          border-bottom: 1px solid #e2e8f0;
          flex-wrap: wrap;
        }

        .pp-orders-header .eyebrow {
          display: inline-block;
          margin-bottom: 6px;
          color: #0f766e;
          font-size: 11px;
          font-weight: 800;
          letter-spacing: 1.5px;
        }

        .pp-orders-header h1 {
          margin: 0 0 8px 0;
          font-size: clamp(24px, 3vw, 32px);
          line-height: 1.2;
          color: #071825;
        }

        .pp-orders-header p {
          margin: 0;
          max-width: 720px;
          color: #64748b;
          font-size: 14px;
          line-height: 1.6;
        }

        /* Order List */
        .pp-orders-list {
          display: flex;
          flex-direction: column;
          gap: 12px;
        }

        .pp-order-card {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 18px;
          padding: 16px 20px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 14px;
          box-shadow: 0 2px 10px rgba(7, 24, 37, 0.03);
          transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }

        .pp-order-card:hover {
          border-color: #99f6e4;
          box-shadow: 0 8px 24px rgba(7, 24, 37, 0.06);
        }

        .pp-order-info {
          display: flex;
          flex-direction: column;
          gap: 4px;
          min-width: 0;
          flex: 1;
        }

        .pp-order-info strong {
          font-size: 15px;
          color: #071825;
        }

        .pp-order-meta {
          margin: 0;
          font-size: 13px;
          color: #64748b;
          line-height: 1.5;
        }

        .pp-order-actions {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          justify-content: flex-end;
          gap: 10px;
          flex-shrink: 0;
        }

        /* Order Detail Modal */
        .pp-order-detail {
          display: flex;
          flex-direction: column;
          gap: 18px;
        }

        .pp-detail-toolbar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          padding-bottom: 12px;
          border-bottom: 1px solid #e2e8f0;
          flex-wrap: wrap;
        }

        .pp-route-pill {
          font-size: 13px;
          font-weight: 600;
          color: #334155;
          background: #f1f5f9;
          padding: 4px 12px;
          border-radius: 999px;
        }

        .pp-action-bar {
          display: flex;
          flex-wrap: wrap;
          align-items: flex-end;
          gap: 12px;
          padding: 14px 16px;
          background: #f8fafc;
          border: 1px solid #e2e8f0;
          border-radius: 12px;
        }

        .pp-otp-box {
          display: flex;
          align-items: flex-end;
          gap: 10px;
          flex-wrap: wrap;
        }

        .pp-kpi-strip {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
          gap: 12px;
          margin: 0;
        }

        .pp-kpi-strip > div {
          padding: 12px 14px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 10px;
        }

        .pp-kpi-strip dt {
          font-size: 11px;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.5px;
          color: #64748b;
          margin-bottom: 4px;
        }

        .pp-kpi-strip dd {
          margin: 0;
          font-size: 14px;
          font-weight: 700;
          color: #071825;
        }

        .pp-subpanel {
          padding: 16px 18px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 12px;
        }

        .pp-subpanel h4 {
          margin: 0 0 12px 0;
          font-size: 14px;
          font-weight: 700;
          color: #071825;
        }

        .pp-shipment-grid {
          display: grid;
          grid-template-columns: repeat(2, minmax(0, 1fr));
          gap: 12px;
        }

        .pp-shipment-grid .span-2 {
          grid-column: span 2;
        }

        /* Vertical Tracking Timeline */
        .pp-timeline {
          display: flex;
          flex-direction: column;
          gap: 12px;
          padding-left: 14px;
          border-left: 2px solid #99f6e4;
        }

        .pp-timeline-item {
          display: flex;
          flex-direction: column;
          gap: 2px;
          position: relative;
        }

        .pp-timeline-item::before {
          content: '';
          position: absolute;
          left: -19px;
          top: 6px;
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: #0f766e;
        }

        .pp-timeline-item strong {
          font-size: 13.5px;
          color: #071825;
          text-transform: capitalize;
        }

        .pp-timeline-item span {
          font-size: 13px;
          color: #475569;
        }

        .pp-timeline-item time {
          font-size: 11.5px;
          color: #64748b;
        }

        .pp-payment-row {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 10px;
          padding: 8px 0;
          border-bottom: 1px dashed #e2e8f0;
          font-size: 13px;
          color: #334155;
        }

        .pp-payment-row:last-child {
          border-bottom: none;
          padding-bottom: 0;
        }

        /* Chat Panel */
        .pp-chat-panel {
          display: flex;
          flex-direction: column;
          gap: 14px;
        }

        .pp-chat-meta {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 10px;
          padding-bottom: 10px;
          border-bottom: 1px solid #e2e8f0;
          font-size: 12.5px;
        }

        .pp-chat-messages {
          display: flex;
          flex-direction: column;
          gap: 10px;
          max-height: 360px;
          overflow-y: auto;
          padding: 12px;
          background: #f8fafc;
          border: 1px solid #e2e8f0;
          border-radius: 12px;
        }

        .pp-chat-msg {
          align-self: flex-start;
          max-width: 78%;
          padding: 10px 14px;
          border-radius: 12px 12px 12px 4px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
        }

        .pp-chat-msg.mine {
          align-self: flex-end;
          background: #f0fdfa;
          border-color: #99f6e4;
          border-radius: 12px 12px 4px 12px;
        }

        .pp-chat-msg strong {
          display: block;
          font-size: 11.5px;
          color: #0f766e;
          margin-bottom: 3px;
        }

        .pp-chat-msg p {
          margin: 0;
          font-size: 13.5px;
          color: #0f172a;
          line-height: 1.45;
        }

        .pp-chat-msg a {
          display: inline-block;
          margin-top: 4px;
          font-size: 12px;
          color: #0f766e;
          word-break: break-all;
        }

        .pp-chat-msg time {
          display: block;
          margin-top: 4px;
          font-size: 10.5px;
          color: #64748b;
          text-align: right;
        }

        .pp-chat-compose {
          display: flex;
          gap: 10px;
          align-items: center;
        }

        .pp-chat-compose > *:first-child {
          flex: 1;
        }

        /* Responsive */
        @media (max-width: 760px) {
          .pp-order-card {
            flex-direction: column;
            align-items: flex-start;
          }

          .pp-order-actions {
            width: 100%;
            justify-content: flex-start;
            padding-top: 10px;
            border-top: 1px solid #f1f5f9;
          }

          .pp-shipment-grid {
            grid-template-columns: 1fr;
          }

          .pp-shipment-grid .span-2 {
            grid-column: span 1;
          }
        }
      `}</style>

      <div className="pp-orders-header">
        <div>
          <span className="eyebrow">ORDER EXECUTION</span>
          <h1>Orders, delivery and chat</h1>
          <p>
            Demo payment and seller-managed delivery. The platform monitors but does not operate transport.
          </p>
        </div>
        <Button variant="secondary" icon={RefreshCcw} onClick={load}>
          Refresh
        </Button>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          {error}
        </div>
      )}

      <Section title="Order list" subtitle={`${orders.length} order(s) visible to your account.`}>
        {loading ? (
          <Loading />
        ) : orders.length === 0 ? (
          <EmptyState
            title="No orders yet"
            description="Create an approved recovery order from the emergency workspace."
            action={<Button onClick={() => onNavigate('emergency')}>Open emergency workspace</Button>}
          />
        ) : (
          <div className="pp-orders-list">
            {orders.map((order) => (
              <div className="pp-order-card" key={order.id}>
                <div className="pp-order-info">
                  <strong>
                    #{order.id} · {order.part_model}
                  </strong>
                  <p className="pp-order-meta">
                    {order.buyer} → {order.seller} · Qty {order.quantity || 1} · {formatMoney(order.amount)} · {formatDateTime(order.created_at)}
                  </p>
                </div>
                <div className="pp-order-actions">
                  <StatusPill status={order.status} />
                  {isSeller(order) && order.status === 'purchase requested' && (
                    <>
                      <Button size="sm" disabled={busy} icon={CheckCircle2} onClick={() => run(
                        () => api.post(`orders/${order.id}/purchase-response`, { decision: 'approve' }),
                        'Purchase request approved; stock reserved for the buyer.'
                      )}>Approve request</Button>
                      <Button size="sm" variant="danger" disabled={busy} icon={XCircle} onClick={() => run(
                        () => api.post(`orders/${order.id}/purchase-response`, { decision: 'reject' }),
                        'Purchase request rejected.'
                      )}>Reject</Button>
                    </>
                  )}
                  <Button size="sm" variant="secondary" onClick={() => open(order)}>
                    Open
                  </Button>
                  <Button size="sm" variant="ghost" icon={MessageSquare} onClick={() => openChat(order)}>
                    Chat
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Modal
        open={Boolean(detail)}
        title={`Order #${detail?.id} · ${detail?.part_model || ''}`}
        onClose={() => setSelected(null)}
        wide
      >
        {detail && (
          <div className="pp-order-detail">
            <div className="pp-detail-toolbar">
              <StatusPill status={detail.status} />
              <span className="pp-route-pill">
                {detail.buyer} → {detail.seller}
              </span>
            </div>

            <div className="pp-action-bar">
              {isBuyer(detail) && detail.status === 'reserved' && (
                <Button
                  icon={Banknote}
                  disabled={busy}
                  onClick={() =>
                    run(
                      () => api.post(`orders/${detail.id}/payment`, { action: 'confirm' }),
                      'Demo payment confirmed. No real funds moved.'
                    )
                  }
                >
                  Confirm demo payment
                </Button>
              )}

              {isSeller(detail) && detail.status === 'demo paid' && (
                <Button
                  icon={Truck}
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      const result = await api.post(`orders/${detail.id}/shipment`, shipmentForm)
                      setLastOtp(result.otp_demo || '')
                      return result
                    }, 'Delivery assigned; simulated receipt OTP shown below.')
                  }
                >
                  Assign delivery person
                </Button>
              )}

              {isSeller(detail) && detail.status === 'dispatched' && (
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={() =>
                    run(
                      () =>
                        api.post(`orders/${detail.id}/tracking`, {
                          status: 'in transit',
                          detail: 'Picked up from seller',
                        }),
                      'Tracking updated.'
                    )
                  }
                >
                  Mark in transit
                </Button>
              )}

              {isSeller(detail) && detail.status === 'dispatched' && (
                <Button variant="danger" icon={AlertTriangle} disabled={busy} onClick={() => setFailureDialog(true)}>
                  Report delivery failure
                </Button>
              )}

              {isBuyer(detail) && detail.status === 'dispatched' && (
                <div className="pp-otp-box">
                  <Field label="Delivery OTP">
                    <Input
                      inputMode="numeric"
                      value={otpInput}
                      onChange={(e) => setOtpInput(e.target.value)}
                      placeholder={lastOtp || 'Ask assigned courier'}
                    />
                  </Field>
                  <Button
                    icon={PackageCheck}
                    disabled={busy || !otpInput}
                    onClick={() =>
                      run(
                        () => api.post(`orders/${detail.id}/receipt`, { otp: otpInput }),
                        'Receipt confirmed. Chat is now read-only.'
                      )
                    }
                  >
                    Confirm receipt
                  </Button>
                </div>
              )}

              {isBuyer(detail) && detail.status === 'delivered' && (
                <Button
                  icon={CheckCircle2}
                  disabled={busy}
                  onClick={() =>
                    run(
                      () =>
                        api.post(`orders/${detail.id}/inspection`, {
                          accepted: true,
                          rating: 5,
                          evidence: 'buyer inspection recorded',
                        }),
                      'Order accepted; demo settlement triggered.'
                    )
                  }
                >
                  Accept after inspection
                </Button>
              )}

              {isBuyer(detail) && detail.status === 'delivered' && (
                <Button
                  variant="danger"
                  disabled={busy}
                  onClick={() => setConfirmReturn(true)}
                  icon={RefreshCcw}
                >
                  Report inspection failure / return
                </Button>
              )}

              {['delivered', 'accepted', 'inspection failed', 'return requested'].includes(detail.status) && (
                <Button variant="secondary" onClick={() => openChat(detail)} icon={MessageSquare}>
                  Review chat
                </Button>
              )}
            </div>

            {(lastOtp || detail?.shipment?.otp_demo) && (
              <div className="banner banner-info">
                <strong>Demo receipt OTP:</strong> <code>{lastOtp || detail.shipment.otp_demo}</code> — shown only to
                the seller who assigned delivery or the assigned courier in this local demo session.
              </div>
            )}

            <dl className="pp-kpi-strip">
              <div>
                <dt>Quantity</dt>
                <dd>{detail.quantity || 1}</dd>
              </div>
              <div>
                <dt>Machine model</dt>
                <dd>{detail.machine_model || 'Unknown'}</dd>
              </div>
              <div>
                <dt>Delivery address</dt>
                <dd>{detail.delivery_address || 'Not provided'}</dd>
              </div>
              <div>
                <dt>Cost</dt>
                <dd>{formatMoney(detail.amount)}</dd>
              </div>
              <div>
                <dt>Linked order</dt>
                <dd>{detail.linked_order_id || 'none'}</dd>
              </div>
              <div>
                <dt>Engineering approval</dt>
                <dd>{detail.engineering_approved ? 'recorded' : 'missing'}</dd>
              </div>
              <div>
                <dt>Created</dt>
                <dd>{formatDateTime(detail.created_at)}</dd>
              </div>
            </dl>

            <div className="pp-subpanel">
              <h4>Seller delivery assignment</h4>
              {detail.shipment ? (
                <dl className="pp-kpi-strip">
                  <div>
                    <dt>Courier</dt>
                    <dd>{detail.shipment.courier_name}</dd>
                  </div>
                  <div>
                    <dt>Packaging</dt>
                    <dd>{detail.shipment.packaging || 'unknown'}</dd>
                  </div>
                  <div>
                    <dt>Charges</dt>
                    <dd>{formatMoney(detail.shipment.charges)}</dd>
                  </div>
                  <div>
                    <dt>Seal / QR</dt>
                    <dd>{detail.shipment.seal_id}</dd>
                  </div>
                </dl>
              ) : isSeller(detail) ? (
                <div className="pp-shipment-grid">
                  <Field label="Delivery person" required>
                    <Input
                      value={shipmentForm.courier_name}
                      onChange={(e) => setShipmentForm({ ...shipmentForm, courier_name: e.target.value })}
                    />
                  </Field>
                  <Field label="Delivery charges">
                    <Input
                      type="number"
                      min="0"
                      value={shipmentForm.charges}
                      onChange={(e) => setShipmentForm({ ...shipmentForm, charges: e.target.value })}
                    />
                  </Field>
                  <Field label="Estimated arrival">
                    <Input
                      value={shipmentForm.eta}
                      onChange={(e) => setShipmentForm({ ...shipmentForm, eta: e.target.value })}
                    />
                  </Field>
                  <Field label="Seal / QR identifier">
                    <Input
                      value={shipmentForm.seal_id}
                      onChange={(e) => setShipmentForm({ ...shipmentForm, seal_id: e.target.value })}
                    />
                  </Field>
                  <Field label="Packaging details" className="span-2">
                    <Input
                      value={shipmentForm.packaging}
                      onChange={(e) => setShipmentForm({ ...shipmentForm, packaging: e.target.value })}
                    />
                  </Field>
                  <Field label="Pre-dispatch evidence" className="span-2">
                    <Textarea
                      rows={2}
                      value={shipmentForm.pre_dispatch_evidence}
                      onChange={(e) =>
                        setShipmentForm({ ...shipmentForm, pre_dispatch_evidence: e.target.value })
                      }
                    />
                  </Field>
                </div>
              ) : (
                <p className="muted">
                  No delivery person assigned yet. Seller responsibility remains with {detail.seller}.
                </p>
              )}
            </div>

            <div className="pp-subpanel">
              <h4>Tracking history</h4>
              {tracking?.events?.length ? (
                <div className="pp-timeline">
                  {tracking.events.map((event) => (
                    <div className="pp-timeline-item" key={event.id}>
                      <strong>{event.status}</strong>
                      <span>{event.detail}</span>
                      <time>{formatDateTime(event.created_at)}</time>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">No tracking events yet.</p>
              )}
            </div>

            <div className="pp-subpanel">
              <h4>Payment history</h4>
              {detail.payments?.length ? (
                detail.payments.map((payment) => (
                  <div className="pp-payment-row" key={payment.id}>
                    <span>
                      <strong>{payment.kind}</strong> · {formatMoney(payment.amount)}
                    </span>
                    <StatusPill status={payment.status} />
                    <span className="muted">{payment.demo_reference}</span>
                  </div>
                ))
              ) : (
                <p className="muted">No ledger entries.</p>
              )}
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(chatOrder)}
        title={`Order #${chatOrder?.id} chat`}
        onClose={() => {
          setChatOrder(null)
          if (chatTimer.current) clearInterval(chatTimer.current)
        }}
        wide
      >
        {chatOrder && (
          <div className="pp-chat-panel">
            <div className="pp-chat-meta">
              <Badge>{chatMeta.read_only ? 'read-only (delivered)' : 'active'}</Badge>
              <span className="muted">
                Buyer, seller and assigned courier may write; admin review is read-only. No payment secrets are stored
                here.
              </span>
            </div>

            <div className="pp-chat-messages">
              {!messages.length ? (
                <EmptyState title="No messages yet" description="Send gate instructions, ETA updates or delay notices." />
              ) : (
                messages.map((message) => (
                  <div
                    className={`pp-chat-msg ${message.sender_name === session?.user ? 'mine' : ''}`}
                    key={message.id}
                  >
                    <strong>{message.sender_name}</strong>
                    <p>{message.body}</p>
                    {message.attachment && (
                      <a href={message.attachment} target="_blank" rel="noreferrer">
                        {message.attachment}
                      </a>
                    )}
                    <time>{formatDateTime(message.created_at)}</time>
                  </div>
                ))
              )}
            </div>

            {!chatMeta.read_only && session?.role !== 'admin' && (
              <form
                className="pp-chat-compose"
                onSubmit={async (e) => {
                  e.preventDefault()
                  if (!chatText.trim()) return
                  const result = await run(
                    () => api.post(`orders/${chatOrder.id}/chat`, { body: chatText, kind: 'text' }),
                    null
                  )
                  if (result) {
                    setChatText('')
                    setMessages(result.messages || [])
                    setChatMeta(result)
                  }
                }}
              >
                <Input
                  value={chatText}
                  onChange={(e) => setChatText(e.target.value)}
                  placeholder="Gate instructions, ETA update or delay notice"
                />
                <Button type="submit" disabled={busy}>
                  Send
                </Button>
              </form>
            )}
          </div>
        )}
      </Modal>

      <Modal open={confirmReturn} title="Record inspection failure / replanning" onClose={() => setConfirmReturn(false)}>
        <div className="form-stack">
          <p>
            Recording a failed inspection creates a return and runs the alternate search with the failed source excluded.
            No replacement order is created automatically.
          </p>
          <Field label="Reason">
            <Select
              value={returnForm.reason}
              onChange={(e) => setReturnForm({ ...returnForm, reason: e.target.value })}
            >
              {['incompatible', 'defective', 'wrong product', 'damaged'].map((reason) => (
                <option key={reason}>{reason}</option>
              ))}
            </Select>
          </Field>
          <Field label="Evidence" required>
            <Textarea
              rows={3}
              value={returnForm.evidence}
              onChange={(e) => setReturnForm({ ...returnForm, evidence: e.target.value })}
              placeholder="Describe inspection finding or attach evidence reference"
            />
          </Field>
          <div className="modal-actions">
            <Button variant="secondary" onClick={() => setConfirmReturn(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={busy || !returnForm.evidence.trim()}
              onClick={async () => {
                const result = await run(
                  () =>
                    api.post(`orders/${detail?.id}/inspection`, {
                      accepted: false,
                      reason: returnForm.reason,
                      evidence: returnForm.evidence,
                    }),
                  null
                )
                if (result?.replan_case_id) {
                  notify('Inspection failure recorded; alternate plans generated.')
                  onNavigate('returns')
                } else notify('Inspection failure recorded.')
                setConfirmReturn(false)
              }}
            >
              Record failure
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={failureDialog} title="Report delivery failure" onClose={() => setFailureDialog(false)}>
        <div className="form-stack">
          <p>Failure is recorded in the tracking history and starts an alternate search. The platform will not create a replacement order.</p>
          <Field label="Failure reason" required>
            <Textarea rows={3} value={failureReason} onChange={(e) => setFailureReason(e.target.value)} />
          </Field>
          <div className="modal-actions">
            <Button variant="secondary" disabled={busy} onClick={() => setFailureDialog(false)}>Cancel</Button>
            <Button variant="danger" disabled={busy || !failureReason.trim()} onClick={async () => {
              const result = await run(
                () => api.post(`orders/${detail.id}/failure`, { reason: failureReason }),
                'Delivery failure recorded; alternate plans need fresh buyer approval.'
              )
              if (result) {
                setFailureDialog(false)
                setFailureReason('')
              }
            }}>Start alternate search</Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}