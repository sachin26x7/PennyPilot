import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'

export default function ProtectedRoute() {
  const { account, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return <div className="screen-loading" role="status">Loading your workspace…</div>
  }

  if (!account) {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return <Outlet />
}
