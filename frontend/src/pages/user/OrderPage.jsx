import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { createOrder, getContract, getOrder, getOrders } from '../../api/user'
import { useAuth } from '../../auth/AuthContext'
import { addDays, CATEGORIES, fmt, keyOf, matchesKorean, nameOf } from '../../utils/format'
import './OrderPage.css'

const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 86400000)
const BIG_QTY = 3 // 평소(최근 4주 평균)의 이 배수 이상이면 오타인지 묻는다
const draftKey = (accountId, contractId) => `order-draft:${accountId}:${contractId}`

// 최근 4주 주문 → { favorites: Map(품종 키 → 주문 횟수), usual: Map(품종 키 → 평균 kg), last: 가장 최근 주문, today: 오늘 접수한 주문 }
// shortcut: 목록 API 에 줄이 없어 주문마다 상세를 부른다 (4주 ≈ 30건). 느려지면 백엔드에 '자주 주문 품종' API 요청
async function loadHistory(baseDate) {
  const orders = (await getOrders({ from: addDays(baseDate, -27), to: baseDate })).filter((o) => o.status !== '취소')
  const details = await Promise.all(orders.map((o) => getOrder(o.order_id)))
  const favorites = new Map()
  const sum = new Map()
  for (const d of details)
    for (const l of d.lines) {
      favorites.set(keyOf(l), (favorites.get(keyOf(l)) ?? 0) + 1)
      sum.set(keyOf(l), (sum.get(keyOf(l)) ?? 0) + l.qty)
    }
  const usual = new Map([...sum].map(([k, total]) => [k, Math.round(total / favorites.get(k))]))
  const today = orders.filter((o) => o.order_date === baseDate && o.status === '접수')
  return { favorites, usual, last: details[0] ?? null, today } // 목록은 최근 주문부터 온다
}

