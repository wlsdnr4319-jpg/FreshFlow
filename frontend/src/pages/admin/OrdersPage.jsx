import { Fragment, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { cancelOrder, getOrder, getOrders, shipOrder } from '../../api/admin'
import { useAuth } from '../../auth/AuthContext'
import { addDays, fmt, matchesKorean, nameOf, ORDER_BADGE } from '../../utils/format'
import './OrdersPage.css'

const STATUSES = ['접수', '출고', '취소', '전체']

function OrdersPage() {
  const { account } = useAuth()
  const [params] = useSearchParams()
  const [from, setFrom] = useState(() => addDays(account.base_date, -29)) // 기준 날짜 앞 30일
  const [to, setTo] = useState(account.base_date)
  const [clientId, setClientId] = useState(() => params.get('client') ?? '') // '' = 거래처 전체
  const [q, setQ] = useState('')
  const [shortFilter, setShortFilter] = useState('all') // 'all' | 'ready' | 'short'
  const [status, setStatus] = useState(() => {
    const initial = params.get('status')
    return STATUSES.includes(initial) ? initial : '접수'
  })
  const [list, setList] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [selectedId, setSelectedId] = useState(null) // 누른 주문 번호
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const [message, setMessage] = useState(null) // { ok: boolean, text: string }
  const [version, setVersion] = useState(0) // 출고·취소 뒤 올려서 목록·상세를 다시 받는다

  useEffect(() => {
    setFrom(addDays(account.base_date, -29))
    setTo(account.base_date)
  }, [account.base_date])

  useEffect(() => {
    let ignore = false // 기간을 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    setLoadError('')
    getOrders({ from, to })
      .then((d) => {
        if (!ignore) setList(d)
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [from, to, version])

  useEffect(() => {
    if (!selectedId) return
    let ignore = false
    setDetailLoading(true)
    setDetailError('')
    getOrder(selectedId)
      .then((d) => {
        if (ignore) return
        setDetail(d)
        setDetailLoading(false)
      })
      .catch((e) => {
        if (ignore) return
        setDetailError(e.message)
        setDetailLoading(false)
      })
    return () => {
      ignore = true
    }
  }, [selectedId, version])

  // 출고·취소 공통: 결과 문구를 띄우고 목록·상세를 다시 받는다
  async function act(action, orderId, doneText) {
    try {
      await action(orderId)
      setMessage({ ok: true, text: `${orderId} ${doneText}` })
    } catch (e) {
      setMessage({ ok: false, text: e.message })
    }
    setVersion((v) => v + 1)
  }

  function cancel(orderId) {
    if (window.confirm(`${orderId} 주문을 취소할까요? 되돌릴 수 없습니다`)) act(cancelOrder, orderId, '취소했습니다')
  }

  if (loadError && !list) return <p role="alert" className="banner banner-red">주문 목록을 불러오지 못했습니다: {loadError}</p>
  if (!list) return <p>불러오는 중…</p>

  // 거래처 고르기 목록은 받은 주문에서 뽑는다
  const clients = [...new Map(list.map((o) => [o.client_id, o.client_name]))]
  const hasSelectedClient = !clientId || clients.some(([id]) => id === clientId)
  const mine = list.filter((o) => !clientId || o.client_id === clientId)
  const pendingAll = mine.filter((o) => o.status === '접수')
  const readyPending = pendingAll.filter((o) => !o.short)
  const shortPending = pendingAll.filter((o) => o.short)
  const shippedAll = mine.filter((o) => o.status === '출고')
  const shippedAmt = shippedAll.reduce((sum, o) => sum + o.total_amount, 0)
  const totalAmt = mine.reduce((sum, o) => sum + o.total_amount, 0)

  const summaryCards = [
    { key: 'all', targetStatus: '전체', label: '기간 내 전체 주문', value: `${mine.length}건`, sub: `${fmt(totalAmt)}원`, tone: 'all' },
    { key: 'ready', targetStatus: '접수', label: '출고 가능 (접수)', value: `${readyPending.length}건`, sub: '재고 충분 · 즉시 출고', tone: readyPending.length > 0 ? 'ok' : 'all' },
    { key: 'short', targetStatus: '접수', label: '재고 부족 보류', value: `${shortPending.length}건`, sub: shortPending.length > 0 ? '입고 필요' : '부족 없음', tone: shortPending.length > 0 ? 'warn' : 'ok' },
    { key: 'shipped', targetStatus: '출고', label: '출고 완료', value: `${shippedAll.length}건`, sub: `${fmt(shippedAmt)}원`, tone: 'all' },
  ]

  const countOf = (s) => (s === '전체' ? mine.length : mine.filter((o) => o.status === s).length)
  const query = q.trim()
  const shown = mine.filter((o) => {
    if (status !== '전체' && o.status !== status) return false
    if (status === '접수' && shortFilter === 'ready' && o.short) return false
    if (status === '접수' && shortFilter === 'short' && !o.short) return false
    if (!query) return true
    return matchesKorean(`${o.order_id} ${o.client_name}`, query)
  })

  function setPeriodDays(days) {
    setTo(account.base_date)
    setFrom(addDays(account.base_date, -(days - 1)))
  }

  return (
    <div>
      {loadError && <p role="alert" className="banner banner-red">{loadError}</p>}

      <div className="orders-summary">
        {summaryCards.map((c) => {
          const isActive =
            (c.key === 'all' && status === '전체') ||
            (c.key === 'shipped' && status === '출고') ||
            (c.key === 'ready' && status === '접수' && shortFilter === 'ready') ||
            (c.key === 'short' && status === '접수' && shortFilter === 'short')
          return (
            <button
              key={c.key}
              type="button"
              className={`orders-summary-card orders-tone-${c.tone} ${isActive ? 'is-active' : ''}`}
              aria-pressed={isActive}
              onClick={() => {
                setStatus(c.targetStatus)
                setShortFilter(c.key === 'ready' || c.key === 'short' ? (isActive ? 'all' : c.key) : 'all')
              }}
            >
              <span className="orders-summary-label">{c.label}</span>
              <strong className="orders-summary-value">{c.value}</strong>
              <span className="notice">{c.sub}</span>
            </button>
          )
        })}
      </div>

      <div className="admin-order-filters">
        <div className="order-date-group">
          <span className="order-date-label">기간</span>
          <input className="input" type="date" aria-label="기간 시작" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />
          <span>~</span>
          <input className="input" type="date" aria-label="기간 끝" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
          {[7, 30, 90].map((d) => (
            <button key={d} type="button" className="btn btn-sm" onClick={() => setPeriodDays(d)}>
              {d}일
            </button>
          ))}
        </div>
        <select className="input" aria-label="거래처" value={clientId} onChange={(e) => setClientId(e.target.value)}>
          <option value="">거래처 전체</option>
          {!hasSelectedClient && (
            <option value={clientId}>{clientId} (기간 내 주문 없음)</option>
          )}
          {clients.map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
        {STATUSES.map((s) => (
          <button
            key={s}
            type="button"
            className={s === status ? 'btn btn-primary' : 'btn'}
            aria-pressed={s === status}
            onClick={() => {
              setStatus(s)
              if (s !== '접수') setShortFilter('all')
            }}
          >
            {s} {countOf(s)}
          </button>
        ))}
        <input
          className="input order-search"
          type="search"
          placeholder="주문번호·거래처 검색 (초성 가능)"
          aria-label="주문 검색"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>

      <p className="notice">
        나눠 출고하지 않습니다. 한 줄이라도 재고가 모자라면 출고할 수 없고, 경매에서 사서 입고 등록하면 그날 바로 출고할 수 있습니다. 주문번호를 누르면 아래에 상세가 펼쳐집니다.
      </p>

      {message && (
        <div role={message.ok ? 'status' : 'alert'} className={`banner orders-msg ${message.ok ? 'banner-blue' : 'banner-red'}`}>
          <span>{message.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setMessage(null)}>
            닫기
          </button>
        </div>
      )}

      <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th>주문번호</th>
            <th>주문일</th>
            <th>거래처</th>
            <th className="num">품종 수</th>
            <th className="num">총금액</th>
            <th>상태</th>
            <th>처리</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((o) => {
            const isSelected = o.order_id === selectedId
            const activeDetail = isSelected && detail?.order_id === o.order_id ? detail : null
            const showStock = activeDetail?.status === '접수' // 재고·로트 미리보기는 출고 전 주문에만 의미가 있다
            return (
              <Fragment key={o.order_id}>
                <tr className={isSelected ? 'is-selected' : ''}>
                  <td>
                    <button
                      type="button"
                      className="link-btn"
                      aria-expanded={isSelected}
                      onClick={() => setSelectedId(isSelected ? null : o.order_id)}
                    >
                      {o.order_id}
                    </button>
                  </td>
                  <td>{o.order_date}</td>
                  <td>{o.client_name}</td>
                  <td className="num">{o.line_count}종</td>
                  <td className="num">{fmt(o.total_amount)}원</td>
                  <td>
                    <span className={`badge ${ORDER_BADGE[o.status]}`}>{o.status}</span>
                    {o.short && <span className="badge badge-red">재고 부족</span>}
                    {o.shipped_date && <span className="notice"> {o.shipped_date}</span>}
                  </td>
                  <td>
                    {o.status === '접수' && (
                      <div className="order-actions">
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={o.short}
                          onClick={() => act(shipOrder, o.order_id, '출고했습니다')}
                        >
                          출고
                        </button>
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => cancel(o.order_id)}>
                          취소
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
                {isSelected && (
                  <tr className="order-inline-row">
                    <td colSpan="7">
                      {detailError ? (
                        <p role="alert" className="banner banner-red">주문 상세를 불러오지 못했습니다: {detailError}</p>
                      ) : detailLoading || !activeDetail ? (
                        <p className="notice">주문 상세를 불러오는 중…</p>
                      ) : (
                        <>
                          <div className="order-inline-head">
                            <strong>
                              {activeDetail.order_id} · {activeDetail.client_name} · {activeDetail.status} · 총 {fmt(activeDetail.total_amount)}원
                            </strong>
                            <button type="button" className="btn btn-sm" onClick={() => setSelectedId(null)}>
                              접기
                            </button>
                          </div>
                          <table className="table">
                            <thead>
                              <tr>
                                <th>품종</th>
                                <th className="num">수량</th>
                                <th className="num">계약가(원/kg)</th>
                                <th className="num">금액</th>
                                {showStock && (
                                  <>
                                    <th className="num">재고</th>
                                    <th className="num">모자란 양</th>
                                    <th>출고하면 줄일 로트 (소비기한 빠른 순)</th>
                                  </>
                                )}
                              </tr>
                            </thead>
                            <tbody>
                              {activeDetail.lines.map((l) => (
                                <tr key={l.line_no}>
                                  <td>{nameOf(l)}</td>
                                  <td className="num">{fmt(l.qty)}kg</td>
                                  <td className="num">{fmt(l.unit_price)}</td>
                                  <td className="num">{fmt(l.amount)}원</td>
                                  {showStock && (
                                    <>
                                      <td className="num">{fmt(l.stock_qty)}kg</td>
                                      <td className="num">{l.short ? <span className="warn">{fmt(l.short_qty)}kg</span> : '-'}</td>
                                      <td>
                                        {l.picks.length === 0
                                          ? '없음'
                                          : l.picks.map((p) => (
                                              // 입고일은 따로 안 와서 입고 번호(LOT-YYYYMMDD-…)에서 MM-DD 를 읽는다
                                              <div key={p.lot_id} title={p.lot_id}>
                                                {p.lot_id.slice(8, 10)}-{p.lot_id.slice(10, 12)} 입고 {fmt(p.qty)}kg (~{p.expire_date.slice(5)})
                                              </div>
                                            ))}
                                      </td>
                                    </>
                                  )}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
          {shown.length === 0 && (
            <tr>
              <td colSpan="7">주문이 없습니다</td>
            </tr>
          )}
        </tbody>
      </table>
      </div>
    </div>
  )
}

export default OrdersPage
