import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './layouts/Layout'
import LoginPage from './pages/LoginPage'
import UserHomePage from './pages/user/HomePage'
import OrderPage from './pages/user/OrderPage'
import MyOrdersPage from './pages/user/MyOrdersPage'
import UserContractsPage from './pages/user/ContractsPage'
import StatsPage from './pages/user/StatsPage'
import RequestsPage from './pages/user/RequestsPage'
import RequireRole from './auth/RequireRole'

// admin 화면은 /admin 에 들어올 때만 내려받는다
const AdminRoutes = lazy(() => import('./AdminRoutes'))


const userMenus = [
  { to: '/user', label: '홈', end: true },
  { to: '/user/order', label: '주문하기' },
  { to: '/user/orders', label: '내 주문 내역' },
  { to: '/user/contracts', label: '계약 내역' },
  { to: '/user/stats', label: '구매 통계' },
  { to: '/user/requests', label: '품종 요청' },
]

function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/login" replace />} />
      <Route path="/login" element={<LoginPage />} />

    <Route element={<RequireRole role="user" />}>
      <Route path="/user" element={<Layout menus={userMenus} />}>
        <Route index element={<UserHomePage />} />
        <Route path="order" element={<OrderPage />} />
        <Route path="orders" element={<MyOrdersPage />} />
        <Route path="contracts" element={<UserContractsPage />} />
        <Route path="stats" element={<StatsPage />} />
        <Route path="requests" element={<RequestsPage />} />
      </Route>
    </Route>
    <Route element={<RequireRole role="admin" />}>
      <Route
        path="/admin/*"
        element={
          <Suspense fallback={<p>불러오는 중…</p>}>
            <AdminRoutes />
          </Suspense>
        }
      />
    </Route>

      <Route path="*" element={<p>없는 페이지예요.</p>} />
    </Routes>
  )
}

export default App