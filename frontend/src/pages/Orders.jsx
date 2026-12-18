import React, { useEffect, useRef, useState } from 'react'
import { Banknote, CheckCircle2, MessageSquare, PackageCheck, RefreshCcw, ShieldCheck, Truck } from 'lucide-react'
import { api, formatDateTime, formatMoney } from '../api.js'
import { Badge, Button, ConfirmDialog, EmptyState, Field, Input, Loading, Modal, Section, Select, StatusPill, Textarea } from '../components/ui.jsx'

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
  const [shipmentForm, setShipmentForm] = useState({ courier_name: 'Courier Demo', packaging: 'Sealed industrial carton', pre_dispatch_evidence: 'photo-reviewed', charges: 100, eta: '2 hours', seal_id: '' })
  const [returnForm, setReturnForm] = useState({ reason: 'incompatible', evidence: '' })
  const [confirmReturn, setConfirmReturn] = useState(false)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const chatTimer = useRef(null)

  async function load() {
    setLoading(true); setError('')
    try { setOrders((await api.get('orders')).orders || []) }
    catch (err) { setError(err.message) } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [])

  async function open(order) {
    setSelected(order); setError('')
    try {
      const [data, track] = await Promise.all([api.get(`orders/${order.id}`), api.get(`orders/${order.id}/tracking`)])
      setDetail(data.order); setTracking(track)
    } catch (err) { setError(err.message) }
  }

  async function run(action, success) {
    setBusy(true); setError('')
    try {
      const result = await action()
      if (success) notify(success)
      await load()
      if (selected) await open(selected)
      return result
    } catch (err) { setError(err.message); return null } finally { setBusy(false) }
  }

  async function openChat(order) {
    setChatOrder(order); setChatText('')
    try {
      const data = await api.get(`orders/${order.id}/chat`)
      setMessages(data.messages || []); setChatMeta(data)
    } catch (err) { setError(err.message) }
  }

  useEffect(() => {
    if (!chatOrder) return undefined
    chatTimer.current = setInterval(async () => {
      try { const data = await api.get(`orders/${chatOrder.id}/chat`); setMessages(data.messages || []); setChatMeta(data) } catch { /* polling retry */ }
    }, 5000)
    return () => clearInterval(chatTimer.current)
  }, [chatOrder])

  const isBuyer = (order) => session?.user === order.buyer
  const isSeller = (order) => session?.user === order.seller

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div><span className="eyebrow">ORDER EXECUTION</span><h1>Orders, delivery and chat</h1><p className="muted">Demo payment and seller-managed delivery. The platform monitors but does not operate transport.</p></div>
        <Button variant="secondary" icon={RefreshCcw} onClick={load}>Refresh</Button>
      </div>
      {error && <div className="banner banner-error" role="alert">{error}</div>}

      <Section title="Order list" subtitle={`${orders.length} order(s) visible to your account.`}>
        {loading ? <Loading /> : orders.length === 0 ? <EmptyState title="No orders yet" description="Create an approved recovery order from the emergency workspace." action={<Button onClick={() => onNavigate('emergency')}>Open emergency workspace</Button>} /> : (
          <div className="list-stack">
            {orders.map((order) => (
              <div className="list-row" key={order.id}>
                <div><strong>#{order.id} · {order.part_model}</strong><p className="muted">{order.buyer} → {order.seller} · {formatMoney(order.amount)} · {formatDateTime(order.created_at)}</p></div>
                <div className="row-right"><StatusPill status={order.status} />
                  <Button size="sm" variant="secondary" onClick={() => open(order)}>Open</Button>
                  <Button size="sm" variant="ghost" icon={MessageSquare} onClick={() => openChat(order)}>Chat</Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>

      <Modal open={Boolean(detail)} title={`Order #${detail?.id} · ${detail?.part_model || ''}`} onClose={() => setSelected(null)} wide>
        {detail && <div className="order-detail">
          <div className="detail-toolbar"><StatusPill status={detail.status} /><span className="muted">{detail.buyer} → {detail.seller}</span></div>
          <div className="action-grid">
            {isBuyer(detail) && detail.status === 'reserved' && <Button icon={Banknote} disabled={busy} onClick={() => run(() => api.post(`orders/${detail.id}/payment`, { action: 'confirm' }), 'Demo payment confirmed. No real funds moved.')}>Confirm demo payment</Button>}
            {isSeller(detail) && detail.status === 'demo paid' && <Button icon={Truck} disabled={busy} onClick={() => run(async () => {
              const result = await api.post(`orders/${detail.id}/shipment`, shipmentForm)
              setLastOtp(result.otp_demo || '')
              return result
            }, 'Delivery assigned; simulated receipt OTP shown below.')}>Assign delivery person</Button>}
            {isSeller(detail) && detail.status === 'dispatched' && <Button variant="secondary" disabled={busy} onClick={() => run(() => api.post(`orders/${detail.id}/tracking`, { status: 'in transit', detail: 'Picked up from seller' }), 'Tracking updated.')}>Mark in transit</Button>}
            {isBuyer(detail) && detail.status === 'dispatched' && <div className="otp-box"><Field label="Delivery OTP"><Input inputMode="numeric" value={otpInput} onChange={(e) => setOtpInput(e.target.value)} placeholder={lastOtp || 'Ask assigned courier'} /></Field>
              <Button icon={PackageCheck} disabled={busy || !otpInput} onClick={() => run(() => api.post(`orders/${detail.id}/receipt`, { otp: otpInput }), 'Receipt confirmed. Chat is now read-only.')}>Confirm receipt</Button></div>}
            {isBuyer(detail) && detail.status === 'delivered' && <Button icon={CheckCircle2} disabled={busy} onClick={() => run(() => api.post(`orders/${detail.id}/inspection`, { accepted: true, rating: 5, evidence: 'buyer inspection recorded' }), 'Order accepted; demo settlement triggered.')}>Accept after inspection</Button>}
            {isBuyer(detail) && detail.status === 'delivered' && <Button variant="danger" disabled={busy} onClick={() => setConfirmReturn(true)} icon={RefreshCcw}>Report inspection failure / return</Button>}
            {['delivered', 'accepted', 'inspection failed', 'return requested'].includes(detail.status) && <Button variant="secondary" onClick={() => openChat(detail)} icon={MessageSquare}>Review chat</Button>}
          </div>

          {(lastOtp || detail?.shipment?.otp_demo) && <div className="banner banner-info"><strong>Demo receipt OTP:</strong> <code>{lastOtp || detail.shipment.otp_demo}</code> — shown only to the seller who assigned delivery or the assigned courier in this local demo session.</div>}

          <dl className="detail-grid detail-grid-four">
            <div><dt>Cost</dt><dd>{formatMoney(detail.amount)}</dd></div>
            <div><dt>Linked order</dt><dd>{detail.linked_order_id || 'none'}</dd></div>
            <div><dt>Engineering approval</dt><dd>{detail.engineering_approved ? 'recorded' : 'missing'}</dd></div>
            <div><dt>Created</dt><dd>{formatDateTime(detail.created_at)}</dd></div>
          </dl>

          <div className="subpanel">
            <h4>Seller delivery assignment</h4>
            {detail.shipment ? <dl className="detail-grid detail-grid-four">
              <div><dt>Courier</dt><dd>{detail.shipment.courier_name}</dd></div>
              <div><dt>Packaging</dt><dd>{detail.shipment.packaging || 'unknown'}</dd></div>
              <div><dt>Charges</dt><dd>{formatMoney(detail.shipment.charges)}</dd></div>
              <div><dt>Seal / QR</dt><dd>{detail.shipment.seal_id}</dd></div>
            </dl> : isSeller(detail) ? (
              <div className="form-stack form-grid">
                <Field label="Delivery person" required><Input value={shipmentForm.courier_name} onChange={(e) => setShipmentForm({ ...shipmentForm, courier_name: e.target.value })} /></Field>
                <Field label="Delivery charges"><Input type="number" min="0" value={shipmentForm.charges} onChange={(e) => setShipmentForm({ ...shipmentForm, charges: e.target.value })} /></Field>
                <Field label="Estimated arrival"><Input value={shipmentForm.eta} onChange={(e) => setShipmentForm({ ...shipmentForm, eta: e.target.value })} /></Field>
                <Field label="Seal / QR identifier"><Input value={shipmentForm.seal_id} onChange={(e) => setShipmentForm({ ...shipmentForm, seal_id: e.target.value })} /></Field>
                <Field label="Packaging details" className="span-2"><Input value={shipmentForm.packaging} onChange={(e) => setShipmentForm({ ...shipmentForm, packaging: e.target.value })} /></Field>
                <Field label="Pre-dispatch evidence" className="span-2"><Textarea rows={2} value={shipmentForm.pre_dispatch_evidence} onChange={(e) => setShipmentForm({ ...shipmentForm, pre_dispatch_evidence: e.target.value })} /></Field>
              </div>
            ) : <p className="muted">No delivery person assigned yet. Seller responsibility remains with {detail.seller}.</p>}
          </div>

          <div className="subpanel">
            <h4>Tracking history</h4>
            {tracking?.events?.length ? <div className="timeline">{tracking.events.map((event) => (
              <div key={event.id}><strong>{event.status}</strong><span>{event.detail}</span><time>{formatDateTime(event.created_at)}</time></div>
            ))}</div> : <p className="muted">No tracking events yet.</p>}
          </div>

          <div className="subpanel">
            <h4>Payment history</h4>
            {detail.payments?.length ? detail.payments.map((payment) => (
              <p key={payment.id}>{payment.kind} · {formatMoney(payment.amount)} · <StatusPill status={payment.status} /> · {payment.demo_reference}</p>
            )) : <p className="muted">No ledger entries.</p>}
          </div>
        </div>}
      </Modal>

      <Modal open={Boolean(chatOrder)} title={`Order #${chatOrder?.id} chat`} onClose={() => { setChatOrder(null); if (chatTimer.current) clearInterval(chatTimer.current) }} wide>
        {chatOrder && <div className="chat-panel">
          <div className="chat-meta"><Badge>{chatMeta.read_only ? 'read-only (delivered)' : 'active'}</Badge><span className="muted">Buyer, seller and assigned courier may write; admin review is read-only. No payment secrets are stored here.</span></div>
          <div className="chat-messages">
            {!messages.length ? <EmptyState title="No messages yet" description="Send gate instructions, ETA updates or delay notices." /> : messages.map((message) => (
              <div className={`chat-message ${message.sender_name === session?.user ? 'mine' : ''}`} key={message.id}>
                <strong>{message.sender_name}</strong><p>{message.body}</p>
                {message.attachment && <a href={message.attachment} target="_blank" rel="noreferrer">{message.attachment}</a>}
                <time>{formatDateTime(message.created_at)}</time>
              </div>
            ))}
          </div>
          {!chatMeta.read_only && session?.role !== 'admin' && <form className="chat-compose" onSubmit={async (e) => {
            e.preventDefault()
            if (!chatText.trim()) return
            const result = await run(() => api.post(`orders/${chatOrder.id}/chat`, { body: chatText, kind: 'text' }), null)
            if (result) { setChatText(''); setMessages(result.messages || []); setChatMeta(result) }
          }}><Input value={chatText} onChange={(e) => setChatText(e.target.value)} placeholder="Gate instructions, ETA update or delay notice" />
            <Button type="submit" disabled={busy}>Send</Button></form>}
        </div>}
      </Modal>

      <Modal open={confirmReturn} title="Record inspection failure / replanning" onClose={() => setConfirmReturn(false)}>
        <div className="form-stack">
          <p>Recording a failed inspection creates a return and runs the alternate search with the failed source excluded. No replacement order is created automatically.</p>
          <Field label="Reason"><Select value={returnForm.reason} onChange={(e) => setReturnForm({ ...returnForm, reason: e.target.value })}>{['incompatible', 'defective', 'wrong product', 'damaged'].map((reason) => <option key={reason}>{reason}</option>)}</Select></Field>
          <Field label="Evidence" required><Textarea rows={3} value={returnForm.evidence} onChange={(e) => setReturnForm({ ...returnForm, evidence: e.target.value })} placeholder="Describe inspection finding or attach evidence reference" /></Field>
          <div className="modal-actions"><Button variant="secondary" onClick={() => setConfirmReturn(false)}>Cancel</Button>
            <Button variant="danger" disabled={busy || !returnForm.evidence.trim()} onClick={async () => {
              const result = await run(() => api.post(`orders/${detail?.id}/inspection`, {
                accepted: false, reason: returnForm.reason, evidence: returnForm.evidence,
              }), null)
              if (result?.replan_case_id) { notify('Inspection failure recorded; alternate plans generated.'); onNavigate('returns') }
              else notify('Inspection failure recorded.')
              setConfirmReturn(false)
            }}>Record failure</Button></div>
        </div>
      </Modal>

    </div>
  )
}
