import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { confirmPriceAlert, getAlerts, getDashboard } from '../../api/admin'
import { useAuth } from '../../auth/AuthContext'
import { CATEGORIES, fmt, keyOf, nameOf } from '../../utils/format'
import { ClientSalesChart, SalesChart } from './DashboardCharts'
import './DashboardPage.css'

const pct = (rate) => `${(rate * 100).toFixed(1)}%`
const PREVIEW_LIMIT = 5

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

const ALERT_VIEW = {
  expiry: (a) => ({
    label: `D-${a.days_left}`,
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
    text: `${nameOf(a)} · ${a.client_name} 계약가 ${fmt(a.unit_price)}원 / 최근 3일 ${fmt(a.recent3_price)}원 (${pct(a.margin_now)})`,
    to: `/admin/contracts?client=${a.client_id}`,
  }),
  contract: (a) => ({
    label: '계약 초안',
    badge: 'badge-blue',
    text: `${a.client_name} ${a.start_date}부터 계약 초안 확정 전`,
    to: `/admin/contracts?client=${a.client_id}`,
  }),
  forecast: (a) => ({
    label: '예측 불가',
    badge: 'badge-gray',
    text: `${a.client_name} 주문 기록 ${a.record_days}일 (28일부터 예측)`,
    to: '/admin/clients',
  }),
}

