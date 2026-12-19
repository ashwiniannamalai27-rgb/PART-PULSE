import React, { useState } from 'react'
import { Building2, Eye, EyeOff, LockKeyhole, ShieldCheck, UserRound } from 'lucide-react'
import { api } from '../api.js'
import { Button, Field, Input, InfoBanner, Select, Textarea } from '../components/ui.jsx'

const demoAccounts = ['Factory A', 'Factory B', 'Factory C', 'Repair Shop', 'admin', 'Engineer Demo', 'Courier Demo']

export default function Auth({ mode, setMode, onAuthenticated, onHome }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [showLoginPassword, setShowLoginPassword] = useState(false)
  const [showRegisterPassword, setShowRegisterPassword] = useState(false)
  const [login, setLogin] = useState({ name: 'Factory A', password: '' })
  const [form, setForm] = useState({
    company_name: '', business_type: 'factory', registration_number: '', gstin: '', udyam: '',
    representative: '', email: '', phone: '', address: '', password: '',
    manufactured_products: '', industrial_use_cases: '',
  })

  const change = (key) => (event) => setForm((previous) => ({ ...previous, [key]: event.target.value }))

  async function submitLogin(event) {
    event.preventDefault()
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await api.post('auth/login', login)
      onAuthenticated(result)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function submitRegister(event) {
    event.preventDefault()
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await api.post('auth/register', form)
      setMessage(result.message)
      setMode('login')
      setLogin((previous) => ({ ...previous, name: form.company_name }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-page">
      <button className="back-link" onClick={onHome}>← Back to overview</button>
      <div className="auth-card">
        <div className="auth-brand"><Building2 size={24} /> PART PULSE</div>
        <h1>{mode === 'login' ? 'Sign in to your company workspace' : 'Register your company'}</h1>
        <p className="muted">{mode === 'login'
          ? 'One account for buying and supplying spare parts. Access remains private to your company.'
          : 'Your account starts pending demo verification and admin approval.'}</p>
        {error && <div className="banner banner-error" role="alert">{error}</div>}
        {message && <div className="banner banner-success" role="status">{message}</div>}

        {mode === 'login' ? (
          <form onSubmit={submitLogin} className="form-stack">
            <Field label="Company / account name" required>
              <Input list="demo-accounts" value={login.name} onChange={(e) => setLogin({ ...login, name: e.target.value })} required autoComplete="username" />
              <datalist id="demo-accounts">{demoAccounts.map((name) => <option key={name} value={name} />)}</datalist>
            </Field>
            <Field label="Password" required>
              <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
                <Input
                  type={showLoginPassword ? 'text' : 'password'}
                  value={login.password}
                  onChange={(e) => setLogin({ ...login, password: e.target.value })}
                  placeholder="Enter your password"
                  required
                  autoComplete="current-password"
                  style={{ paddingRight: '42px' }}
                />
                <button
                  type="button"
                  onClick={() => setShowLoginPassword((prev) => !prev)}
                  aria-label={showLoginPassword ? 'Hide password' : 'Show password'}
                  style={{
                    position: 'absolute',
                    right: '8px',
                    background: 'none',
                    border: 0,
                    padding: '4px',
                    cursor: 'pointer',
                    color: 'var(--slate-500)',
                    display: 'inline-flex',
                    alignItems: 'center',
                    boxShadow: 'none',
                    transform: 'none',
                  }}
                >
                  {showLoginPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </Field>
            <Button type="submit" size="lg" disabled={busy} icon={LockKeyhole}>{busy ? 'Signing in…' : 'Sign in'}</Button>
            <p className="auth-switch">New company? <button type="button" className="link-btn" onClick={() => setMode('register')}>Register here</button></p>
          </form>
        ) : (
          <form onSubmit={submitRegister} className="form-stack form-grid">
            <Field label="Company name" required className="span-2"><Input value={form.company_name} onChange={change('company_name')} required /></Field>
            <Field label="Business type"><Select value={form.business_type} onChange={change('business_type')}>
              <option value="factory">Factory</option><option value="repair shop">Repair shop</option><option value="supplier">Supplier</option><option value="other">Other</option>
            </Select></Field>
            <Field label="Business registration number"><Input value={form.registration_number} onChange={change('registration_number')} /></Field>
            <Field label="GSTIN" hint="Demo field; no government service is contacted"><Input value={form.gstin} onChange={change('gstin')} /></Field>
            <Field label="Udyam / MSME number" hint="Use this if GSTIN is not applicable"><Input value={form.udyam} onChange={change('udyam')} /></Field>
            <Field label="Authorized representative" required><Input value={form.representative} onChange={change('representative')} required /></Field>
            <Field label="Contact email" required><Input type="email" value={form.email} onChange={change('email')} required /></Field>
            <Field label="Phone" required><Input value={form.phone} onChange={change('phone')} required /></Field>
            <Field label="Company address" className="span-2"><Textarea rows={2} value={form.address} onChange={change('address')} /></Field>
            <Field label="Manufactured products" hint="Optional; one product per line." className="span-2"><Textarea rows={2} value={form.manufactured_products} onChange={change('manufactured_products')} /></Field>
            <Field label="Industrial use cases" hint="Optional; one application per line." className="span-2"><Textarea rows={2} value={form.industrial_use_cases} onChange={change('industrial_use_cases')} /></Field>
            <Field label="Password" required hint="Minimum 8 characters" className="span-2">
              <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
                <Input
                  type={showRegisterPassword ? 'text' : 'password'}
                  minLength={8}
                  value={form.password}
                  onChange={change('password')}
                  placeholder="Minimum 8 characters"
                  required
                  autoComplete="new-password"
                  style={{ paddingRight: '42px' }}
                />
                <button
                  type="button"
                  onClick={() => setShowRegisterPassword((prev) => !prev)}
                  aria-label={showRegisterPassword ? 'Hide password' : 'Show password'}
                  style={{
                    position: 'absolute',
                    right: '8px',
                    background: 'none',
                    border: 0,
                    padding: '4px',
                    cursor: 'pointer',
                    color: 'var(--slate-500)',
                    display: 'inline-flex',
                    alignItems: 'center',
                    boxShadow: 'none',
                    transform: 'none',
                  }}
                >
                  {showRegisterPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </Field>
            <div className="span-2"><Button type="submit" size="lg" disabled={busy} icon={ShieldCheck}>{busy ? 'Submitting…' : 'Submit registration'}</Button></div>
            <p className="auth-switch span-2">Already registered? <button type="button" className="link-btn" onClick={() => setMode('login')}>Sign in</button></p>
          </form>
        )}

        <div className="auth-demo">
          <UserRound size={16} />
          <div><strong>Demo accounts</strong><p>{demoAccounts.join(', ')}. New registrations require admin approval.</p></div>
        </div>
        <InfoBanner>Demo integrations: contact OTP, bank status and government checks are simulated. Do not enter real banking credentials or secret business data.</InfoBanner>
      </div>
    </div>
  )
}