import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { getContract, getMyContract, getMyContracts, getOrder, getOrders } from '../../api/user'
import { useAuth } from '../../auth/AuthContext'
import FreshFlowPet from '../../components/mascot/FreshFlowPet'
import { changeText, previousOf, priceChanges } from '../../utils/contracts'
import { addDays, fmt, keyOf, nameOf, ORDER_BADGE } from '../../utils/format'
import './HomePage.css'

const RECENT = 5 // 최근 주문 몇 건 보일지
const MONTHS = 6 // 월별 그래프 개월 수
const ENDING_DAYS = 3 // 계약이 이만큼 남으면 끝나 간다고 알린다
const MOVERS = 3 // 지난 계약보다 많이 오른·내린 품종 몇 개씩
const tickStyle = { fill: 'var(--color-text-sub)', fontSize: 12 }
const won = (n) => (n >= 10000 ? `${fmt(Math.round(n / 10000))}만` : fmt(n))

// 기준일이 든 달부터 거슬러 MONTHS 개월: ['2026-07', …, '2026-12']
function lastMonths(baseDate) {
  const [y, m] = baseDate.split('-').map(Number)
  return Array.from({ length: MONTHS }, (_, i) => {
    const d = new Date(Date.UTC(y, m - 1 - (MONTHS - 1 - i), 1))
    return d.toISOString().slice(0, 7)
  })
}
const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 86400000)
const waitText = (days) => (days > 0 ? `${days}일째 출고 대기` : '오늘 접수')

// 홈에 필요한 것을 한 번에: 계약, 최근 6개월 주문(이번 달·월별), 출고 전 주문, 최근 30일 주문
async function loadHome(baseDate) {
  const months = lastMonths(baseDate)
  const [contract, half, pending, recent, contracts] = await Promise.all([
    getContract(),
    getOrders({ from: `${months[0]}-01`, to: baseDate }),
    getOrders({ status: '접수' }),
    getOrders({ from: addDays(baseDate, -29), to: baseDate }),
    getMyContracts(),
  ])
  // 지금 계약가를 바로 전 계약 끝 값과 비교 (전 계약이 없으면 비교 안 함)
  const prev = contract.contract_id ? previousOf(contracts, contract.contract_id) : null
  const prevDetail = prev ? await getMyContract(prev.contract_id) : null
  const compare = prevDetail?.items.length > 0 // 지난 계약에 줄이 없으면(옛 데이터) 비교하지 않는다
  const changes = compare ? priceChanges(contract.items, prevDetail) : new Map()
  const moved = contract.items.map((it) => ({ it, c: changes.get(keyOf(it)) })).filter(({ c }) => c?.before != null && c.diff !== 0)
  const byRate = (sign) => moved.filter(({ c }) => Math.sign(c.diff) === sign).sort((a, b) => sign * (b.c.rate - a.c.rate)).slice(0, MOVERS)
  const halfLive = half.filter((o) => o.status !== '취소')
  const live = halfLive.filter((o) => o.order_date.startsWith(baseDate.slice(0, 7)))
  const monthly = months.map((m) => ({
    month: `${Number(m.slice(5))}월`,
    amount: halfLive.filter((o) => o.order_date.startsWith(m)).reduce((sum, o) => sum + o.total_amount, 0),
  }))
  return {
    contract,
    monthAmount: live.reduce((sum, o) => sum + o.total_amount, 0),
    monthCount: live.length,
    pending,
    lastShipped: recent.find((o) => o.status === '출고') ?? null, // 목록은 최근 주문부터
    recent: recent.slice(0, RECENT),
    lastOrderId: recent.find((o) => o.status !== '취소')?.order_id ?? null,
    monthly,
    movers: compare ? { up: byRate(1), down: byRate(-1), prevStart: prev.start_date } : null,
  }
}

