import { Fragment, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { cancelOrder, downloadOrderPdf, getOrder, getOrders } from '../../api/user'
import { useAuth } from '../../auth/AuthContext'
import { addDays, fmt, nameOf, ORDER_BADGE } from '../../utils/format'
import './MyOrdersPage.css'

const STATUSES = [
  ['', '전체'],
  ['접수', '접수'],
  ['출고', '출고'],
  ['취소', '취소'],
]

// 위 요약 카드: 이번 달(1일~기준일) 주문 금액·출고 전 주문·최근 출고
async function loadSummary(baseDate) {
  const [month, pending] = await Promise.all([
    getOrders({ from: `${baseDate.slice(0, 8)}01`, to: baseDate }),
    getOrders({ status: '접수' }),
  ])
  const live = month.filter((o) => o.status !== '취소')
  return {
    monthAmount: live.reduce((sum, o) => sum + o.total_amount, 0),
    monthCount: live.length,
    pendingCount: pending.length,
    pendingAmount: pending.reduce((sum, o) => sum + o.total_amount, 0),
    lastShipped: month.find((o) => o.status === '출고') ?? null, // 목록은 최근 주문부터
  }
}

// SCR-03 내 주문 내역
function MyOrdersPage() {
  const navigate = useNavigate()
  const { state } = useLocation() // 주문하기에서 오면 { placed: 새 주문 }
  const { account } = useAuth()
  const [from, setFrom] = useState(() => addDays(account.base_date, -29))
  const [to, setTo] = useState(account.base_date)
  const [status, setStatus] = useState('')
  const [orders, setOrders] = useState(null)
  const [summary, setSummary] = useState(null)
  const [open, setOpen] = useState(null) // 펼친 주문 번호
  const [details, setDetails] = useState({}) // { 주문 번호: 상세 }
  const [version, setVersion] = useState(0) // 취소 뒤 올려서 다시 받는다
  const [pdfBusyId, setPdfBusyId] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let ignore = false // 필터를 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    getOrders({ from, to, status })
      .then((data) => !ignore && setOrders(data))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [from, to, status, version])

  useEffect(() => {
    let ignore = false
    loadSummary(account.base_date)
      .then((s) => !ignore && setSummary(s))
      .catch(() => {}) // 요약은 보조 정보. 실패하면 카드만 비워 둔다
    return () => {
      ignore = true
    }
  }, [account.base_date, version])

  async function toggle(orderId) {
    if (open === orderId) return setOpen(null)
    setOpen(orderId)
    if (details[orderId]) return
    try {
      const d = await getOrder(orderId)
      setDetails((prev) => ({ ...prev, [orderId]: d }))
    } catch (e) {
      setError(e.message)
    }
  }

  async function handlePdf(orderId) {
    setError('')
    setPdfBusyId(orderId)
    try {
      const blob = await downloadOrderPdf(orderId)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `주문서_${orderId}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (e) {
      setError(e.message)
    } finally {
      setPdfBusyId('')
    }
  }

  async function handleCancel(orderId) {
    if (!window.confirm(`${orderId} 주문을 취소할까요?`)) return
    setError('')
    try {
      await cancelOrder(orderId)
      setDetails((prev) => ({ ...prev, [orderId]: undefined }))
      setVersion((v) => v + 1)
    } catch (e) {
      setError(e.message)
    }
  }

  const placed = state?.placed
  const cards = summary && [
    ['이번 달 주문', `${fmt(summary.monthAmount)}원`, `${summary.monthCount}건 (취소 제외)`],
    ['출고 전 주문', `${summary.pendingCount}건`, summary.pendingCount ? `${fmt(summary.pendingAmount)}원 · 아직 취소할 수 있음` : '모두 출고됨'],
    ['최근 출고', summary.lastShipped?.shipped_date ?? '-', summary.lastShipped ? `${summary.lastShipped.order_id}` : '이번 달 출고 없음'],
  ]

  return (
    <div className="my-orders">
      {placed && (
        <p role="status" className="banner banner-blue">
          주문 {placed.order_id}을(를) 접수했습니다. {placed.lines.length}품종 · {fmt(placed.total_amount)}원. 출고 전까지 여기서 취소할 수 있습니다.
        </p>
      )}

      <div className="summary-cards">
        {(cards ?? []).map(([title, value, sub]) => (
          <section key={title} className="summary-card">
            <h2>{title}</h2>
            <p className="summary-value">{value}</p>
            <p className="notice">{sub}</p>
          </section>
        ))}
      </div>

      <div className="orders-filters">
        <label>
          시작일 <input className="input" type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label>
          종료일 <input className="input" type="date" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
        </label>
        <div className="orders-status" role="group" aria-label="상태">
          {STATUSES.map(([v, label]) => (
            <button key={label} type="button" className={v === status ? 'btn btn-primary' : 'btn'} aria-pressed={v === status} onClick={() => setStatus(v)}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <p role="alert" className="banner banner-red">
          {error}
        </p>
      )}

      {!orders ? (
        <p>불러오는 중…</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>주문번호</th>
                <th>주문일</th>
                <th className="num">품종 수</th>
                <th className="num">금액(원)</th>
                <th>상태</th>
                <th>관리</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => {
                const d = details[o.order_id]
                const isOpen = open === o.order_id
                return (
                  <Fragment key={o.order_id}>
                    <tr className={isOpen ? 'orders-open' : undefined}>
                      <td>
                        <button type="button" className="link-btn" aria-expanded={isOpen} onClick={() => toggle(o.order_id)}>
                          {isOpen ? '▾' : '▸'} {o.order_id}
                        </button>
                      </td>
                      <td>{o.order_date}</td>
                      <td className="num">{o.line_count}</td>
                      <td className="num">{fmt(o.total_amount)}</td>
                      <td>
                        <span className={`badge ${ORDER_BADGE[o.status]}`}>{o.status}</span>
                        {o.shipped_date && <span className="notice"> {o.shipped_date}</span>}
                      </td>
                      <td className="orders-actions">
                        {o.status !== '취소' && (
                          <button className="btn btn-sm" type="button" disabled={pdfBusyId === o.order_id} onClick={() => handlePdf(o.order_id)}>
                            {pdfBusyId === o.order_id ? '생성 중…' : 'PDF'}
                          </button>
                        )}
                        {o.status === '접수' && (
                          <button className="btn btn-danger btn-sm" type="button" onClick={() => handleCancel(o.order_id)}>
                            취소
                          </button>
                        )}
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="orders-detail">
                        <td colSpan="6">
                          {!d ? (
                            <p className="notice">불러오는 중…</p>
                          ) : (
                            <>
                              <table className="table">
                                <thead>
                                  <tr>
                                    <th>품종</th>
                                    <th className="num">수량</th>
                                    <th className="num">계약가</th>
                                    <th className="num">금액</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {d.lines.map((l) => (
                                    <tr key={l.line_no}>
                                      <td>{nameOf(l)}</td>
                                      <td className="num">{fmt(l.qty)}kg</td>
                                      <td className="num">{fmt(l.unit_price)}</td>
                                      <td className="num">{fmt(l.amount)}원</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                              <button type="button" className="btn btn-sm" onClick={() => navigate('/user/order', { state: { fill: d.lines } })}>
                                이 주문 다시 담기
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
              {orders.length === 0 && (
                <tr>
                  <td colSpan="6">이 기간에 주문이 없습니다</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default MyOrdersPage
