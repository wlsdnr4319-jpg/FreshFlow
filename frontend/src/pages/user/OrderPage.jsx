import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createOrder, getContract } from '../../api/user'
import './OrderPage.css'
import { CATEGORIES, fmt, keyOf, matchesKorean, nameOf } from '../../utils/format'


function OrderPage() {
  const navigate = useNavigate()
  const [contract, setContract] = useState(null)
  const [category, setCategory] = useState('전체')
  const [q, setQ] = useState('')
  const [qty, setQty] = useState({}) // { '151-00': '120' } 입력한 글자 그대로
  const [submitting, setSubmitting] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let ignore = false
    getContract()
      .then((d) => {
        if (!ignore) setContract(d)
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [])

  if (loadError && !contract) return <p role="alert" className="banner banner-red">계약 정보를 불러오지 못했습니다: {loadError}</p>
  if (!contract) return <p>불러오는 중…</p>
  if (!contract.contract_id) return <p>지금은 주문할 수 없습니다. 확정된 계약이 없습니다.</p>

  const shown = contract.items.filter(
    (it) => (category === '전체' || it.category === category) && matchesKorean(nameOf(it), q),
  )
  // 수량을 넣은 줄 (분류·검색으로 가려진 줄도 포함)
  const lines = contract.items
    .map((it) => ({ it, n: Number(qty[keyOf(it)] || 0) }))
    .filter(({ n }) => n > 0)
  const invalid = lines.some(({ n }) => !Number.isInteger(n))
  const total = lines.reduce((sum, { it, n }) => sum + n * it.unit_price, 0)

  async function handleSubmit() {
    setSubmitting(true)
    setError('')
    try {
      await createOrder(lines.map(({ it, n }) => ({ item_code: it.item_code, kind_code: it.kind_code, qty: n })))
      navigate('/user/orders')
    } catch {
      setError('주문하지 못했습니다. 다시 시도해 주세요')
      setSubmitting(false)
    }
  }

  return (
    <div>
      <p>계약 기간 {contract.start_date} ~ {contract.end_date}</p>

      <div className="order-filters">
        {CATEGORIES.map((c) => (
          <button
            key={c}
            type="button"
            className={c === category ? 'btn btn-primary' : 'btn'}
            aria-pressed={c === category}
            onClick={() => setCategory(c)}
          >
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

      <table className="table">
        <thead>
          <tr>
            <th>분류</th>
            <th>품종</th>
            <th className="num">계약가(원/kg)</th>
            <th className="num">수량(kg)</th>
            <th className="num">금액(원)</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((it) => {
            const k = keyOf(it)
            const n = Number(qty[k] || 0)
            return (
              <tr key={k}>
                <td>{it.category}</td>
                <td>{nameOf(it)}</td>
                <td className="num">{fmt(it.unit_price)}</td>
                <td className="num">
                  <input
                    className="input qty-input"
                    type="number"
                    min="1"
                    step="1"
                    aria-label={`${nameOf(it)} 수량`}
                    value={qty[k] ?? ''}
                    onChange={(e) => setQty({ ...qty, [k]: e.target.value })}
                  />
                </td>
                <td className="num">{n > 0 ? fmt(n * it.unit_price) : '-'}</td>
              </tr>
            )
          })}
          {shown.length === 0 && (
            <tr>
              <td colSpan="5">찾는 품종이 없습니다</td>
            </tr>
          )}
        </tbody>
      </table>

      <p className="notice">17시 이후 주문은 다음 날 거래 확정·배송됩니다.</p>
      <div className="order-submit">
        {invalid && <span role="alert">수량은 1 이상 정수로 넣어 주세요</span>}
        {error && <span role="alert">{error}</span>}
        <strong>총금액 {fmt(total)}원</strong>
        <button
          className="btn btn-primary"
          type="button"
          disabled={lines.length === 0 || invalid || submitting}
          onClick={handleSubmit}
        >
          주문하기
        </button>
      </div>
    </div>
  )
}

export default OrderPage