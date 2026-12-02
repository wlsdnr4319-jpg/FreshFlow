import { matchPath, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import './Layout.css'

const weekday = (date) => '일월화수목금토'[new Date(date).getUTCDay()]

function Layout({ menus }) {
  const { account, logout } = useAuth()
  const { pathname } = useLocation()
  // 지금 주소에 맞는 메뉴 이름을 상단 제목으로 (NavLink 가 고르는 규칙과 같음)
  const title = menus.find((m) => matchPath({ path: m.to, end: m.end ?? false }, pathname))?.label

  return (
    <div className="layout">
      <nav className="layout-nav">
        <div className="layout-brand">
          <span className="brand-logo" aria-hidden="true">🌿</span>
          <strong>FreshFlow</strong>
        </div>
        <p className="layout-role">
          {account.client_name ?? '관리자'} · {account.account_id}
        </p>
        {menus.map((m) => (
          <NavLink key={m.to} to={m.to} end={m.end}>
            {m.label}
          </NavLink>
        ))}
      </nav>
      <div className="layout-body">
        <header className="layout-top">
          <h1>{title}</h1>
          <div className="layout-top-right">
            {account.base_date && (
              <span className="chip">
                📅 기준일 {account.base_date} ({weekday(account.base_date)})
              </span>
            )}
            <span className="layout-user">
              {account.account_id} {account.name}
            </span>
            <button type="button" className="btn btn-sm" onClick={logout}>
              로그아웃
            </button>
          </div>
        </header>
        <main className="layout-main">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

export default Layout
