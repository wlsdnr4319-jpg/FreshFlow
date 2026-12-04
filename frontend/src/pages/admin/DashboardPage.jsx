import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getAlerts, getDashboard, getOrders } from '../../api/admin'
import { useAuth } from '../../auth/AuthContext'
import { addDays, CATEGORIES, fmt, keyOf, nameOf } from '../../utils/format'
import { ClientSalesChart, SalesChart } from './DashboardCharts'
import './DashboardPage.css'

const pct = (rate) => `${(rate * 100).toFixed(1)}%`
const PRICE_SHOWN = 5 // 시세 이탈은 수익률 낮은 순으로 이만큼만 먼저 보인다

// 기간 첫날: 주별이면 그 주 월요일, 월별이면 그 달 1일 (API 40 period 와 같은 규칙)
const periodOf = (date, unit) => (unit === 'month' ? `${date.slice(0, 8)}01` : addDays(date, -((new Date(date).getUTCDay() + 6) % 7)))

// 출고 주문 → 거래처별 sales 줄 [{ period, key: client_id, sales_amount }]
// shortcut: 백엔드가 group=client 를 아직 안 받아서(422) 화면에서 합친다. 백엔드가 되면 getDashboard 한 번으로 바꾼다
function clientSales(orders, unit) {
  const sum = new Map()
  for (const o of orders) {
    const id = `${periodOf(o.shipped_date, unit)}|${o.client_id}`
    sum.set(id, (sum.get(id) ?? 0) + o.total_amount)
  }
  return [...sum].map(([id, sales_amount]) => {
    const [period, key] = id.split('|')
    return { period, key, sales_amount }
  })
}

// 하나만 고르는 버튼 묶음 (분류별·거래처별, 주별·월별)
function Choice({ options, value, onChange }) {
  return options.map(([v, label]) => (
    <button
      key={v}
      type="button"
      className={v === value ? 'btn btn-primary' : 'btn'}
      aria-pressed={v === value}
      onClick={() => onChange(v)}
    >
      {label}
    </button>
  ))
}

// 알림 종류별 이름·문구·누르면 갈 화면 (화면설계서 SCR-04 2번)
const ALERT_VIEW = {
  expiry: (a) => ({
    label: '소비기한 임박',
    badge: 'badge-pink',
    text: `${nameOf(a)} ${a.lot_id} · ${a.expire_date}까지 · ${fmt(a.current_qty)}kg`,
    to: `/admin/inventory?item=${keyOf(a)}`,
  }),
  stock: (a) => ({
    label: '재고 부족',
    badge: 'badge-amber',
    text: `${nameOf(a)} ${fmt(a.need_qty)}kg 부족 (재고 ${fmt(a.available_qty)}kg)`,
    to: '/admin/forecast',
  }),
  price: (a) => ({
    label: '시세 이탈',
    badge: 'badge-red',
    text: `${nameOf(a)} · ${a.client_name} 계약가 ${fmt(a.unit_price)}원, 최근 3일 평균 ${fmt(a.recent3_price)}원 (지금 수익률 ${pct(a.margin_now)})`,
    to: '/admin/contracts',
  }),
  contract: (a) => ({
    label: '계약 초안',
    badge: 'badge-blue',
    text: `${a.client_name} ${a.start_date}부터 계약 초안이 확정 전입니다`,
    to: '/admin/contracts',
  }),
  forecast: (a) => ({
    label: '예측 불가',
    badge: 'badge-gray',
    text: `${a.client_name} 주문 기록 ${a.record_days}일 (28일부터 예측)`,
    to: '/admin/forecast',
  }),
}

