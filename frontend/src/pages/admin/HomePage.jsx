import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { confirmPriceAlert, getAlerts, getDashboard, getOrders } from '../../api/admin'
import { useAuth } from '../../auth/AuthContext'
import FreshFlowPet from '../../components/mascot/FreshFlowPet'
import { addDays, fmt, keyOf, nameOf } from '../../utils/format'
import './HomePage.css'

const pct = (rate) => `${(rate * 100).toFixed(1)}%`
const DEFAULT_SHOWN = 8

function HomePage() {
  const { account } = useAuth()
  const [dashboard, setDashboard] = useState(null)
  const [alerts, setAlerts] = useState(null)
  const [pendingOrders, setPendingOrders] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
  const [confirmingId, setConfirmingId] = useState('')
  const [tab, setTab] = useState('all')
  const [showAll, setShowAll] = useState(false)

  useEffect(() => {
    let ignore = false
    setLoadError('')
    const today = account.base_date
    Promise.all([
      getDashboard(),
      getAlerts(),
      getOrders({ from: addDays(today, -29), to: today, status: '접수' }),
    ])
      .then(([d, a, o]) => {
        if (ignore) return
        setDashboard(d)
        setAlerts(a)
        setPendingOrders(o)
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [account.base_date])

  async function handleConfirmPrice(item) {
    setActionError('')
    setConfirmingId(item.id)
    try {
      await confirmPriceAlert(item.confirmPayload)
      setAlerts((prev) =>
        prev.filter(
          (a) =>
            !(
              a.type === 'price' &&
              a.contract_id === item.confirmPayload.contract_id &&
              a.item_code === item.confirmPayload.item_code &&
              a.kind_code === item.confirmPayload.kind_code &&
              a.valid_from === item.confirmPayload.valid_from
            ),
        ),
      )
    } catch (e) {
      setActionError(e.message)
    } finally {
      setConfirmingId('')
    }
  }

  if (loadError && (!dashboard || !alerts || !pendingOrders)) {
    return <p role="alert" className="banner banner-red">홈 현황을 불러오지 못했습니다: {loadError}</p>
  }
  if (!dashboard || !alerts || !pendingOrders) return <p>불러오는 중…</p>

  const stockAlerts = alerts
    .filter((a) => a.type === 'stock')
    .sort((a, b) => b.need_qty - a.need_qty)
  const expiryAlerts = alerts
    .filter((a) => a.type === 'expiry')
    .sort((a, b) => a.days_left - b.days_left || b.current_qty - a.current_qty)
  const draftAlerts = alerts.filter((a) => a.type === 'contract')
  const priceAlerts = alerts
    .filter((a) => a.type === 'price')
    .sort((a, b) => a.margin_now - b.margin_now)
  const forecastAlerts = alerts.filter((a) => a.type === 'forecast')

  const sortedOrders = [...pendingOrders].sort(
    (a, b) => Number(a.short) - Number(b.short) || a.order_date.localeCompare(b.order_date),
  )

  const readyCount = pendingOrders.filter((o) => !o.short).length
  const shortCount = pendingOrders.filter((o) => o.short).length
  const totalNeedQty = stockAlerts.reduce((sum, a) => sum + a.need_qty, 0)
  const todayExpiryCount = expiryAlerts.filter((a) => a.days_left === 0).length
  const totalExpiryQty = expiryAlerts.reduce((sum, a) => sum + a.current_qty, 0)
  const contractCount = draftAlerts.length + priceAlerts.length

  const stockTodos = stockAlerts.map((a) => ({
    id: `stock-${keyOf(a)}`,
    group: 'stock',
    badge: '재고 부족',
    badgeClass: 'badge-amber',
    title: `${nameOf(a)} ${fmt(a.need_qty)}kg 부족`,
    detail: `현재 쓸 수 있는 재고 ${fmt(a.available_qty)}kg`,
    to: '/admin/forecast',
    cta: '발주 추천 →',
  }))

  const orderTodos = sortedOrders.map((o) => ({
    id: `order-${o.order_id}`,
    group: 'order',
    badge: o.short ? '출고 보류(재고 부족)' : '출고 가능',
    badgeClass: o.short ? 'badge-red' : 'badge-green',
    title: `${o.order_id} · ${o.client_name}`,
    detail: `${o.order_date} 주문 · ${o.line_count}종 · ${fmt(o.total_amount)}원`,
    to: `/admin/orders?status=접수&client=${o.client_id}`,
    cta: '주문 처리 →',
  }))

  const expiryTodos = expiryAlerts.map((a) => ({
    id: `expiry-${a.lot_id}`,
    group: 'expiry',
    badge: a.days_left === 0 ? '오늘 만료 (D-0)' : `소비기한 임박 (D-${a.days_left})`,
    badgeClass: 'badge-pink',
    title: `${nameOf(a)} ${fmt(a.current_qty)}kg`,
    detail: `${a.lot_id} · ${a.expire_date}까지`,
    to: `/admin/inventory?item=${keyOf(a)}`,
    cta: '재고 확인 →',
  }))

  const contractTodos = [
    ...draftAlerts.map((a) => ({
      id: `draft-${a.contract_id}`,
      group: 'contract',
      badge: '계약 초안',
      badgeClass: 'badge-blue',
      title: `${a.client_name} (${a.contract_id})`,
      detail: `${a.start_date} 시작 예정 · 확정 필요`,
      to: `/admin/contracts?client=${a.client_id}`,
      cta: '계약 열기 →',
    })),
    ...priceAlerts.map((a) => ({
      id: `price-${a.contract_id}-${keyOf(a)}`,
      group: 'contract',
      badge: '시세 이탈',
      badgeClass: 'badge-red',
      title: `${nameOf(a)} · ${a.client_name}`,
      detail: `계약가 ${fmt(a.unit_price)}원 / 최근 3일 평균 ${fmt(a.recent3_price)}원 (수익률 ${pct(a.margin_now)})`,
      to: `/admin/contracts?client=${a.client_id}`,
      cta: '계약 열기 →',
      confirmPayload: {
        contract_id: a.contract_id,
        item_code: a.item_code,
        kind_code: a.kind_code,
        valid_from: a.valid_from,
      },
    })),
  ]

  const allTodos = [...stockTodos, ...orderTodos, ...expiryTodos, ...contractTodos]

  const TABS = [
    ['all', '전체', allTodos.length],
    ['stock', '재고 부족', stockTodos.length],
    ['order', '출고 대기', orderTodos.length],
    ['expiry', '소비기한 임박', expiryTodos.length],
    ['contract', '계약·시세', contractTodos.length],
  ]

  const filteredTodos = tab === 'all' ? allTodos : allTodos.filter((t) => t.group === tab)
  const visibleTodos = showAll ? filteredTodos : filteredTodos.slice(0, DEFAULT_SHOWN)

  const summaryCards = [
    {
      title: '출고 대기 주문',
      value: `${pendingOrders.length}건`,
      sub: `출고 가능 ${readyCount}건 · 재고 부족 ${shortCount}건`,
      to: '/admin/orders?status=접수',
      tone: shortCount > 0 ? 'warn' : 'ok',
    },
    {
      title: '재고 부족 품종',
      value: `${stockAlerts.length}종`,
      sub: stockAlerts.length > 0 ? `총 ${fmt(totalNeedQty)}kg 부족` : '부족 품종 없음',
      to: '/admin/forecast',
      tone: stockAlerts.length > 0 ? 'warn' : 'ok',
    },
    {
      title: '소비기한 임박',
      value: `${expiryAlerts.length}건`,
      sub:
        expiryAlerts.length > 0
          ? `오늘 만료 ${todayExpiryCount}건 · 총 ${fmt(totalExpiryQty)}kg`
          : '2일 이내 임박 로트 없음',
      to: '/admin/inventory?filter=expiring',
      tone: todayExpiryCount > 0 ? 'danger' : expiryAlerts.length > 0 ? 'warn' : 'ok',
    },
    {
      title: '계약 확인 필요',
      value: `${contractCount}건`,
      sub: `초안 ${draftAlerts.length}건 · 시세 이탈 ${priceAlerts.length}건`,
      to: '/admin/contracts',
      tone: contractCount > 0 ? 'info' : 'ok',
    },
  ]

  return (
    <div className="home-page">
      <section className="admin-hero">
        <div className="admin-hero-lead">
          <div className="admin-hero-mascot" aria-hidden="true">
            <FreshFlowPet size={126} />
          </div>
          <div className="admin-hero-text">
            <h2>{account.name} 님, 오늘({account.base_date}) 운영 현황입니다</h2>
            <p className="notice">
              {allTodos.length === 0
                ? '지금 바로 처리할 급한 항목이 없습니다. 오늘 운영 상태가 안정적입니다.'
                : `지금 확인할 항목 ${allTodos.length}건 · 출고 대기 ${pendingOrders.length}건 · 재고 부족 ${stockAlerts.length}종 · 계약 확인 ${contractCount}건`}
            </p>
          </div>
        </div>
        <Link className="btn btn-sm" to="/admin/dashboard">
          매출 대시보드 보기 →
        </Link>
      </section>

      <div className="home-cards">
        {summaryCards.map((c) => (
          <Link key={c.title} to={c.to} className={`home-card home-card-${c.tone}`}>
            <h2>{c.title}</h2>
            <p className="home-card-value">{c.value}</p>
            <p className="notice">{c.sub}</p>
          </Link>
        ))}
      </div>

      <section className="home-section">
        <div className="home-section-head">
          <div>
            <h2>지금 처리할 일</h2>
            <p className="notice">오늘({account.base_date}) 기준 바로 확인이 필요한 항목을 우선순위로 정리했습니다.</p>
          </div>
          <Link className="btn btn-sm" to="/admin/dashboard">
            매출 대시보드 보기 →
          </Link>
        </div>

        <div className="home-tabs" role="tablist" aria-label="할 일 분류">
          {TABS.map(([key, label, count]) => (
            <button
              key={key}
              type="button"
              className={tab === key ? 'btn btn-primary' : 'btn'}
              aria-pressed={tab === key}
              onClick={() => {
                setTab(key)
                setShowAll(false)
              }}
            >
              {label} <span className="home-tab-count">{count}</span>
            </button>
          ))}
        </div>

        {actionError && <p role="alert" className="banner banner-red">{actionError}</p>}

        {filteredTodos.length === 0 ? (
          <p className="home-empty">현재 바로 처리해야 할 항목이 없습니다.</p>
        ) : (
          <ul className="todo-list">
            {visibleTodos.map((item) => (
              <li key={item.id} className="todo-item">
                <div className="todo-main">
                  <span className={`badge ${item.badgeClass}`}>{item.badge}</span>
                  <div className="todo-text">
                    <strong>{item.title}</strong>
                    <span className="notice">{item.detail}</span>
                  </div>
                </div>
                <div className="todo-actions">
                  {item.confirmPayload && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={confirmingId === item.id}
                      onClick={() => handleConfirmPrice(item)}
                    >
                      {confirmingId === item.id ? '확인 중…' : '확인 완료'}
                    </button>
                  )}
                  <Link className="btn btn-sm todo-cta" to={item.to}>
                    {item.cta}
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}

        {filteredTodos.length > DEFAULT_SHOWN && (
          <button type="button" className="btn btn-sm home-more" onClick={() => setShowAll((v) => !v)}>
            {showAll ? '접기' : `더 보기 (+${filteredTodos.length - DEFAULT_SHOWN}건)`}
          </button>
        )}
      </section>

      {forecastAlerts.length > 0 && (
        <details className="home-forecast-note">
          <summary>
            참고 안내: 예측 제외 거래처 {forecastAlerts.length}곳 (주문 기록 28일 미만)
          </summary>
          <ul>
            {forecastAlerts.map((a) => (
              <li key={a.client_id}>
                <span>
                  {a.client_name} · 주문 기록 {a.record_days}일 (28일부터 발주 예측에 포함)
                </span>
                <Link className="link-btn" to="/admin/clients">
                  거래처 보기
                </Link>
              </li>
            ))}
          </ul>
        </details>
      )}

      <nav className="home-shortcuts" aria-label="빠른 실행">
        <Link className="btn" to="/admin/inventory?tab=lots">낙찰 CSV 업로드</Link>
        <Link className="btn" to="/admin/orders?status=접수">접수 주문 관리</Link>
        <Link className="btn" to="/admin/forecast">내일 발주 추천</Link>
        <Link className="btn" to="/admin/contracts">가격 계약 관리</Link>
      </nav>
    </div>
  )
}

export default HomePage
