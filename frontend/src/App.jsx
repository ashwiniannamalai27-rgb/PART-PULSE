
import React, { useEffect, useState } from 'react'

import {
  Activity,
  BarChart3,
  Boxes,
  Building2,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Menu,
  PackageSearch,
  RotateCcw,
  Search,
  ShieldCheck,
  Siren,
  X,
  Home,
  UserCircle
} from 'lucide-react'

import { api } from './api.js'
import { Button } from './components/ui.jsx'

import Admin from './pages/Admin.jsx'
import Auth from './pages/Auth.jsx'
import Catalogue from './pages/Catalogue.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Emergency from './pages/Emergency.jsx'
import Inventory from './pages/Inventory.jsx'
import Landing from './pages/Landing.jsx'
import MarketplaceHome from './pages/MarketplaceHome.jsx'
import Companies from './pages/Companies.jsx'
import Orders from './pages/Orders.jsx'
import Ranking from './pages/Ranking.jsx'
import Returns from './pages/Returns.jsx'

import './PublicLayout.css'

const navGroups = {
  company: [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'emergency', label: 'Emergency recovery', icon: Siren },
    { id: 'inventory', label: 'Inventory & machines', icon: Boxes },
    { id: 'catalogue', label: 'Spare parts marketplace', icon: PackageSearch },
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

const PUBLIC_PAGES = [
  'landing',
  'catalogue',
  'companies',
  'auth'
]

const PRIVATE_PAGES = [
  'dashboard',
  'emergency',
  'inventory',
  'orders',
  'returns',
  'ranking',
  'admin'
]

function getPageFromUrl() {
  const path = window.location.pathname
    .replace(/^\/+|\/+$/g, '')
    .toLowerCase()

  if (!path) return 'landing'

  if (/^companies\/\d+$/.test(path)) return 'companies'
  return [...PUBLIC_PAGES, ...PRIVATE_PAGES].includes(path) ? path : 'landing'
}

function getCompanyIdFromUrl() {
  const match = window.location.pathname.match(/^\/companies\/(\d+)\/?$/i)
  return match ? Number(match[1]) : null
}

function pageUrl(page, options = {}) {
  if (page === 'companies' && options.companyId) {
    return `/companies/${options.companyId}`
  }
  return page === 'landing' ? '/' : `/${page}`
}

function canAccess(session, page) {
  if (PUBLIC_PAGES.includes(page)) return true
  if (!session) return false

  return (navGroups[session.role] || [])
    .some(item => item.id === page)
}

export default function App() {
  const [session, setSession] = useState(null)
  const [authChecked, setAuthChecked] = useState(false)
  const [page, setPage] = useState(getPageFromUrl)
  const [authMode, setAuthMode] = useState('login')

  const [returnTo, setReturnTo] = useState('dashboard')
  const [returnOptions, setReturnOptions] = useState({})

  const [dashboard, setDashboard] = useState(null)
  const [options, setOptions] = useState({})
  const [toast, setToast] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [publicMenuOpen, setPublicMenuOpen] = useState(false)
  const [error, setError] = useState('')

  async function loadDashboard() {
    try {
      setDashboard(await api.get('dashboard'))
    } catch (err) {
      setError(err.message)
    }
  }

  function changePage(next, nextOptions = {}, replace = false) {
    setPage(next)
    setOptions(nextOptions)
    setError('')
    setSidebarOpen(false)
    setPublicMenuOpen(false)

    const url = pageUrl(next, nextOptions)

    if (window.location.pathname !== url) {
      if (replace) {
        window.history.replaceState({}, '', url)
      } else {
        window.history.pushState({}, '', url)
      }
    }
  }

  // Restore existing login session

  useEffect(() => {
    async function initialize() {
      const initialPage = getPageFromUrl()

      try {
        const data = await api.get('auth/me')

        setSession(data)

        if (initialPage === 'auth') {
          changePage('dashboard', {}, true)
        } else if (canAccess(data, initialPage)) {
          changePage(initialPage, { companyId: getCompanyIdFromUrl() }, true)
        } else {
          changePage('dashboard', {}, true)
        }

        await loadDashboard()

      } catch {
        setSession(null)

        if (PRIVATE_PAGES.includes(initialPage)) {
          setReturnTo(initialPage)
          setAuthMode('login')
          changePage('auth', {}, true)
        } else {
          changePage(initialPage, { companyId: getCompanyIdFromUrl() }, true)
        }

      } finally {
        setAuthChecked(true)
      }
    }

    initialize()
  }, [])

  // Browser back and forward navigation

  useEffect(() => {
    function onPopState() {
      const next = getPageFromUrl()

      if (!session && PRIVATE_PAGES.includes(next)) {
        setReturnTo(next)
        setReturnOptions({})
        setAuthMode('login')
        changePage('auth', {}, true)
        return
      }

      if (session && !canAccess(session, next)) {
        changePage('dashboard', {}, true)
        return
      }

      setPage(next)
      setOptions({ companyId: getCompanyIdFromUrl() })
      setSidebarOpen(false)
      setPublicMenuOpen(false)
    }

    window.addEventListener('popstate', onPopState)

    return () => {
      window.removeEventListener('popstate', onPopState)
    }
  }, [session])

  useEffect(() => {
    if (!toast) return undefined

    const timer = setTimeout(() => setToast(''), 4500)

    return () => clearTimeout(timer)
  }, [toast])

  function openAuth(
    mode = 'login',
    destination = 'dashboard',
    destinationOptions = {}
  ) {
    setAuthMode(mode)
    setReturnTo(destination)
    setReturnOptions(destinationOptions)
    changePage('auth')
  }

  function navigate(next, nextOptions = {}) {

    // Guests can browse public pages

    if (PUBLIC_PAGES.includes(next)) {
      changePage(next, nextOptions)
      return
    }

    // Login required for private pages

    if (!session) {
      openAuth('login', next, nextOptions)
      return
    }

    // Role-based page protection

    if (!canAccess(session, next)) {
      setToast('You do not have access to this page.')
      return
    }

    changePage(next, nextOptions)

    if (!dashboard) loadDashboard()
  }

  async function authenticated(data) {
    setSession(data)

    const destination = canAccess(data, returnTo)
      ? returnTo
      : 'dashboard'

    changePage(destination, returnOptions, true)

    setReturnTo('dashboard')
    setReturnOptions({})

    await loadDashboard()
  }

  async function logout() {
    try {
      await api.post('auth/logout', {})
    } catch {
      setToast('Server sign-out could not be confirmed.')
    }

    setSession(null)
    setDashboard(null)
    setReturnTo('dashboard')
    setReturnOptions({})
    changePage('landing')
  }

  function requireLogin(destination, destinationOptions = {}) {
    if (session) {
      navigate(destination, destinationOptions)
    } else {
      openAuth('login', destination, destinationOptions)
    }
  }

  const pageProps = {
    notify: setToast,
    onNavigate: navigate,
    session,
    onRequireLogin: requireLogin,
    navigationOptions: options
  }

  if (!authChecked) {
    return (
      <div className="boot-screen">
        <Activity size={28} />
        <p>Loading PART PULSE...</p>
      </div>
    )
  }

  // Authentication page

  if (page === 'auth') {
    return (
      <Auth
        mode={authMode}
        setMode={setAuthMode}
        onAuthenticated={authenticated}
        onHome={() => navigate('landing')}
      />
    )
  }

  // Public landing page

  if (page === 'landing') {
    return (
      <div className="public-site">

        <PublicNavbar
          session={session}
          page={page}
          navigate={navigate}
          openAuth={openAuth}
          logout={logout}
          menuOpen={publicMenuOpen}
          setMenuOpen={setPublicMenuOpen}
        />

        <Landing
          onLogin={() => openAuth('login')}
          onRegister={() => openAuth('register')}
          onEmergency={() => navigate('emergency')}
          onSearch={search => navigate('catalogue', { search })}
          marketplace={(
            <MarketplaceHome
              onNavigate={navigate}
              onRequireLogin={requireLogin}
              session={session}
            />
          )}
        />

        <PublicFooter />

      </div>
    )
  }

  // Public marketplace

  if (page === 'catalogue') {
    return (
      <div className="public-site">

        <PublicNavbar
          session={session}
          page={page}
          navigate={navigate}
          openAuth={openAuth}
          logout={logout}
          menuOpen={publicMenuOpen}
          setMenuOpen={setPublicMenuOpen}
        />

        <main className="public-content">

          {!session && (
            <div className="guest-banner">
              <ShieldCheck size={20} />

              <span>
                Browse spare parts freely.
                Sign in when you need to make a purchase
                or submit a recovery request.
              </span>
            </div>
          )}

          <Catalogue {...pageProps} />

        </main>

        <PublicFooter />

        {toast && (
          <div className="toast" role="status">
            {toast}
          </div>
        )}

      </div>
    )
  }

  if (page === 'companies') {
    return (
      <div className="public-site">
        <PublicNavbar
          session={session}
          page={page}
          navigate={navigate}
          openAuth={openAuth}
          logout={logout}
          menuOpen={publicMenuOpen}
          setMenuOpen={setPublicMenuOpen}
        />
        <main className="public-content">
          <Companies
            companyId={options.companyId}
            onNavigate={navigate}
            onRequireLogin={requireLogin}
          />
        </main>
        <PublicFooter />
        {toast && <div className="toast" role="status">{toast}</div>}
      </div>
    )
  }

  // Private workspace

  if (!session) {
    return (
      <Auth
        mode={authMode}
        setMode={setAuthMode}
        onAuthenticated={authenticated}
        onHome={() => navigate('landing')}
      />
    )
  }

  const items = navGroups[session.role] || []

  const currentLabel =
    items.find(item => item.id === page)?.label ||
    'Workspace'

  let content

  switch (page) {

    case 'emergency':
      content = (
        <Emergency
          {...pageProps}
          initialCaseId={options.caseId}
          initialPartModel={options.partModel}
          initialMachineModel={options.machineModel}
        />
      )
      break

    case 'inventory':
      content = <Inventory {...pageProps} />
      break

    case 'orders':
      content = <Orders {...pageProps} />
      break

    case 'returns':
      content = <Returns {...pageProps} />
      break

    case 'ranking':
      content = <Ranking {...pageProps} />
      break

    case 'admin':
      content = session.role === 'admin'
        ? <Admin {...pageProps} />
        : <p>Access denied.</p>
      break

    default:
      content = dashboard ? (
        <Dashboard
          data={dashboard}
          refresh={loadDashboard}
          {...pageProps}
        />
      ) : (
        <div className="page-stack">
          <Search size={24} />
          <p>Loading dashboard...</p>
        </div>
      )
  }

  return (
    <div className="app-shell">

      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>

        <div className="sidebar-brand">
          <Activity size={22} />
          <span>PART PULSE</span>

          <button
            className="icon-btn mobile-only"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <div className="sidebar-account">
          <Building2 size={18} />

          <div>
            <strong>
              {session.company || 'Platform'}
            </strong>

            <small>
              {session.user} · {session.role}
            </small>
          </div>
        </div>

        <nav aria-label="Main navigation">

          <button onClick={() => navigate('landing')}>
            <Home size={18} />
            Website home
          </button>

          {items.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={page === id ? 'active' : ''}
              onClick={() => navigate(id)}
            >
              <Icon size={18} />
              {label}
            </button>
          ))}

        </nav>

        <div className="sidebar-footer">
          <span className="demo-tag">
            DEMO ENVIRONMENT
          </span>

          <p>No real payments, verification or GPS.</p>
        </div>

      </aside>

      <div className="app-main">

        <header className="topbar">

          <button
            className="icon-btn mobile-only"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open navigation"
          >
            <Menu size={20} />
          </button>

          <div>
            <span className="eyebrow">
              PART PULSE · INDUSTRIAL RECOVERY NETWORK
            </span>

            <strong>{currentLabel}</strong>
          </div>

          <div className="topbar-actions">

            <span className="role-chip">
              {session.role}
            </span>

            <Button
              variant="ghost"
              icon={LogOut}
              onClick={logout}
            >
              Sign out
            </Button>

          </div>

        </header>

        <div className="content-area">

          {error && (
            <div className="banner banner-error" role="alert">
              {error}
            </div>
          )}

          {content}

          <footer className="app-footer">
            PART PULSE prototype · Demo integrations only
            · Not for actual industrial decisions
          </footer>

        </div>

      </div>

      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}

    </div>
  )
}

