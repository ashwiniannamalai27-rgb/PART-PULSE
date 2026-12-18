import React from 'react'

export function Section({ title, subtitle, actions, children, className = '' }) {
  return (
    <section className={`panel ${className}`}>
      <div className="panel-head">
        <div>
          <h2>{title}</h2>
          {subtitle && <p className="muted">{subtitle}</p>}
        </div>
        {actions && <div className="panel-actions">{actions}</div>}
      </div>
      {children}
    </section>
  )
}

export function StatCard({ icon: Icon, label, value, note, tone = 'teal' }) {
  return (
    <article className={`stat-card stat-${tone}`}>
      <div className="stat-top">
        <span className="stat-label">{label}</span>
        {Icon && <Icon size={18} aria-hidden="true" />}
      </div>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </article>
  )
}

export function Button({ variant = 'primary', size = 'md', icon: Icon, children, className = '', ...props }) {
  return (
    <button className={`btn btn-${variant} btn-${size} ${className}`} {...props}>
      {Icon && <Icon size={16} aria-hidden="true" />}
      {children}
    </button>
  )
}

export function Badge({ children, tone = 'neutral' }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

export function StatusPill({ status }) {
  const value = String(status || 'unknown').toLowerCase()
  let tone = 'neutral'
  if (['approved', 'verified', 'active', 'confirmed', 'settled', 'delivered', 'accepted', 'available', 'demo refunded'].includes(value)) tone = 'success'
  else if (['pending', 'staged', 'reserved', 'assigned', 'in transit', 'needs check', 'under review', 'awaiting confirmation'].includes(value)) tone = 'warning'
  else if (['rejected', 'cancelled', 'failed', 'disputed', 'inspection failed', 'no safe plan'].includes(value)) tone = 'danger'
  else if (['potential', 'backup', 'demo', 'not available'].includes(value)) tone = 'info'
  return <Badge tone={tone}>{status || 'unknown'}</Badge>
}

export function Field({ label, hint, error, required, children, className = '' }) {
  return (
    <label className={`field ${className}`}>
      <span className="field-label">
        {label} {required && <em aria-hidden="true">*</em>}
      </span>
      {children}
      {hint && <small className="field-hint">{hint}</small>}
      {error && <small className="field-error" role="alert">{error}</small>}
    </label>
  )
}

export function Input(props) {
  return <input className="input" {...props} />
}

export function Select(props) {
  return <select className="input" {...props} />
}

export function Textarea(props) {
  return <textarea className="input textarea" {...props} />
}

export function Loading({ label = 'Loading…' }) {
  return (
    <div className="state state-loading" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      {label}
    </div>
  )
}

export function EmptyState({ title = 'Nothing here yet', description, action }) {
  return (
    <div className="state state-empty">
      <strong>{title}</strong>
      {description && <p className="muted">{description}</p>}
      {action}
    </div>
  )
}

export function ErrorBanner({ message, onClose }) {
  if (!message) return null
  return (
    <div className="banner banner-error" role="alert">
      <span>{message}</span>
      {onClose && <button className="icon-btn" onClick={onClose} aria-label="Dismiss error">×</button>}
    </div>
  )
}

export function InfoBanner({ children }) {
  return <div className="banner banner-info">{children}</div>
}

export function ConfirmDialog({ open, title, description, confirmLabel = 'Confirm', onConfirm, onCancel, busy }) {
  if (!open) return null
  return (
    <div className="modal-backdrop" role="presentation" onClick={onCancel}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title" onClick={(e) => e.stopPropagation()}>
        <h3 id="confirm-title">{title}</h3>
        <p>{description}</p>
        <div className="modal-actions">
          <Button variant="secondary" onClick={onCancel} disabled={busy}>Cancel</Button>
          <Button variant="danger" onClick={onConfirm} disabled={busy}>{busy ? 'Working…' : confirmLabel}</Button>
        </div>
      </div>
    </div>
  )
}

export function Modal({ open, title, onClose, children, wide }) {
  if (!open) return null
  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div className={`modal ${wide ? 'modal-wide' : ''}`} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button className="icon-btn" onClick={onClose} aria-label="Close dialog">×</button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function DataTable({ columns, rows, emptyText = 'No records to display.', compact }) {
  if (!rows?.length) return <EmptyState title="No records" description={emptyText} />
  return (
    <div className="table-wrap">
      <table className={`data-table ${compact ? 'compact' : ''}`}>
        <thead>
          <tr>{columns.map((col) => <th key={col.key}>{col.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={row.id ?? index}>
              {columns.map((col) => (
                <td key={col.key} data-label={col.label}>{col.render ? col.render(row) : row[col.key] ?? '—'}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Tabs({ tabs, active, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((tab) => (
        <button key={tab.id} role="tab" aria-selected={active === tab.id} className={active === tab.id ? 'active' : ''}
          onClick={() => onChange(tab.id)}>
          {tab.label}
        </button>
      ))}
    </div>
  )
}
