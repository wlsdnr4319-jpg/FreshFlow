import { useEffect, useState } from 'react'
import { matchPath, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import FreshFlowPet from '../components/mascot/FreshFlowPet'
import './Layout.css'

const weekday = (date) => '일월화수목금토'[new Date(date).getUTCDay()]

function Layout({ menus }) {
  const { account, logout } = useAuth()
  const { pathname } = useLocation()
  // 지금 주소에 맞는 메뉴 이름을 상단 제목으로 (NavLink 가 고르는 규칙과 같음)
  const title = menus.find((m) => matchPath({ path: m.to, end: m.end ?? false }, pathname))?.label
  const [failure, setFailure] = useState(null) // 화면이 처리 안 한 요청 실패 { path, message }

  // 화면들의 불러오기(.then)는 실패를 따로 받지 않는다 → 여기서 한 번에 보여 준다
  useEffect(() => {
    function onRejection(e) {
      const err = e.reason
      if (err?.status === 401) logout() // 갱신까지 실패 = 세션 끝 → 로그인 화면
      else setFailure({ path: window.location.pathname, message: err?.message ?? String(err) })
    }
    window.addEventListener('unhandledrejection', onRejection)
    return () => window.removeEventListener('unhandledrejection', onRejection)
  }, [logout])

  return (
    <div className="layout">
      <nav className="layout-nav">
        <div className="layout-brand">
          <div className="brand-mascot" aria-hidden="true">
            <FreshFlowPet size={104} />
          </div>
          <div className="brand-text">
            <strong>FreshFlow</strong>
            <span className="layout-role">
              {account.client_name ?? '관리자'} · {account.account_id}
            </span>
          </div>
        </div>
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
          {failure?.path === pathname && (
            <p role="alert" className="banner banner-red">
              서버 요청이 실패했습니다: {failure.message}
            </p>
          )}
          <Outlet />
        </main>
      </div>
    </div>
  )
}

export default Layout