function PublicNavbar({
  session,
  page,
  navigate,
  openAuth,
  logout,
  menuOpen,
  setMenuOpen
}) {
  return (
    <header className="public-navbar">

      <button
        className="public-brand"
        onClick={() => navigate('landing')}
      >
        <span className="public-logo">
          <Activity size={25} />
        </span>

        <span>
          <strong>PART PULSE</strong>
          <small>Industrial recovery network</small>
        </span>
      </button>

      <button
        className="public-menu-toggle"
        aria-label="Toggle navigation"
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen(!menuOpen)}
      >
        {menuOpen ? <X /> : <Menu />}
      </button>

      <nav className={`public-links ${menuOpen ? 'open' : ''}`}>

        <button
          className={page === 'landing' ? 'active' : ''}
          onClick={() => navigate('landing')}
        >
          Home
        </button>

        <button
          className={page === 'catalogue' ? 'active' : ''}
          onClick={() => navigate('catalogue')}
        >
          Spare Parts
        </button>

        <button onClick={() => navigate('companies')}>
          Companies
        </button>

        <button onClick={() => navigate('emergency')}>
          Find Missing Part
        </button>

        <button onClick={() => navigate('orders')}>
          My Orders
        </button>

        {session ? (
          <>
            <Button
              icon={UserCircle}
              onClick={() => navigate('dashboard')}
            >
              My Dashboard
            </Button>

            <Button
              variant="ghost"
              icon={LogOut}
              onClick={logout}
            >
              Sign out
            </Button>
          </>
        ) : (
          <>
            <Button
              variant="secondary"
              onClick={() => openAuth('login', 'dashboard')}
            >
              Sign in
            </Button>

            <Button
              onClick={() => openAuth('register', 'dashboard')}
            >
              Register company
            </Button>
          </>
        )}

      </nav>

    </header>
  )
}

function PublicFooter() {
  return (
    <footer className="public-footer">

      <div>
        <strong>PART PULSE</strong>
        <p>Failure-resilient industrial spare part recovery.</p>
      </div>

      <p>
        Hackathon prototype · Simulated integrations only
      </p>

    </footer>
  )
}
