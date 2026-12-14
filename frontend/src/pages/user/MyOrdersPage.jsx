import { Fragment, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { cancelOrder, downloadOrderPdf, downloadOrdersPdf, getOrder, getOrders } from '../../api/user'
import { useAuth } from '../../auth/AuthContext'
import { saveBlob, saveCsv } from '../../utils/download'
import { addDays, fmt, nameOf, ORDER_BADGE } from '../../utils/format'
import './MyOrdersPage.css'

const MAX_PDF = 50 // 한 PDF 로 받을 수 있는 주문 수 (API 48)
const LATE_DAYS = 2 // 접수 뒤 이만큼 지나도 출고 전이면 눈에 띄게
const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 86400000)

// 기간 빠른 선택: 기준일로 [시작, 끝] 을 만든다
const monthStart = (date) => `${date.slice(0, 8)}01`
const PERIODS = [
  ['최근 7일', (d) => [addDays(d, -6), d]],
  ['최근 30일', (d) => [addDays(d, -29), d]],
  ['이번 달', (d) => [monthStart(d), d]],
  ['지난달', (d) => [monthStart(addDays(monthStart(d), -1)), addDays(monthStart(d), -1)]],
  ['최근 3개월', (d) => [addDays(d, -89), d]],
]


const STATUSES = [
  ['', '전체'],
  ['접수', '접수'],
  ['출고', '출고'],
  ['취소', '취소'],
]