// SCR-02 주문하기: 자주 주문하는 품종(접어 둠)·품종 목록, 오른쪽 주문서 목록, 주문 전 확인 창
function OrderPage() {
  const navigate = useNavigate()
  const { state } = useLocation() // 내 주문에서 '다시 주문'하면 { fill: 주문 줄 }
  const { account } = useAuth()
  const [contract, setContract] = useState(null)
  const [history, setHistory] = useState({ favorites: new Map(), usual: new Map(), last: null, today: [] })
  const [category, setCategory] = useState('전체')
  const [q, setQ] = useState('')
  const [qty, setQty] = useState({}) // { '151-00': '120' } 입력한 글자 그대로
  const [notice, setNotice] = useState('') // 다시 담기 결과 안내
  const [submitting, setSubmitting] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const dialog = useRef(null)

  useEffect(() => {
    let ignore = false
    getContract()
      .then((c) => {
        if (ignore) return
        setContract(c)
        if (state?.fill) fill(c, state.fill)
        else restoreDraft(c)
      })
      .catch((e) => !ignore && setLoadError(e.message))
    loadHistory(account.base_date)
      .then((h) => !ignore && setHistory(h))
      .catch(() => {}) // 기록은 보조 정보라 실패해도 주문은 된다
    return () => {
      ignore = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- 들어올 때 한 번만 (state 는 이동할 때 정해짐)
  }, [account.base_date])

  // 작성 중이던 주문서를 저장해 둔다 (다른 메뉴에 갔다 와도 남게). 주문하면 지운다
  useEffect(() => {
    if (!contract?.contract_id) return
    const key = draftKey(account.account_id, contract.contract_id)
    const filled = Object.fromEntries(Object.entries(qty).filter(([, v]) => v !== ''))
    if (Object.keys(filled).length) sessionStorage.setItem(key, JSON.stringify(filled))
    else sessionStorage.removeItem(key)
  }, [qty, contract, account.account_id])

  // 저장해 둔 주문서를 되살린다. 그사이 계약에서 빠진 품종은 버린다
  function restoreDraft(c) {
    if (!c.contract_id) return
    const saved = JSON.parse(sessionStorage.getItem(draftKey(account.account_id, c.contract_id)) ?? '{}')
    const sellable = new Set(c.items.map(keyOf))
    const kept = Object.fromEntries(Object.entries(saved).filter(([k]) => sellable.has(k)))
    if (Object.keys(kept).length === 0) return
    setQty(kept)
    setNotice(`작성 중이던 주문서 ${Object.keys(kept).length}품종을 불러왔습니다`)
  }

  // 지난 주문 줄로 주문서 목록을 채운다. 지금 계약에 없는(판매 중단 등) 품종은 빼고 알린다
  function fill(c, lines) {
    const sellable = new Set(c.items.map(keyOf))
    const ok = lines.filter((l) => sellable.has(keyOf(l)))
    const skipped = lines.filter((l) => !sellable.has(keyOf(l)))
    setQty(Object.fromEntries(ok.map((l) => [keyOf(l), String(l.qty)])))
    setNotice(
      `${ok.length}개 품종을 담았습니다` +
        (skipped.length ? `. 지금 계약에 없어 뺀 품종: ${skipped.map(nameOf).join(', ')}` : ''),
    )
  }

  if (loadError && !contract) return <p role="alert" className="banner banner-red">계약 정보를 불러오지 못했습니다: {loadError}</p>
  if (!contract) return <p>불러오는 중…</p>
  if (!contract.contract_id) return <p className="banner banner-amber">확정된 계약이 없어 주문할 수 없습니다. 담당자에게 문의해 주세요.</p>

  const { favorites, usual, last, today } = history
  const timesOf = (it) => favorites.get(keyOf(it)) ?? 0
  // 평소의 BIG_QTY 배 이상이면 몇 배인지, 아니면 0
  const bigRatio = (it, n) => {
    const avg = usual.get(keyOf(it))
    return avg && Number.isInteger(n) && n >= avg * BIG_QTY ? Math.floor(n / avg) : 0
  }
  const shown = contract.items.filter(
    (it) => (category === '전체' || it.category === category) && matchesKorean(nameOf(it), q),
  )
  // 지금 계약에 있는 품종 중 최근 4주에 주문한 것, 많이 시킨 순
  const favoriteItems = contract.items.filter((it) => timesOf(it) > 0).sort((a, b) => timesOf(b) - timesOf(a))
  // 수량을 넣은 줄 (분류·검색으로 가려진 줄도 포함)
  const lines = contract.items.map((it) => ({ it, n: Number(qty[keyOf(it)] || 0) })).filter(({ n }) => n > 0)
  const invalid = lines.some(({ n }) => !Number.isInteger(n))
  const total = lines.reduce((sum, { it, n }) => sum + n * it.unit_price, 0)
  const daysLeft = daysBetween(account.base_date, contract.end_date)

  const setOne = (it, value) => setQty({ ...qty, [keyOf(it)]: value })
  const qtyInput = (it, label = `${nameOf(it)} 수량`) => (
    <input
      className="input qty-input"
      type="number"
      min="1"
      step="1"
      aria-label={label}
      value={qty[keyOf(it)] ?? ''}
      onChange={(e) => setOne(it, e.target.value)}
    />
  )

  async function submit() {
    setSubmitting(true)
    setError('')
    try {
      const r = await createOrder(lines.map(({ it, n }) => ({ item_code: it.item_code, kind_code: it.kind_code, qty: n })))
      sessionStorage.removeItem(draftKey(account.account_id, contract.contract_id))
      dialog.current.close()
      navigate('/user/orders', { state: { placed: r } })
    } catch (e) {
      setError(`주문하지 못했습니다: ${e.message}`)
      setSubmitting(false)
    }
  }

  return (
    <div className="order">
      <p className="order-info">
        <span>
          계약 기간 <strong>{contract.start_date} ~ {contract.end_date}</strong> ({daysLeft > 0 ? `${daysLeft}일 남음` : '오늘 마지막 날'})
        </span>
        <span className="notice">17시 이후 주문은 다음 날 거래 확정·배송됩니다</span>
      </p>
      {today.length > 0 && (
        <p className="banner banner-amber">
          오늘 이미 주문 {today.length}건({fmt(today.reduce((s, o) => s + o.total_amount, 0))}원)을 접수했습니다. 여기서 주문하면 따로 한 건이 더 접수됩니다.{' '}
          <Link to="/user/orders">접수한 주문 보기</Link>
        </p>
      )}
      {notice && (
        <p role="status" className="banner banner-blue">
          {notice}
        </p>
      )}

      <div className="order-body">
        <section aria-label="품종 목록">
          {favoriteItems.length > 0 && (
            <details className="order-favs">
              <summary>
                자주 주문하는 품종 <strong>{favoriteItems.length}개</strong> <span className="notice">최근 4주 주문 기록 기준 · 눌러서 펼치기</span>
              </summary>
              <table className="table">
                <thead>
                  <tr>
                    <th>품종</th>
                    <th className="num hide-mobile">최근 4주 주문</th>
                    <th className="num">평소 수량</th>
                    <th className="num">계약가(원/kg)</th>
                    <th className="num">수량(kg)</th>
                  </tr>
                </thead>
                <tbody>
                  {favoriteItems.map((it) => (
                    <tr key={keyOf(it)} className={qty[keyOf(it)] ? 'order-picked' : undefined}>
                      <td>{nameOf(it)}</td>
                      <td className="num hide-mobile">{timesOf(it)}번</td>
                      <td className="num notice">{fmt(usual.get(keyOf(it)))}kg</td>
                      <td className="num">{fmt(it.unit_price)}</td>
                      <td className="num">{qtyInput(it, `자주 주문 ${nameOf(it)} 수량`)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          )}

          <div className="order-filters">
            {CATEGORIES.map((c) => (
              <button key={c} type="button" className={c === category ? 'btn btn-primary' : 'btn'} aria-pressed={c === category} onClick={() => setCategory(c)}>
                {c}
              </button>
            ))}
            <input
              className="input"
              type="search"
              placeholder="품종명·초성 검색 (예: 감자, ㄱㅈ)"
              aria-label="품종 검색"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>

          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>품종</th>
                  <th className="hide-mobile">분류</th>
                  <th className="num">계약가(원/kg)</th>
                  <th className="num">수량(kg)</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((it) => (
                  <tr key={keyOf(it)} className={qty[keyOf(it)] ? 'order-picked' : undefined}>
                    <td>{nameOf(it)}</td>
                    <td className="notice hide-mobile">{it.category}</td>
                    <td className="num">{fmt(it.unit_price)}</td>
                    <td className="num">{qtyInput(it)}</td>
                  </tr>
                ))}
                {shown.length === 0 && (
                  <tr>
                    <td colSpan="4">찾는 품종이 없습니다</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <aside className="cart" id="order-sheet" aria-label="주문서 목록">
          <h2>주문서 목록 {lines.length > 0 && <span className="notice">{lines.length}품종</span>}</h2>
          {lines.length === 0 ? (
            <p className="notice">수량을 넣은 품종이 여기에 모입니다</p>
          ) : (
            <ul className="cart-list">
              {lines.map(({ it, n }) => (
                <li key={keyOf(it)}>
                  <span className="cart-name">{nameOf(it)}</span>
                  {qtyInput(it, `주문서 ${nameOf(it)} 수량`)}
                  <span className="cart-amount">{Number.isInteger(n) ? `${fmt(n * it.unit_price)}원` : '-'}</span>
                  {bigRatio(it, n) > 0 && (
                    <span className="cart-big warn">
                      평소({fmt(usual.get(keyOf(it)))}kg)의 {bigRatio(it, n)}배입니다
                    </span>
                  )}
                  <button type="button" className="link-btn" aria-label={`${nameOf(it)} 빼기`} onClick={() => setOne(it, '')}>
                    ✕
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="cart-total">
            총금액 <strong>{fmt(total)}원</strong>
          </p>
          {invalid && (
            <p role="alert" className="warn">
              수량은 1 이상 정수로 넣어 주세요
            </p>
          )}
          <button type="button" className="btn btn-primary" disabled={lines.length === 0 || invalid} onClick={() => dialog.current.showModal()}>
            주문하기
          </button>
          <div className="cart-sub">
            <button type="button" className="btn btn-sm" disabled={!last} onClick={() => fill(contract, last.lines)}>
              {last ? `지난 주문 그대로 (${last.order_date})` : '지난 주문 없음'}
            </button>
            <button type="button" className="btn btn-sm" disabled={lines.length === 0} onClick={() => setQty({})}>
              비우기
            </button>
          </div>
        </aside>
      </div>

      {/* 휴대폰: 품종 목록이 길어 주문서가 맨 아래로 밀리므로 총액·주문하기를 화면 아래에 붙여 둔다 */}
      <div className="order-mobile-bar">
        <a href="#order-sheet">
          주문서 {lines.length}품종 · <strong>{fmt(total)}원</strong>
        </a>
        <button type="button" className="btn btn-primary" disabled={lines.length === 0 || invalid} onClick={() => dialog.current.showModal()}>
          주문하기
        </button>
      </div>

      <dialog ref={dialog} className="order-dialog" aria-labelledby="order-dialog-title" onClose={() => setError('')}>
        <h2 id="order-dialog-title">주문 확인</h2>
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
            {lines.map(({ it, n }) => (
              <tr key={keyOf(it)} className={bigRatio(it, n) ? 'order-big' : undefined}>
                <td>
                  {nameOf(it)}
                  {bigRatio(it, n) > 0 && <span className="warn"> · 평소의 {bigRatio(it, n)}배</span>}
                </td>
                <td className="num">{fmt(n)}kg</td>
                <td className="num">{fmt(it.unit_price)}</td>
                <td className="num">{fmt(n * it.unit_price)}원</td>
              </tr>
            ))}
          </tbody>
        </table>
        {lines.some(({ it, n }) => bigRatio(it, n)) && (
          <p className="banner banner-amber">평소보다 수량이 훨씬 많은 품종이 있습니다. 수량이 맞는지 확인해 주세요.</p>
        )}
        <p className="cart-total">
          {lines.length}품종 · 총금액 <strong>{fmt(total)}원</strong>
        </p>
        {error && (
          <p role="alert" className="banner banner-red">
            {error}
          </p>
        )}
        <div className="order-dialog-actions">
          <button type="button" className="btn" onClick={() => dialog.current.close()}>
            돌아가기
          </button>
          <button type="button" className="btn btn-primary" disabled={submitting} onClick={submit}>
            {submitting ? '주문 중…' : '주문 확정'}
          </button>
        </div>
      </dialog>
    </div>
  )
}

export default OrderPage
