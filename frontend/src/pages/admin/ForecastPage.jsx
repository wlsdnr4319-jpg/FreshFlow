import { Fragment, useEffect, useState } from 'react'
import { getPriceForecast, getRecommendations, getSalesForecast } from '../../api/admin'
import { CATEGORIES, fmt, keyOf, nameOf } from '../../utils/format'
import './ForecastPage.css'

const pct = (rate) => `${rate > 0 ? '+' : ''}${(rate * 100).toFixed(1)}%`
const DAYS = ['일', '월', '화', '수', '목', '금', '토']
const dayLabel = (date) => `${date.slice(5)} (${DAYS[new Date(date).getUTCDay()]})`

function classifyRow(r, p) {
  if (r.recommend_qty > 0 && r.available_qty < 0) {
    return { rank: 1, key: 'urgent', label: '긴급', badge: 'badge-red', hint: '재고 음수' }
  }
  if (r.recommend_qty > 0 && ((p?.change_rate ?? 0) >= 0.05 || r.recommend_qty >= 100)) {
    return {
      rank: 2,
      key: 'high',
      label: '우선',
      badge: 'badge-amber',
      hint: (p?.change_rate ?? 0) >= 0.05 ? '가격 상승' : '물량 큼',
    }
  }
  if (r.recommend_qty > 0) {
    return { rank: 3, key: 'normal', label: '일반', badge: 'badge-blue', hint: '발주 권장' }
  }
  return { rank: 4, key: 'none', label: '여유', badge: 'badge-gray', hint: '살 필요 없음' }
}

