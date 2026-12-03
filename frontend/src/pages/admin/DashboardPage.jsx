import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getAlerts, getDashboard } from '../../api/admin'
import { CATEGORIES, fmt, keyOf, nameOf } from '../../utils/format'
import { ClientSalesChart, SalesChart } from './DashboardCharts'
import './DashboardPage.css'

const pct = (rate) => `${(rate * 100).toFixed(1)}%`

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
  const [clientId, setClientId] = useState('') // 분류별일 때만 씀. '' = 거래처 전체

  useEffect(() => {
    let ignore = false // 버튼을 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    getDashboard({ unit, group, clientId: group === 'category' ? clientId : '' }).then((d) => {
      if (!ignore) setData(d)
    })
    return () => {
      ignore = true
    }
  }, [unit, group, clientId])

  useEffect(() => {
    getAlerts().then(setAlerts)
  }, [])

  if (!data || !alerts) return <p>불러오는 중…</p>

  const s = data.summary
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

      <section>
        <h2>알림 {alerts.length}개</h2>
        {alerts.length === 0 ? (
          <p className="notice">알림이 없습니다</p>
        ) : (
          <ul className="alert-list">
            {alerts.map((a, i) => {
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
            {group === 'category' && (
              <select className="input" aria-label="거래처" value={clientId} onChange={(e) => setClientId(e.target.value)}>
                <option value="">거래처 전체</option>
                {data.clients.map((c) => (
                  <option key={c.client_id} value={c.client_id}>
                    {c.name}
                  </option>
                ))}
              </select>
            )}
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