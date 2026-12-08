import { BarChart3, Bell, LayoutDashboard, LogOut, MessageSquareText, ReceiptText, Wallet } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../auth/useAuth'
import Brand from './Brand'

function initials(account) {
  const user = account?.user
  const first = user?.first_name?.trim().charAt(0)
  const last = user?.last_name?.trim().charAt(0)
  return `${first || user?.username?.charAt(0) || 'U'}${last || ''}`.toUpperCase()
}

export default function AppShell() {
  const { account, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [alertsData, setAlertsData] = useState({ alerts: [], total_alerts: 0 })
  const [alertsOpenPath, setAlertsOpenPath] = useState(null)
  const alertsRef = useRef(null)
  const alertsOpen = alertsOpenPath === location.pathname

  const userName =
    [account.user.first_name, account.user.last_name].filter(Boolean).join(' ') ||
    account.user.username

  const loadAlerts = useCallback(() => {
    api.get('budgets/alerts/')
      .then((response) => setAlertsData(response.data))
      .catch(() => {})
  }, [])

  useEffect(() => {
    let active = true
    api.get('budgets/alerts/')
      .then((response) => {
        if (active) setAlertsData(response.data)
      })
      .catch(() => {})
    const onUpdated = () => loadAlerts()
    window.addEventListener('expense-analyzer:budgets-updated', onUpdated)
    return () => {
      active = false
      window.removeEventListener('expense-analyzer:budgets-updated', onUpdated)
    }
  }, [loadAlerts])

  useEffect(() => {
    if (!alertsOpen) return undefined
    function handleOutsideClick(event) {
      if (alertsRef.current && !alertsRef.current.contains(event.target)) {
        setAlertsOpenPath(null)
      }
    }
    window.addEventListener('mousedown', handleOutsideClick)
    return () => window.removeEventListener('mousedown', handleOutsideClick)
  }, [alertsOpen])

  async function handleLogout() {
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      navigate('/login', {
        replace: true,
        state: {
          notice: 'You were signed out on this device, but the server could not confirm token revocation.',
        },
      })
    }
  }

  return (
    <div className="atelier-outer">
      <div className="atelier-frame">
        <header className="atelier-bar">
          <Brand subtitle={`${account.profile.currency} Edition`} to="/app" />

          <div className="atelier-bar-right">
            <nav aria-label="Workspace navigation" className="pill-cluster">
              <NavLink end to="/app">Overview</NavLink>
              <NavLink to="/app/transactions">Ledger</NavLink>
              <NavLink to="/app/budgets">Budgets</NavLink>
              <NavLink to="/app/analytics">Analytics</NavLink>
              <NavLink to="/app/simulator">Simulator</NavLink>
              <NavLink to="/app/assistant">Assistant</NavLink>
              <NavLink to="/app/profile">Profile</NavLink>
            </nav>

            <div className="account-cluster">
              <div className="alerts-anchor" ref={alertsRef}>
                <button
                  aria-expanded={alertsOpen}
                  aria-label={`Budget alerts (${alertsData.total_alerts})`}
                  className="signout-pill alerts-trigger"
                  onClick={() => setAlertsOpenPath((prev) => (prev === location.pathname ? null : location.pathname))}
                  title="Budget alerts"
                  type="button"
                >
                  <Bell aria-hidden="true" size={15} strokeWidth={1.75} />
                  {alertsData.total_alerts > 0 && (
                    <span className="alerts-badge">{alertsData.total_alerts}</span>
                  )}
                </button>
                {alertsOpen && (
                  <div className="alerts-popover" role="region" aria-label="Budget threshold notifications">
                    <div className="alerts-popover-head">
                      <span className="mono-tag">Budget alerts</span>
                      <NavLink to="/app/budgets">Manage</NavLink>
                    </div>
                    {alertsData.alerts.length === 0 ? (
                      <p className="alerts-empty">All configured budgets for this month are on track.</p>
                    ) : (
                      <ul className="alerts-list">
                        {alertsData.alerts.map((item) => (
                          <li key={`${item.scope}-${item.category || 'all'}`}>
                            <div>
                              <strong>{item.label}</strong>
                              <small>{item.utilization_percent}% used · ₹{item.spent} of ₹{item.budget_amount}</small>
                            </div>
                            <span className={`alert-pill alert-pill--${item.alert}`}>
                              {item.alert === 'exceeded' ? 'Exceeded' : 'Warning'}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>

              <NavLink className="account-chip" to="/app/profile">
                <span aria-hidden="true" className="monogram-pill">{initials(account)}</span>
                <span className="account-chip-name">{userName}</span>
              </NavLink>
              <button
                aria-label="Sign out"
                className="signout-pill"
                onClick={handleLogout}
                title="Sign out"
                type="button"
              >
                <LogOut aria-hidden="true" size={15} strokeWidth={1.75} />
              </button>
            </div>
          </div>
        </header>

        <main className="atelier-canvas" key={location.pathname}>
          <Outlet />
        </main>
      </div>

      <nav aria-label="Mobile navigation" className="mobile-dock mobile-dock--5">
        <NavLink end to="/app">
          <LayoutDashboard aria-hidden="true" size={17} strokeWidth={1.75} />
          <span>Overview</span>
        </NavLink>
        <NavLink to="/app/transactions">
          <ReceiptText aria-hidden="true" size={17} strokeWidth={1.75} />
          <span>Ledger</span>
        </NavLink>
        <NavLink to="/app/budgets">
          <Wallet aria-hidden="true" size={17} strokeWidth={1.75} />
          <span>Budgets</span>
        </NavLink>
        <NavLink to="/app/analytics">
          <BarChart3 aria-hidden="true" size={17} strokeWidth={1.75} />
          <span>Analytics</span>
        </NavLink>
        <NavLink to="/app/assistant">
          <MessageSquareText aria-hidden="true" size={17} strokeWidth={1.75} />
          <span>Assistant</span>
        </NavLink>
      </nav>
    </div>
  )
}
