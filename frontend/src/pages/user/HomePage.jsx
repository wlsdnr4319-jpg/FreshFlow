import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { getContract, getOrder, getOrders } from '../../api/user'
import { useAuth } from '../../auth/AuthContext'
import { addDays, fmt, ORDER_BADGE } from '../../utils/format'
import './HomePage.css'

const RECENT = 5 // 최근 주문 몇 건 보일지
const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 86400000)

// 홈에 필요한 것을 한 번에: 계약, 이번 달 주문, 출고 전 주문, 최근 30일 주문
async function loadHome(baseDate) {
  const [contract, month, pending, recent] = await Promise.all([
    getContract(),
    getOrders({ from: `${baseDate.slice(0, 8)}01`, to: baseDate }),
    getOrders({ status: '접수' }),
    getOrders({ from: addDays(baseDate, -29), to: baseDate }),
  ])
  const live = month.filter((o) => o.status !== '취소')
  return {
    contract,
    monthAmount: live.reduce((sum, o) => sum + o.total_amount, 0),
    monthCount: live.length,
    pending,
    lastShipped: recent.find((o) => o.status === '출고') ?? null, // 목록은 최근 주문부터
    recent: recent.slice(0, RECENT),
    lastOrderId: recent.find((o) => o.status !== '취소')?.order_id ?? null,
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
  const cards = [
    ['이번 달 주문', `${fmt(home.monthAmount)}원`, `${home.monthCount}건 (취소 제외)`],
    ['출고 전 주문', `${pending.length}건`, pending.length ? `${fmt(pending.reduce((s, o) => s + o.total_amount, 0))}원 · 출고 전까지 취소 가능` : '모두 출고됨'],
    ['최근 출고', lastShipped?.shipped_date ?? '-', lastShipped ? lastShipped.order_id : '최근 30일 출고 없음'],
  ]

  return (
    <div className="user-home">
      {error && (
        <p role="alert" className="banner banner-red">
          {error}
        </p>
      )}
      <section className="home-hero">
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
