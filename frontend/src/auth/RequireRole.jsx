import { Navigate, Outlet } from 'react-router-dom'
import { homePath, useAuth } from './AuthContext'

function RequireRole({ role }) {
  const { account } = useAuth()
  if (!account) return <Navigate to="/login" replace />
  if (account.role !== role) return <Navigate to={homePath(account.role)} replace />
  return <Outlet />
}

export default RequireRole