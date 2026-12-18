import React, { useEffect, useState } from 'react'
import { Activity, BarChart3, Boxes, Building2, ClipboardList, LayoutDashboard, LogOut, Menu, PackageSearch, RotateCcw, Search, ShieldCheck, Siren, X } from 'lucide-react'
import { api } from './api.js'
import { Button } from './components/ui.jsx'
import Admin from './pages/Admin.jsx'
import Auth from './pages/Auth.jsx'
import Catalogue from './pages/Catalogue.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Emergency from './pages/Emergency.jsx'
import Inventory from './pages/Inventory.jsx'
import Landing from './pages/Landing.jsx'
import Orders from './pages/Orders.jsx'
import Ranking from './pages/Ranking.jsx'
import Returns from './pages/Returns.jsx'

const navGroups = {
  company: [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'emergency', label: 'Emergency recovery', icon: Siren },
    { id: 'inventory', label: 'Inventory & machines', icon: Boxes },
    { id: 'catalogue', label: 'Catalogue & passports', icon: PackageSearch },
    { id: 'orders', label: 'Orders & delivery', icon: ClipboardList },
    { id: 'returns', label: 'Returns & replanning', icon: RotateCcw },
    { id: 'ranking', label: 'Company ranking', icon: BarChart3 },
  ],
  engineer: [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'emergency', label: 'Compatibility reviews', icon: Siren },
    { id: 'inventory', label: 'Inventory evidence', icon: Boxes },
    { id: 'catalogue', label: 'Catalogue & passports', icon: PackageSearch },
  ],
  courier: [
    { id: 'dashboard', label: 'Overview', icon: LayoutDashboard },
    { id: 'orders', label: 'Assigned deliveries & chat', icon: ClipboardList },
  ],
  admin: [
    { id: 'dashboard', label: 'Platform overview', icon: LayoutDashboard },
    { id: 'admin', label: 'Admin console', icon: ShieldCheck },
    { id: 'ranking', label: 'Verified ranking', icon: BarChart3 },
    { id: 'orders', label: 'Order monitoring', icon: ClipboardList },
  ],
}

export default function App() {
  const [session, setSession] = useState(null)
  const [authChecked, setAuthChecked] = useState(false)
  const [page, setPage] = useState('landing')
  const [authMode, setAuthMode] = useState('login')
  const [dashboard, setDashboard] = useState(null)
  const [options, setOptions] = useState({})
  const [toast, setToast] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [error, setError] = useState('')

  async function loadDashboard() {
    try { setDashboard(await api.get('dashboard')) }
    catch (err) { setError(err.message) }
  }

  useEffect(() => {
    api.get('auth/me').then(async (data) => {
      setSession(data)
      await loadDashboard()
      setPage('dashboard')
    }).catch(() => { setSession(null) }).finally(() => setAuthChecked(true))
  }, [])

  useEffect(() => {
    if (!toast) return undefined
    const timer = setTimeout(() => setToast(''), 4500)
    return () => clearTimeout(timer)
  }, [toast])

  function navigate(next, nextOptions = {}) {
    setPage(next)
    setOptions(nextOptions)
    setError('')
    setSidebarOpen(false)
    if (session && !dashboard) loadDashboard()
  }

  async function authenticated(data) {
    setSession(data)
    setPage('dashboard')
    setError('')
    await loadDashboard()
  }

  async function logout() {
    try { await api.post('auth/logout', {}) } catch { /* clear locally regardless */ }
    setSession(null); setDashboard(null); setPage('landing'); setOptions({})
  }

  if (!authChecked) return <div className="boot-screen"><Activity size={28} /><p>Loading PART PULSE…</p></div>

  if (!session) {
    if (page === 'auth') return <Auth mode={authMode} setMode={setAuthMode} onAuthenticated={authenticated} onHome={() => setPage('landing')} />
    return <Landing onLogin={() => { setAuthMode('login'); setPage('auth') }} onRegister={() => { setAuthMode('register'); setPage('auth') }}
      onEmergency={() => { setAuthMode('login'); setPage('auth') }} />
  }

  const items = navGroups[session.role] || navGroups.company
  const currentLabel = items.find((item) => item.id === page)?.label || 'Workspace'

  const pageProps = { notify: setToast, onNavigate: navigate, session }
  let content
  switch (page) {
    case 'emergency': content = <Emergency {...pageProps} initialCaseId={options.caseId} />; break
    case 'inventory': content = <Inventory {...pageProps} />; break
    case 'catalogue': content = <Catalogue {...pageProps} />; break
    case 'orders': content = <Orders {...pageProps} />; break
    case 'returns': content = <Returns {...pageProps} />; break
    case 'ranking': content = <Ranking {...pageProps} />; break
    case 'admin': content = session.role === 'admin' ? <Admin {...pageProps} /> : <Dashboard data={dashboard} refresh={loadDashboard} {...pageProps} />; break
    default: content = dashboard ? <Dashboard data={dashboard} refresh={loadDashboard} {...pageProps} /> : <div className="page-stack"><Search size={24} /><p>Loading dashboard…</p></div>
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-brand"><Activity size={22} /><span>PART PULSE</span><button className="icon-btn mobile-only" onClick={() => setSidebarOpen(false)} aria-label="Close navigation"><X size={18} /></button></div>
        <div className="sidebar-account"><Building2 size={18} /><div><strong>{session.company || 'Platform'}</strong><small>{session.user} · {session.role}</small></div></div>
        <nav aria-label="Main navigation">
          {items.map(({ id, label, icon: Icon }) => (
            <button key={id} className={page === id ? 'active' : ''} onClick={() => navigate(id)}><Icon size={18} />{label}</button>
          ))}
        </nav>
        <div className="sidebar-footer"><span className="demo-tag">DEMO ENVIRONMENT</span><p>No real payments, verification or GPS.</p></div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <button className="icon-btn mobile-only" onClick={() => setSidebarOpen(true)} aria-label="Open navigation"><Menu size={20} /></button>
          <div><span className="eyebrow">PART PULSE · INDUSTRIAL RECOVERY NETWORK</span><strong>{currentLabel}</strong></div>
          <div className="topbar-actions">
            <span className="role-chip">{session.role}</span>
            <Button variant="ghost" icon={LogOut} onClick={logout}>Sign out</Button>
          </div>
        </header>
        <div className="content-area">
          {error && <div className="banner banner-error" role="alert">{error}</div>}
          {content}
          <footer className="app-footer">PART PULSE prototype · Demo integrations only · Not for actual industrial decisions</footer>
        </div>
      </div>
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  )
}