// SCR-03 내 주문 내역
function MyOrdersPage() {
  const navigate = useNavigate()
  const { state } = useLocation() // 주문하기에서 오면 { placed: 새 주문 }
  const { account } = useAuth()
  const [from, setFrom] = useState(() => addDays(account.base_date, -29))
  const [to, setTo] = useState(account.base_date)
  const [status, setStatus] = useState('')
  const [orders, setOrders] = useState(null)
  const [open, setOpen] = useState(null) // 펼친 주문 번호
  const [details, setDetails] = useState({}) // { 주문 번호: 상세 }
  const [version, setVersion] = useState(0) // 취소 뒤 올려서 다시 받는다
  const [pdfBusyId, setPdfBusyId] = useState('') // 'bulk' = 여러 건 받는 중
  const [picked, setPicked] = useState(() => new Set()) // 주문서를 모아 받을 주문 번호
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
      saveBlob(await downloadOrderPdf(orderId), `주문서_${orderId}.pdf`)
    } catch (e) {
      setError(e.message)
    } finally {
      setPdfBusyId('')
    }
  }

  // 지금 목록(기간·상태 필터 그대로)을 CSV 로
  function downloadCsv() {
    const rows = [
      ['주문번호', '주문일', '상태', '출고일', '품종 수', '금액(원)'],
      ...orders.map((o) => [o.order_id, o.order_date, o.status, o.shipped_date ?? '', o.line_count, o.total_amount]),
    ]
    saveCsv(rows, `주문내역_${from}_${to}${status ? `_${status}` : ''}.csv`)
  }

  // 고른 주문서를 한 PDF 로 (목록에 보이는 순서대로)
  async function handleBulkPdf() {
    const ids = printable.filter((o) => picked.has(o.order_id)).map((o) => o.order_id)
    setError('')
    setPdfBusyId('bulk')
    try {
      saveBlob(await downloadOrdersPdf(ids), `주문서_${ids.length}건_${ids.at(-1).slice(4, 12)}-${ids[0].slice(4, 12)}.pdf`)
    } catch (e) {
      setError(e.message)
    } finally {
      setPdfBusyId('')
    }
  }

  function pick(orderId, on) {
    setPicked((prev) => {
      const next = new Set(prev)
      if (on) next.add(orderId)
      else next.delete(orderId)
      return next
    })
  }

  // 수정 = 품목을 받아 둔 뒤 취소하고, 같은 품목을 담은 주문서로 간다 (주문 수정 API 가 없어 취소 후 새로 주문)
  async function handleEdit(orderId) {
    if (!window.confirm(`${orderId} 주문을 취소하고, 같은 품목을 담은 주문서를 엽니다. 고친 뒤 다시 주문하세요.`)) return
    setError('')
    try {
      const d = details[orderId] ?? (await getOrder(orderId))
      await cancelOrder(orderId)
      navigate('/user/order', { state: { fill: d.lines, editing: orderId } })
    } catch (e) {
      setError(`수정하지 못했습니다: ${e.message}`)
      setVersion((v) => v + 1) // 취소는 됐는데 이동 전에 실패했을 수 있어 목록을 다시 받는다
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
  const printable = (orders ?? []).filter((o) => o.status !== '취소') // 취소된 주문은 주문서가 없다
  const pickedCount = printable.filter((o) => picked.has(o.order_id)).length // 필터로 가려진 것은 세지 않는다
  const allPicked = printable.length > 0 && printable.slice(0, MAX_PDF).every((o) => picked.has(o.order_id))
  return (
    <div className="my-orders">
      {placed && (
        <p role="status" className="banner banner-blue">
          주문 {placed.order_id}을(를) 접수했습니다. {placed.lines.length}품종 · {fmt(placed.total_amount)}원. 출고 전까지 여기서 취소할 수 있습니다.
        </p>
      )}

      <div className="orders-periods" role="group" aria-label="기간 빠른 선택">
        {PERIODS.map(([label, range]) => {
          const [f, t] = range(account.base_date)
          const on = f === from && t === to
          return (
            <button
              key={label}
              type="button"
              className={on ? 'btn btn-sm btn-primary' : 'btn btn-sm'}
              aria-pressed={on}
              onClick={() => {
                setFrom(f)
                setTo(t)
              }}
            >
              {label}
            </button>
          )
        })}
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

      <div className="orders-bulk">
        {orders && (
          <span className="notice orders-sum">
            {orders.length}건 · {fmt(orders.filter((o) => o.status !== '취소').reduce((s, o) => s + o.total_amount, 0))}원 (취소 제외)
          </span>
        )}
        <span className="notice">
          {pickedCount ? `${pickedCount}건 선택` : '주문서를 모아 받으려면 왼쪽 칸을 고르세요'}
          {pickedCount > MAX_PDF && ` · 한 번에 ${MAX_PDF}건까지`}
        </span>
        <button type="button" className="btn btn-sm" disabled={!orders?.length} onClick={downloadCsv}>
          목록 CSV 받기
        </button>
        <button type="button" className="btn btn-sm" disabled={!pickedCount} onClick={() => setPicked(new Set())}>
          선택 해제
        </button>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={!pickedCount || pickedCount > MAX_PDF || pdfBusyId === 'bulk'}
          onClick={handleBulkPdf}
        >
          {pdfBusyId === 'bulk' ? '만드는 중…' : `선택한 주문서 한 PDF로 받기`}
        </button>
      </div>

      {!orders ? (
        <p>불러오는 중…</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th className="orders-check">
                  <input
                    type="checkbox"
                    aria-label={`보이는 주문 전체 선택 (최대 ${MAX_PDF}건)`}
                    title={`최대 ${MAX_PDF}건`}
                    checked={allPicked}
                    disabled={printable.length === 0}
                    onChange={(e) => setPicked(e.target.checked ? new Set(printable.slice(0, MAX_PDF).map((o) => o.order_id)) : new Set())}
                  />
                </th>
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
                      <td className="orders-check">
                        {o.status !== '취소' && (
                          <input
                            type="checkbox"
                            aria-label={`${o.order_id} 주문서 선택`}
                            checked={picked.has(o.order_id)}
                            onChange={(e) => pick(o.order_id, e.target.checked)}
                          />
                        )}
                      </td>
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
                        {o.status === '접수' && <WaitDays days={daysBetween(o.order_date, account.base_date)} />}
                      </td>
                      <td className="orders-actions">
                        {o.status !== '취소' && (
                          <button className="btn btn-sm" type="button" disabled={pdfBusyId === o.order_id} onClick={() => handlePdf(o.order_id)}>
                            {pdfBusyId === o.order_id ? '생성 중…' : 'PDF'}
                          </button>
                        )}
                        {o.status === '접수' && (
                          <>
                            <button className="btn btn-sm" type="button" onClick={() => handleEdit(o.order_id)}>
                              수정
                            </button>
                            <button className="btn btn-danger btn-sm" type="button" onClick={() => handleCancel(o.order_id)}>
                              취소
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="orders-detail">
                        <td colSpan="7">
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
                  <td colSpan="7">이 기간에 주문이 없습니다</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

// 접수 뒤 출고까지 기다린 날 수. 오래되면 경고색
function WaitDays({ days }) {
  if (days <= 0) return <span className="notice"> 오늘 접수</span>
  return <span className={days >= LATE_DAYS ? 'warn' : 'notice'}> {days}일째 출고 대기</span>
}

export default MyOrdersPage
