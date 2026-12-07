import { Route, Routes } from 'react-router-dom'
import Layout from './layouts/Layout'
import HomePage from './pages/admin/HomePage'
import DashboardPage from './pages/admin/DashboardPage'
import OrdersPage from './pages/admin/OrdersPage'
import ContractsPage from './pages/admin/ContractsPage'
import InventoryPage from './pages/admin/InventoryPage'
import ForecastPage from './pages/admin/ForecastPage'
import ClientsPage from './pages/admin/ClientsPage'
import ItemRequestsPage from './pages/admin/ItemRequestsPage'
import SettingsPage from './pages/admin/SettingsPage'

const adminMenus = [
  { to: '/admin', label: '홈', end: true },
  { to: '/admin/dashboard', label: '대시보드' },
  { to: '/admin/orders', label: '주문 관리' },
  { to: '/admin/contracts', label: '가격 계약' },
  { to: '/admin/item-requests', label: '품종 요청' },
  { to: '/admin/inventory', label: '재고·입고' },
  { to: '/admin/forecast', label: '예측·발주 추천' },
  { to: '/admin/clients', label: '거래처 관리' },
  { to: '/admin/settings', label: '설정' },
]

function AdminRoutes() {
  return (
    <Routes>
      <Route element={<Layout menus={adminMenus} />}>
        <Route index element={<HomePage />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="contracts" element={<ContractsPage />} />
        <Route path="item-requests" element={<ItemRequestsPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="forecast" element={<ForecastPage />} />
        <Route path="clients" element={<ClientsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  )
}

export default AdminRoutes