function DashboardPage() {
  const [data, setData] = useState(null)
  const [alerts, setAlerts] = useState(null)
  const [unit, setUnit] = useState('week')
  const [group, setGroup] = useState('category')
  const [allPrice, setAllPrice] = useState(false) // 시세 이탈을 다 펼쳤나
  const { account } = useAuth()

  useEffect(() => {
    let ignore = false // 버튼을 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    // 거래처별은 같은 기간(기준일까지 30일, 백엔드 기본값)의 출고 주문으로 sales 를 바꿔 끼운다
    const to = account.base_date
    Promise.all([
      getDashboard({ unit, group: 'category' }),
      group === 'client' ? getOrders({ from: addDays(to, -29), to, status: '출고' }) : null,
    ]).then(([d, orders]) => {
      if (!ignore) setData(orders ? { ...d, sales: clientSales(orders, unit) } : d)
    })
    return () => {
      ignore = true
    }
  }, [unit, group, account.base_date])

  useEffect(() => {
    getAlerts().then(setAlerts)
  }, [])

  if (!data || !alerts) return <p>불러오는 중…</p>

  const s = data.summary
  // 시세 이탈은 많이 뜰 수 있어서 수익률 낮은(손해 큰) 순으로 몇 개만 먼저 보인다
  const prices = alerts.filter((a) => a.type === 'price').sort((a, b) => a.margin_now - b.margin_now)
  const others = alerts.filter((a) => a.type !== 'price')
  const shownAlerts = [...others, ...(allPrice ? prices : prices.slice(0, PRICE_SHOWN))]
  // 분류 색은 --chart-1~5, 거래처 색은 --chart-6~ (없는 번호면 회색)
  const series =
    group === 'client'
      ? data.clients.map((c, i) => ({ key: c.client_id, name: c.name, color: `var(--chart-${i + 6}, var(--color-text-sub))` }))
      : CATEGORIES.slice(1).map((k, i) => ({ key: k, name: k, color: `var(--chart-${i + 1})` }))
  const cards = [
    ['어제 매출', `${fmt(s.yesterday_sales)}원`, `출고 ${s.yesterday_ship_count}건`],
    ['이번 달 폐기 손실', `${fmt(s.month_discard_loss)}원`, `로트 ${s.month_discard_lots}건`],
    ['출고 대기 주문', `${s.pending_orders}건`, `재고 부족 ${s.short_orders}건`],
    ['소비기한 임박 로트', `${s.expiring_lots}건`, '2일 이내'],
  ]

  return (
    <div>

      <div className="cards">
        {cards.map(([title, value, sub]) => (
          <section key={title} className="card">
            <h2>{title}</h2>
            <p className="card-value">{value}</p>
            <p className="notice">{sub}</p>
          </section>
        ))}
      </div>

      <section className="alerts">
        <h2>알림 {alerts.length}개</h2>
        {alerts.length === 0 ? (
          <p className="notice">알림이 없습니다</p>
        ) : (
          <ul className="alert-list">
            {shownAlerts.map((a, i) => {
              const v = ALERT_VIEW[a.type](a)
              return (
                <li key={i}>
                  <Link to={v.to}>
                    <span className={`badge ${v.badge}`}>{v.label}</span>
                    {v.text}
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
        {prices.length > PRICE_SHOWN && (
          <button type="button" className="btn btn-sm alert-more" onClick={() => setAllPrice(!allPrice)}>
            {allPrice ? '시세 이탈 접기' : `시세 이탈 ${prices.length - PRICE_SHOWN}건 더 보기`}
          </button>
        )}
      </section>

      <nav className="shortcuts" aria-label="바로 가기">
        <Link className="btn" to="/admin/inventory?tab=lots">낙찰 내역 업로드</Link>
        <Link className="btn" to="/admin/orders">접수 주문 출고</Link>
        <Link className="btn" to="/admin/contracts">계약 초안 확인</Link>
        <Link className="btn" to="/admin/forecast">내일 구매량 보기</Link>
      </nav>
      <div className="charts">
        <section className="card">
          <div className="chart-head">
            <h2>판매 금액 흐름</h2>
            <Choice options={[['category', '분류별'], ['client', '거래처별']]} value={group} onChange={setGroup} />
            <Choice options={[['week', '주별'], ['month', '월별']]} value={unit} onChange={setUnit} />
          </div>
          <SalesChart sales={data.sales} series={series} />
        </section>
        <section className="card">
          <h2>거래처별 매출</h2>
          <ClientSalesChart clients={data.clients} />
        </section>
      </div>
    </div>
  )
}

export default DashboardPage