function ForecastPage() {
  const [category, setCategory] = useState('전체')
  const [viewMode, setViewMode] = useState('need') // 'need' | 'urgent' | 'all'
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

  const priceMap = new Map(prices.map((p) => [keyOf(p), p]))
  const enriched = rec.rows
    .map((r) => {
      const p = priceMap.get(keyOf(r))
      return { row: r, price: p, priority: classifyRow(r, p) }
    })
    .sort(
      (a, b) =>
        a.priority.rank - b.priority.rank ||
        b.row.recommend_qty - a.row.recommend_qty ||
        b.row.pred_qty - a.row.pred_qty,
    )

  const orderNeeded = enriched.filter((x) => x.row.recommend_qty > 0)
  const urgentRows = enriched.filter((x) => x.priority.key === 'urgent')
  const risingRows = orderNeeded.filter((x) => (x.price?.change_rate ?? 0) >= 0.05)
  const totalRecommendQty = orderNeeded.reduce((sum, x) => sum + x.row.recommend_qty, 0)

  const shown =
    viewMode === 'urgent'
      ? urgentRows
      : viewMode === 'need'
        ? orderNeeded
        : enriched

  // 고른 품종의 날짜별 예측 판매량 (거래처 합)
  const daily = {}
  if (selectedKey) {
    sales.rows
      .filter((r) => keyOf(r) === selectedKey)
      .forEach((r) => {
        daily[r.target_date] = (daily[r.target_date] ?? 0) + r.pred_qty
      })
  }
  const dailyEntries = Object.entries(daily).sort(([a], [b]) => a.localeCompare(b))
  const maxDaily = Math.max(1, ...dailyEntries.map(([, q]) => q))
  const safetyPct = Math.round(rec.safety_rate * 1000) / 10

  return (
    <div className="forecast-page">
      <div className="fc-summary">
        <button
          type="button"
          className={`fc-summary-card fc-tone-primary ${viewMode === 'need' ? 'is-active' : ''}`}
          aria-pressed={viewMode === 'need'}
          onClick={() => setViewMode(viewMode === 'need' ? 'all' : 'need')}
        >
          <span className="fc-summary-label">오늘 발주 필요</span>
          <strong className="fc-summary-value">{orderNeeded.length}종</strong>
          <span className="notice">총 {fmt(totalRecommendQty)}kg 추천</span>
        </button>

        <button
          type="button"
          className={`fc-summary-card fc-tone-danger ${viewMode === 'urgent' ? 'is-active' : ''}`}
          aria-pressed={viewMode === 'urgent'}
          onClick={() => setViewMode(viewMode === 'urgent' ? 'need' : 'urgent')}
        >
          <span className="fc-summary-label">긴급 확보 필요</span>
          <strong className="fc-summary-value">{urgentRows.length}종</strong>
          <span className="notice">현재 재고 음수 (출고 대기 초과)</span>
        </button>

        <div className="fc-summary-card fc-tone-warn">
          <span className="fc-summary-label">도매가 상승 주의</span>
          <strong className="fc-summary-value">{risingRows.length}종</strong>
          <span className="notice">발주 필요 품종 중 2주차 +5% 이상</span>
        </div>
      </div>

      <div className="forecast-toolbar">
        <div className="forecast-mode-group" role="group" aria-label="보기 범위">
          {[
            ['need', `발주 필요만 (${orderNeeded.length})`],
            ['urgent', `긴급만 (${urgentRows.length})`],
            ['all', `전체 (${enriched.length})`],
          ].map(([mode, label]) => (
            <button
              key={mode}
              type="button"
              className={viewMode === mode ? 'btn btn-primary' : 'btn'}
              aria-pressed={viewMode === mode}
              onClick={() => setViewMode(mode)}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="forecast-filters" role="group" aria-label="품목 분류">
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

        <span className="notice forecast-base-date">
          {rec.base_date ? `${rec.base_date} 기준 예측` : '예측이 아직 없습니다'}
        </span>
      </div>

      <table className="table forecast-table">
        <thead>
          <tr>
            <th>우선순위</th>
            <th>품종</th>
            <th className="num fc-col-rec">추천 발주량</th>
            <th className="num fc-col-num">내일 예측 판매량</th>
            <th className="num fc-col-stock">현재 재고</th>
            <th className="num fc-col-num">안전 재고({safetyPct}%)</th>
            <th className="num fc-col-price">2주차 도매가 (오늘 대비)</th>
          </tr>
        </thead>
        <tbody>
          {shown.map(({ row: r, price: p, priority }) => {
            const rowKey = keyOf(r)
            const isSelected = rowKey === selectedKey
            return (
              <Fragment key={rowKey}>
                <tr className={`${isSelected ? 'is-selected' : ''} ${priority.key === 'urgent' ? 'row-urgent' : ''}`.trim()}>
                  <td>
                    <span className={`badge ${priority.badge}`}>{priority.label}</span>
                    {priority.key !== 'none' && <span className="notice"> {priority.hint}</span>}
                  </td>
                  <td>
                    <button
                      type="button"
                      className="link-btn"
                      aria-expanded={isSelected}
                      onClick={() => setSelectedKey(isSelected ? null : rowKey)}
                    >
                      {nameOf(r)}
                    </button>
                  </td>
                  <td className="num fc-col-rec">
                    {r.recommend_qty > 0 ? (
                      <strong className="fc-recommend-val">{fmt(r.recommend_qty)}kg</strong>
                    ) : (
                      <span className="badge badge-gray">살 필요 없음</span>
                    )}
                  </td>
                  <td className={`num fc-col-num ${r.pred_qty === 0 ? 'num-zero' : ''}`}>{fmt(r.pred_qty)}kg</td>
                  <td className={`num fc-col-stock ${r.available_qty < 0 ? 'warn' : r.available_qty === 0 ? 'num-zero' : ''}`}>
                    {fmt(r.available_qty)}kg
                  </td>
                  <td className={`num fc-col-num ${r.safety_qty === 0 ? 'num-zero' : ''}`}>{fmt(r.safety_qty)}kg</td>
                  <td className="num fc-col-price">
                    {p ? (
                      <>
                        {fmt(p.pred_price)}원{' '}
                        {p.change_rate != null && (
                          <span className={p.change_rate >= 0 ? 'rate-up' : 'rate-down'}>({pct(p.change_rate)})</span>
                        )}
                        {p.volatile === 1 && <span className="badge badge-red">변동 큼</span>}
                        {p.use_model === 0 && <span className="badge badge-gray">예측 약함</span>}
                      </>
                    ) : (
                      '없음'
                    )}
                  </td>
                </tr>
                {isSelected && (
                  <tr className="forecast-inline-row">
                    <td colSpan="7">
                      <div className="fc-inline-head">
                        <strong>{nameOf(r)} 앞으로 7일 판매량 예측</strong>
                        <span className="notice">예측 가능한 거래처 주문량 합계</span>
                      </div>
                      {dailyEntries.length === 0 ? (
                        <p className="notice">7일 예측 데이터가 없습니다.</p>
                      ) : (
                        <div className="fc-bars">
                          {dailyEntries.map(([d, q]) => {
                            const qty = Math.round(q)
                            const width = Math.max(4, Math.round((q / maxDaily) * 100))
                            return (
                              <div key={d} className="fc-bar-item">
                                <span className="fc-bar-date">{dayLabel(d)}</span>
                                <div className="fc-bar-track">
                                  <div className="fc-bar" style={{ width: `${width}%` }} />
                                </div>
                                <strong className="fc-bar-qty">{fmt(qty)}kg</strong>
                              </div>
                            )
                          })}
                        </div>
                      )}
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
          {shown.length === 0 && (
            <tr>
              <td colSpan="7">해당 조건에 맞는 품종이 없습니다</td>
            </tr>
          )}
        </tbody>
      </table>

      {sales.unpredictable_clients.length > 0 && (
        <details className="forecast-excluded">
          <summary>
            참고: 예측 제외 거래처 {sales.unpredictable_clients.length}곳 (
            {sales.unpredictable_clients.map((c) => c.name).join(', ')}) — 주문 기록 28일 미만
          </summary>
          <ul>
            {sales.unpredictable_clients.map((c) => (
              <li key={c.client_id}>
                {c.name}: 주문 기록 {c.record_days}일 (28일부터 발주 추천에 포함됩니다)
              </li>
            ))}
          </ul>
        </details>
      )}

      <details className="forecast-formula">
        <summary>추천 발주량 계산 기준 및 용어 안내</summary>
        <p className="banner banner-blue">
          추천 발주량 = 내일 예측 판매량 + 안전 재고 − 쓸 수 있는 재고 (0보다 작으면 0). 경매에서 살 양 참고용이며 발주서는 만들지 않습니다.
          <br />
          쓸 수 있는 재고는 소비기한 안 재고에서 출고 전 주문을 뺀 양이라 음수일 수 있고, 그만큼 더 삽니다.
          <br />
          예측 약함: 검증에서 &apos;오늘 가격 그대로&apos;보다 못 맞힌 품종입니다. 계약가 추천에는 최근 7일 평균을 씁니다.
        </p>
      </details>
    </div>
  )
}

export default ForecastPage