// user 홈: 계약·이번 달 요약·최근 주문·바로 가기
function HomePage() {
  const navigate = useNavigate()
  const { account } = useAuth()
  const [home, setHome] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let ignore = false
    loadHome(account.base_date)
      .then((h) => !ignore && setHome(h))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [account.base_date])

  // 마지막 주문의 품종·수량을 채운 채로 주문하기로
  async function reorder() {
    setBusy(true)
    try {
      const d = await getOrder(home.lastOrderId)
      navigate('/user/order', { state: { fill: d.lines } })
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  if (error && !home) return <p role="alert" className="banner banner-red">불러오지 못했습니다: {error}</p>
  if (!home) return <p>불러오는 중…</p>

  const { contract, pending, lastShipped } = home
  const daysLeft = contract.contract_id ? daysBetween(account.base_date, contract.end_date) : 0
  const oldest = pending.reduce((max, o) => Math.max(max, daysBetween(o.order_date, account.base_date)), 0) // 가장 오래 기다린 날 수
  const cards = [
    ['이번 달 주문', `${fmt(home.monthAmount)}원`, `${home.monthCount}건 (취소 제외)`],
    [
      '출고 전 주문',
      `${pending.length}건`,
      pending.length
        ? `${fmt(pending.reduce((s, o) => s + o.total_amount, 0))}원 · ${oldest > 0 ? `가장 오래된 주문 ${oldest}일째 대기` : '오늘 접수'}`
        : '모두 출고됨',
    ],
    ['최근 출고', lastShipped?.shipped_date ?? '-', lastShipped ? lastShipped.order_id : '최근 30일 출고 없음'],
  ]

  return (
    <div className="user-home">
      {error && (
        <p role="alert" className="banner banner-red">
          {error}
        </p>
      )}
      {contract.contract_id && daysLeft <= ENDING_DAYS && (
        <p className="banner banner-amber">
          이번 계약이 {daysLeft > 0 ? `${daysLeft}일 뒤` : '오늘'}({contract.end_date}) 끝납니다. 다음 계약가는 담당자가 확정하면 계약 내역에서 볼 수
          있습니다. <Link to="/user/contracts">계약 내역</Link>
        </p>
      )}
      <section className="home-hero">
        <div className="home-hero-lead">
          <div className="home-hero-mascot" aria-hidden="true">
            <FreshFlowPet size={134} />
          </div>
          <div>
            <p className="notice">{account.client_name}</p>
            <h2>{account.name} 님, 안녕하세요</h2>
            {contract.contract_id ? (
              <p>
                이번 계약 <strong>{contract.start_date} ~ {contract.end_date}</strong> · {daysLeft > 0 ? `${daysLeft}일 남음` : '오늘 마지막 날'} ·
                주문 가능 품종 {contract.items.length}개
              </p>
            ) : (
              <p className="warn">확정된 계약이 없어 지금은 주문할 수 없습니다. 담당자에게 문의해 주세요.</p>
            )}
            <p className="notice">17시 이후 주문은 다음 날 거래 확정·배송됩니다</p>
          </div>
        </div>
        <div className="home-actions">
          <Link className={`btn btn-primary${contract.contract_id ? '' : ' is-disabled'}`} to="/user/order" aria-disabled={!contract.contract_id}>
            주문하기
          </Link>
          <button type="button" className="btn" disabled={!home.lastOrderId || !contract.contract_id || busy} onClick={reorder}>
            지난 주문 그대로 주문
          </button>
        </div>
      </section>

      <div className="summary-cards">
        {cards.map(([title, value, sub]) => (
          <section key={title} className="summary-card">
            <h2>{title}</h2>
            <p className="summary-value">{value}</p>
            <p className="notice">{sub}</p>
          </section>
        ))}
      </div>

      {home.movers && (home.movers.up.length > 0 || home.movers.down.length > 0) && (
        <section className="home-movers">
          <div className="home-section-head">
            <h2>이번 계약 가격 변화</h2>
            <Link to="/user/contracts">계약 내역에서 전체 보기 →</Link>
          </div>
          <p className="notice">지난 계약({home.movers.prevStart} 시작) 끝 값과 비교</p>
          <div className="home-movers-cols">
            {[
              ['많이 오른 품종', home.movers.up, 'up'],
              ['많이 내린 품종', home.movers.down, 'down'],
            ].map(([title, rows, cls]) => (
              <div key={cls}>
                <h3>{title}</h3>
                {rows.length === 0 ? (
                  <p className="notice">없음</p>
                ) : (
                  <ul>
                    {rows.map(({ it, c }) => (
                      <li key={keyOf(it)}>
                        <span>{nameOf(it)}</span>
                        <span className={`home-move-${cls}`}>
                          {fmt(it.unit_price)}원 {changeText(c)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="home-chart">
        <div className="home-section-head">
          <h2>월별 주문 금액</h2>
          <span className="notice">최근 {MONTHS}개월 · 취소 제외 · 이번 달은 기준일까지</span>
        </div>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={home.monthly} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--color-border)" />
            <XAxis dataKey="month" tick={tickStyle} tickLine={false} axisLine={{ stroke: 'var(--color-border)' }} />
            <YAxis tickFormatter={won} tick={tickStyle} tickLine={false} axisLine={false} width={56} />
            <Tooltip formatter={(v) => [`${fmt(v)}원`, '주문 금액']} cursor={{ fill: 'var(--color-surface-sub)' }} />
            <Bar dataKey="amount" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={48} />
          </BarChart>
        </ResponsiveContainer>
      </section>

      <section>
        <div className="home-section-head">
          <h2>최근 주문</h2>
          <Link to="/user/orders">전체 보기 →</Link>
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>주문번호</th>
                <th>주문일</th>
                <th className="num">품종 수</th>
                <th className="num">금액(원)</th>
                <th>상태</th>
              </tr>
            </thead>
            <tbody>
              {home.recent.map((o) => (
                <tr key={o.order_id}>
                  <td>{o.order_id}</td>
                  <td>{o.order_date}</td>
                  <td className="num">{o.line_count}</td>
                  <td className="num">{fmt(o.total_amount)}</td>
                  <td>
                    <span className={`badge ${ORDER_BADGE[o.status]}`}>{o.status}</span>
                    {o.shipped_date && <span className="notice"> {o.shipped_date}</span>}
                    {o.status === '접수' && <span className="notice"> {waitText(daysBetween(o.order_date, account.base_date))}</span>}
                  </td>
                </tr>
              ))}
              {home.recent.length === 0 && (
                <tr>
                  <td colSpan="5">최근 30일 주문이 없습니다</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

export default HomePage
