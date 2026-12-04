import { useEffect, useState } from 'react'
import { cancelOrder, downloadOrderPdf, getOrders } from '../../api/user'
import './MyOrdersPage.css'
import { fmt, ORDER_BADGE } from '../../utils/format'

const STATUSES = ['접수', '출고', '취소']


function MyOrdersPage() {
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [status, setStatus] = useState('')
  const [orders, setOrders] = useState(null)
  const [pdfBusyId, setPdfBusyId] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let ignore = false // 필터를 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    setError('')
    getOrders({ from, to, status })
      .then((data) => {
        if (!ignore) setOrders(data)
      })
      .catch((e) => {
        if (!ignore) setError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [from, to, status])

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
      const res = await cancelOrder(orderId)
      setOrders(orders.map((o) => (o.order_id === orderId ? { ...o, status: res.status } : o)))
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <div>

      <div className="orders-filters">
        <label>
          시작일 <input className="input" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label>
          종료일 <input className="input" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
        <label>
          상태{' '}
          <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">전체</option>
            {STATUSES.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      </div>

      {error && <p role="alert" className="orders-error">{error}</p>}

      {!orders ? (
        <p>불러오는 중…</p>
      ) : (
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
            {orders.map((o) => (
              <tr key={o.order_id}>
                <td>{o.order_id}</td>
                <td>{o.order_date}</td>
                <td className="num">{o.line_count}</td>
                <td className="num">{fmt(o.total_amount)}</td>
                <td>
                  <span className={`badge ${ORDER_BADGE[o.status]}`}>{o.status}</span>
                  {o.shipped_date && <span className="notice"> {o.shipped_date}</span>}
                </td>
                <td className="orders-actions">
                  {o.status !== '취소' && (
                    <button
                      className="btn btn-sm"
                      type="button"
                      disabled={pdfBusyId === o.order_id}
                      onClick={() => handlePdf(o.order_id)}
                    >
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
            ))}
            {orders.length === 0 && (
              <tr>
                <td colSpan="6">주문이 없습니다</td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </div>
  )
}

export default MyOrdersPage