function DashboardPage() {
  const [data, setData] = useState(null)
  const [alerts, setAlerts] = useState(null)
  const [unit, setUnit] = useState('week')
  const [group, setGroup] = useState('category')
  const [openGroup, setOpenGroup] = useState(null) // 클릭해서 펼친 알림 유형 키
  const [loadError, setLoadError] = useState('')
  const [alertError, setAlertError] = useState('')
  const [confirmingKey, setConfirmingKey] = useState('')
  const { account } = useAuth()

  useEffect(() => {
    let ignore = false // 버튼을 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    setLoadError('')
    getDashboard({ unit, group })
      .then((d) => {
        if (!ignore) setData(d)
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [unit, group, account.base_date])

  useEffect(() => {
    let ignore = false
    getAlerts()
      .then((a) => {
        if (!ignore) setAlerts(a)
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [account.base_date])

  async function handleConfirmPrice(a) {
    const k = `${a.contract_id}-${a.item_code}-${a.kind_code}-${a.valid_from}`
    setAlertError('')
    setConfirmingKey(k)
    try {
      await confirmPriceAlert({
        contract_id: a.contract_id,
        item_code: a.item_code,
        kind_code: a.kind_code,
        valid_from: a.valid_from,
      })
      setAlerts((prev) =>
        prev.filter(
          (x) =>
            !(
              x.type === 'price' &&
              x.contract_id === a.contract_id &&
              x.item_code === a.item_code &&
              x.kind_code === a.kind_code &&
              x.valid_from === a.valid_from
            ),
        ),
      )
    } catch (e) {
      setAlertError(e.message)
    } finally {
      setConfirmingKey('')
    }
  }

  if (loadError && (!data || !alerts)) return <p role="alert" className="banner banner-red">대시보드를 불러오지 못했습니다: {loadError}</p>
  if (!data || !alerts) return <p>불러오는 중…</p>

  const s = data.summary
  const series =
    group === 'client'
      ? data.clients.map((c, i) => ({ key: c.client_id, name: c.name, color: `var(--chart-${i + 6}, var(--color-text-sub))` }))
      : CATEGORIES.slice(1).map((k, i) => ({ key: k, name: k, color: `var(--chart-${i + 1})` }))

  const cards = [
    { title: '어제 매출', value: `${fmt(s.yesterday_sales)}원`, sub: `출고 ${s.yesterday_ship_count}건`, to: '/admin/orders?status=출고' },
    { title: '이번 달 폐기 손실', value: `${fmt(s.month_discard_loss)}원`, sub: `로트 ${s.month_discard_lots}건`, to: '/admin/inventory?tab=discards' },
    { title: '출고 대기 주문', value: `${s.pending_orders}건`, sub: `재고 부족 ${s.short_orders}건`, to: '/admin/orders?status=접수' },
    { title: '소비기한 임박 로트', value: `${s.expiring_lots}건`, sub: '2일 이내', to: '/admin/inventory?filter=expiring' },
  ]

  const stockItems = alerts.filter((a) => a.type === 'stock').sort((a, b) => b.need_qty - a.need_qty)
  const expiryItems = alerts.filter((a) => a.type === 'expiry').sort((a, b) => a.days_left - b.days_left)
  const contractItems = [
    ...alerts.filter((a) => a.type === 'contract'),
    ...alerts.filter((a) => a.type === 'price').sort((a, b) => a.margin_now - b.margin_now),
  ]
  const forecastItems = alerts.filter((a) => a.type === 'forecast')

  const alertGroups = [
    { key: 'stock', label: '재고 부족', badge: 'badge-amber', items: stockItems },
    { key: 'expiry', label: '소비기한 임박', badge: 'badge-pink', items: expiryItems },
    { key: 'contract', label: '시세 이탈·계약 초안', badge: 'badge-red', items: contractItems },
    { key: 'forecast', label: '예측 불가', badge: 'badge-gray', items: forecastItems },
  ]

  const activeGroup = alertGroups.find((g) => g.key === openGroup)

  return (
    <div>
      <div className="cards">
        {cards.map((c) => (
          <Link key={c.title} to={c.to} className="card card-link">
            <h2>{c.title}</h2>
            <p className="card-value">{c.value}</p>
            <p className="notice">{c.sub}</p>
          </Link>
        ))}
      </div>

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

      <section className="alerts card">
        <div className="alerts-head">
          <h2>현황 알림 {alerts.length}건</h2>
          <Link className="btn btn-sm" to="/admin">
            홈에서 처리하기 →
          </Link>
        </div>

        <div className="alert-summary-grid">
          {alertGroups.map((g) => {
            const isOpen = openGroup === g.key
            return (
              <button
                key={g.key}
                type="button"
                className={`alert-chip ${isOpen ? 'is-open' : ''}`}
                aria-expanded={isOpen}
                onClick={() => setOpenGroup(isOpen ? null : g.key)}
              >
                <span className={`badge ${g.badge}`}>{g.label}</span>
                <strong>{g.items.length}건</strong>
              </button>
            )
          })}
        </div>

        {activeGroup && (
          <div className="alert-preview">
            {activeGroup.items.length === 0 ? (
              <p className="notice">{activeGroup.label} 알림이 없습니다.</p>
            ) : (
              <>
                {alertError && <p role="alert" className="banner banner-red">{alertError}</p>}
                <ul className="alert-list">
                  {activeGroup.items.slice(0, PREVIEW_LIMIT).map((a, i) => {
                    const v = ALERT_VIEW[a.type](a)
                    const priceKey = a.type === 'price' ? `${a.contract_id}-${a.item_code}-${a.kind_code}-${a.valid_from}` : ''
                    return (
                      <li key={i}>
                        <Link to={v.to}>
                          <span className={`badge ${v.badge}`}>{v.label}</span>
                          {v.text}
                        </Link>
                        {a.type === 'price' && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            disabled={confirmingKey === priceKey}
                            onClick={() => handleConfirmPrice(a)}
                          >
                            {confirmingKey === priceKey ? '확인 중…' : '확인'}
                          </button>
                        )}
                      </li>
                    )
                  })}
                </ul>
                {activeGroup.items.length > PREVIEW_LIMIT && (
                  <p className="notice">
                    외 {activeGroup.items.length - PREVIEW_LIMIT}건이 더 있습니다.{' '}
                    <Link className="link-btn" to="/admin">
                      홈에서 전체 보기
                    </Link>
                  </p>
                )}
              </>
            )}
          </div>
        )}
      </section>
    </div>
  )
}

export default DashboardPage
