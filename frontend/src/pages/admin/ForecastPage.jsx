import { useEffect, useState } from 'react'
import { getPriceForecast, getRecommendations, getSalesForecast } from '../../api/admin'
import { CATEGORIES, fmt, keyOf, nameOf } from '../../utils/format'
import './ForecastPage.css'

const pct = (rate) => `${rate > 0 ? '+' : ''}${(rate * 100).toFixed(1)}%`
const DAYS = ['일', '월', '화', '수', '목', '금', '토']
const dayLabel = (date) => `${date.slice(5)} (${DAYS[new Date(date).getUTCDay()]})`

function ForecastPage() {
  const [category, setCategory] = useState('전체')
  const [rec, setRec] = useState(null) // API 39 응답
  const [prices, setPrices] = useState([]) // API 38 rows
  const [sales, setSales] = useState(null) // API 37 응답 (모든 품종 7일)
  const [selectedKey, setSelectedKey] = useState(null) // 누른 품종 'item_code-kind_code'

  useEffect(() => {
    getSalesForecast().then(setSales)
  }, [])

  useEffect(() => {
    let ignore = false // 분류를 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    const c = category === '전체' ? '' : category
    Promise.all([getRecommendations(c), getPriceForecast(c)]).then(([r, p]) => {
      if (ignore) return
      setRec(r)
      setPrices(p.rows)
    })
    return () => {
      ignore = true
    }
  }, [category])

  if (!rec || !sales) return <p>불러오는 중…</p>

  const priceOf = (r) => prices.find((p) => keyOf(p) === keyOf(r))
  const selected = rec.rows.find((r) => keyOf(r) === selectedKey)

  // 고른 품종의 날짜별 예측 판매량 (거래처 합)
  const daily = {}
  sales.rows
    .filter((r) => keyOf(r) === selectedKey)
    .forEach((r) => {
      daily[r.target_date] = (daily[r.target_date] ?? 0) + r.pred_qty
    })

  return (
    <div>
      <p className="notice">{rec.base_date ? `${rec.base_date} 기준 예측` : '예측이 아직 없습니다'}</p>

      <div className="forecast-filters">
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
      </div>

      {sales.unpredictable_clients.map((c) => (
        <p key={c.client_id} className="banner banner-red">
          ⚠ {c.name}: 데이터 부족(예측 불가) · 주문 기록 {c.record_days}일 (28일부터 예측). 발주 추천에서 뺐습니다
        </p>
      ))}

      <table className="table">
        <thead>
          <tr>
            <th>품종</th>
            <th className="num">내일 예측 판매량</th>
            <th className="num">쓸 수 있는 재고</th>
            <th className="num">안전 재고({rec.safety_rate * 100}%)</th>
            <th className="num">추천 발주량</th>
            <th className="num">2주차 도매가 (오늘 대비)</th>
          </tr>
        </thead>
        <tbody>
          {rec.rows.map((r) => {
            const p = priceOf(r)
            return (
              <tr key={keyOf(r)} className={keyOf(r) === selectedKey ? 'is-selected' : ''}>
                <td>
                  <button type="button" className="link-btn" onClick={() => setSelectedKey(keyOf(r))}>
                    {nameOf(r)}
                  </button>
                </td>
                <td className="num">{fmt(r.pred_qty)}kg</td>
                <td className="num">{fmt(r.available_qty)}kg</td>
                <td className="num">{fmt(r.safety_qty)}kg</td>
                <td className="num">{r.recommend_qty > 0 ? <strong>{fmt(r.recommend_qty)}kg</strong> : <span className="badge badge-gray">살 필요 없음</span>}</td>
                <td className="num">
                  {p ? (
                    <>
                      {fmt(p.pred_price)}원{' '}
                      <span className={p.change_rate >= 0 ? 'rate-up' : 'rate-down'}>({pct(p.change_rate)})</span>
                      {p.volatile === 1 && <span className="badge badge-red">변동 큼</span>}
                      {p.use_model === 0 && <span className="badge badge-gray">예측 약함</span>}
                    </>
                  ) : (
                    '없음'
                  )}
                </td>
              </tr>
            )
          })}
          {rec.rows.length === 0 && (
            <tr>
              <td colSpan="6">예측이 없습니다</td>
            </tr>
          )}
        </tbody>
      </table>

      <p className="banner banner-blue">
        추천 발주량 = 내일 예측 판매량 + 안전 재고 − 쓸 수 있는 재고 (0보다 작으면 0). 경매에서 살 양 참고용이며 발주서는 만들지 않습니다.
        <br />
        쓸 수 있는 재고는 소비기한 안 재고에서 출고 전 주문을 뺀 양이라 음수일 수 있고, 그만큼 더 삽니다.
        <br />
        예측 약함: 검증에서 &apos;오늘 가격 그대로&apos;보다 못 맞힌 품종입니다. 계약가 추천에는 최근 7일 평균을 씁니다.
      </p>

      {selected && (
        <section className="forecast-detail">
          <h2>{nameOf(selected)} 앞으로 7일 판매량 예측</h2>
          <table className="table">
            <thead>
              <tr>
                {Object.keys(daily).map((d) => (
                  <th key={d} className="num">{dayLabel(d)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              <tr>
                {Object.entries(daily).map(([d, q]) => (
                  <td key={d} className="num">{fmt(Math.round(q))}kg</td>
                ))}
              </tr>
            </tbody>
          </table>
          <p className="notice">예측할 수 있는 거래처의 주문량 합입니다.</p>
        </section>
      )}
    </div>
  )
}

export default ForecastPage