import { useEffect, useRef, useState } from 'react'
import { matchPath, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { getNotifications, markNotificationsRead } from '../api/notifications'
import { useAuth } from '../auth/AuthContext'
import FreshFlowPet from '../components/mascot/FreshFlowPet'
import './Layout.css'

const weekday = (date) => '일월화수목금토'[new Date(date).getUTCDay()]

function formatNotiTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

function Layout({ menus }) {
  const { account, logout } = useAuth()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  // 지금 주소에 맞는 메뉴 이름을 상단 제목으로 (NavLink 가 고르는 규칙과 같음)
  const title = menus.find((m) => matchPath({ path: m.to, end: m.end ?? false }, pathname))?.label
  const [failure, setFailure] = useState(null) // 화면이 처리 안 한 요청 실패 { path, message }
  const [notiData, setNotiData] = useState({ unread_count: 0, items: [] })
  const [notiOpen, setNotiOpen] = useState(false)
  const [toast, setToast] = useState(null)
  const notiWrapRef = useRef(null)
  const maxSeenIdRef = useRef(0)
  const initializedRef = useRef(false)
  const toastTimerRef = useRef(null)

  const targetPathFor = (item) => {
    if (item?.event_type?.startsWith('ITEM_REQUEST_')) {
      return account.role === 'admin' ? '/admin/item-requests' : '/user/requests'
    }
    return account.role === 'admin' ? '/admin/orders' : '/user/orders'
  }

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

  // 5초마다 새 주문/출고/취소 알림을 확인합니다
  useEffect(() => {
    let cancelled = false

    function pullNotifications() {
      if (document.hidden) return
      getNotifications()
        .then((res) => {
          if (cancelled) return
          const items = res.items ?? []
          const maxId = items.reduce((m, it) => Math.max(m, it.notification_id), 0)
          if (!initializedRef.current) {
            initializedRef.current = true
            maxSeenIdRef.current = maxId
          } else if (maxId > maxSeenIdRef.current) {
            const newest = items.find((it) => !it.is_read && it.notification_id > maxSeenIdRef.current)
            maxSeenIdRef.current = maxId
            if (newest) {
              setToast(newest)
              if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
              toastTimerRef.current = setTimeout(() => setToast(null), 4500)
            }
          }
          setNotiData({ unread_count: res.unread_count ?? 0, items })
        })
        .catch(() => {})
    }

    pullNotifications()
    const timer = setInterval(pullNotifications, 5000)
    const onVisible = () => {
      if (!document.hidden) pullNotifications()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      cancelled = true
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
    }
  }, [account.account_id])

  useEffect(() => {
    function onDocMouseDown(e) {
      if (notiWrapRef.current && !notiWrapRef.current.contains(e.target)) {
        setNotiOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocMouseDown)
    return () => document.removeEventListener('mousedown', onDocMouseDown)
  }, [])

  function handleSelectNotification(item) {
    setNotiOpen(false)
    setToast(null)
    if (!item.is_read) {
      markNotificationsRead(item.notification_id)
        .then(() => getNotifications())
        .then((res) => setNotiData({ unread_count: res.unread_count ?? 0, items: res.items ?? [] }))
        .catch(() => {})
    }
    navigate(targetPathFor(item))
  }

  function handleMarkAllRead() {
    markNotificationsRead()
      .then(() => getNotifications())
      .then((res) => setNotiData({ unread_count: res.unread_count ?? 0, items: res.items ?? [] }))
      .catch(() => {})
  }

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
            <div className="noti-wrap" ref={notiWrapRef}>
              <button
                type="button"
                className={`btn btn-sm noti-bell ${notiData.unread_count > 0 ? 'has-unread' : ''}`}
                aria-label={`알림 ${notiData.unread_count}건`}
                aria-expanded={notiOpen}
                onClick={() => setNotiOpen((prev) => !prev)}
              >
                <span aria-hidden="true">🔔</span>
                {notiData.unread_count > 0 && (
                  <span className="noti-badge">{notiData.unread_count > 99 ? '99+' : notiData.unread_count}</span>
                )}
              </button>
              {notiOpen && (
                <div className="noti-dropdown" role="dialog" aria-label="주문 알림 목록">
                  <div className="noti-head">
                    <strong>알림</strong>
                    {notiData.unread_count > 0 && (
                      <button type="button" className="noti-read-all" onClick={handleMarkAllRead}>
                        모두 읽음
                      </button>
                    )}
                  </div>
                  {notiData.items.length === 0 ? (
                    <p className="noti-empty">새로운 알림이 없습니다.</p>
                  ) : (
                    <ul className="noti-list">
                      {notiData.items.map((item) => (
                        <li key={item.notification_id}>
                          <button
                            type="button"
                            className={`noti-item ${item.is_read ? 'is-read' : 'is-unread'}`}
                            onClick={() => handleSelectNotification(item)}
                          >
                            <span className="noti-msg">{item.message}</span>
                            <span className="noti-time">{formatNotiTime(item.created_at)}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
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
      {toast && (
        <div className="noti-toast" role="status" aria-live="polite">
          <button
            type="button"
            className="noti-toast-body"
            onClick={() => handleSelectNotification(toast)}
          >
            <span className="noti-toast-title">
              {toast.event_type?.startsWith('ITEM_REQUEST_') ? '🔔 품종 요청 알림' : '🔔 새 주문 알림'}
            </span>
            <span className="noti-toast-msg">{toast.message}</span>
          </button>
          <button
            type="button"
            className="noti-toast-close"
            aria-label="알림 닫기"
            onClick={() => setToast(null)}
          >
            ×
          </button>
        </div>
      )}
    </div>
  )
}

export default Layout
