import { useEffect, useState } from 'react'
import { getLots } from '../../api/admin'
import { useAuth } from '../../auth/AuthContext'
import { saveCsv } from '../../utils/download'
import { addDays, fmt, keyOf, nameOf } from '../../utils/format'

const lossOf = (l) => l.discarded_qty * l.in_price // 대시보드 '폐기 손실'과 같은 계산 (낙찰가 × 폐기량)
const rateOf = (l) => Math.round((l.discarded_qty / l.in_qty) * 100)

// 폐기 내역: 기간(폐기일 기준) 안에 폐기된 로트를 품종별 합계와 건별 목록으로 보여 준다
function DiscardsTab() {
  const { account } = useAuth()
  const today = account.base_date
  const monthStart = `${today.slice(0, 8)}01`
  const [range, setRange] = useState({ from: monthStart, to: today })
  const [draft, setDraft] = useState({ from: monthStart, to: today })
  const [lots, setLots] = useState(null)
  const [error, setError] = useState('')
  const [item, setItem] = useState('') // 품종 키, '' = 전체

  useEffect(() => {
    let ignore = false // 기간을 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    getLots({ ...range, discarded: true })
      .then((d) => !ignore && setLots(d))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [range])

  function apply(from, to) {
    setDraft({ from, to })
    setRange({ from, to })
    setItem('')
  }

  if (error && !lots) return <p role="alert" className="banner banner-red">폐기 내역을 불러오지 못했습니다: {error}</p>
  if (!lots) return <p>불러오는 중…</p>

  const byItem = new Map()
  for (const l of lots) {
    const s = byItem.get(keyOf(l)) ?? { key: keyOf(l), name: nameOf(l), lots: 0, qty: 0, loss: 0 }
    s.lots += 1
    s.qty += l.discarded_qty
    s.loss += lossOf(l)
    byItem.set(s.key, s)
  }
  const items = [...byItem.values()].sort((a, b) => b.loss - a.loss)
  const rows = item ? lots.filter((l) => keyOf(l) === item) : lots
  const totalQty = lots.reduce((s, l) => s + l.discarded_qty, 0)
  const totalLoss = lots.reduce((s, l) => s + lossOf(l), 0)

  const presets = [
    ['이번 달', monthStart, today],
    ['7일', addDays(today, -6), today],
    ['30일', addDays(today, -29), today],
  ]

  function downloadCsv() {
    saveCsv(
      [
        ['폐기일', '품종', '로트', '입고일', '소비기한', '입고량(kg)', '폐기량(kg)', '폐기율(%)', '낙찰가(원/kg)', '손실(원)'],
        ...rows.map((l) => [l.discarded_date, nameOf(l), l.lot_id, l.auction_date, l.expire_date, l.in_qty, l.discarded_qty, rateOf(l), l.in_price, lossOf(l)]),
      ],
      `폐기내역_${range.from}_${range.to}.csv`,
    )
  }

  return (
    <div className="discards-tab">
      <form
        className="lot-query-bar"
        onSubmit={(e) => {
          e.preventDefault()
          if (draft.from && draft.to && draft.from <= draft.to) apply(draft.from, draft.to)
        }}
      >
        <div className="lot-presets" role="group" aria-label="빠른 기간">
          {presets.map(([label, f, t]) => {
            const active = range.from === f && range.to === t
            return (
              <button key={label} type="button" className={active ? 'btn btn-primary btn-sm' : 'btn btn-sm'} aria-pressed={active} onClick={() => apply(f, t)}>
                {label}
              </button>
            )
          })}
        </div>
        <label className="lot-date-range">
          폐기일
          <input className="input" type="date" aria-label="조회 시작일" value={draft.from} max={draft.to} onChange={(e) => setDraft({ ...draft, from: e.target.value })} />
          <span>~</span>
          <input className="input" type="date" aria-label="조회 종료일" value={draft.to} min={draft.from} max={today} onChange={(e) => setDraft({ ...draft, to: e.target.value })} />
        </label>
        <button type="submit" className="btn btn-primary" disabled={!draft.from || !draft.to || draft.from > draft.to}>
          조회
        </button>
        <button type="button" className="btn btn-sm" disabled={rows.length === 0} onClick={downloadCsv}>
          CSV 받기
        </button>
      </form>

      <p className="notice">소비기한이 지난 로트의 남은 양은 기준 날짜를 넘길 때 자동 폐기됩니다. 손실 = 폐기량 × 낙찰가.</p>

      <div className="inv-summary discards-summary">
        {[
          ['폐기 로트', `${fmt(lots.length)}건`],
          ['폐기량', `${fmt(totalQty)}kg`],
          ['폐기 손실', `${fmt(totalLoss)}원`],
        ].map(([label, value]) => (
          <div key={label} className="inv-summary-card">
            <span className="inv-summary-label">{label}</span>
            <span className="inv-summary-value">{value}</span>
          </div>
        ))}
      </div>

      {lots.length === 0 ? (
        <p className="lot-empty">이 기간에 폐기된 로트가 없습니다</p>
      ) : (
        <div className="discards-grid">
          <section>
            <h2 className="discards-title">품종별 합계 (손실 큰 순)</h2>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>품종</th>
                    <th className="num">건수</th>
                    <th className="num">폐기량</th>
                    <th className="num">손실(원)</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((s) => (
                    <tr key={s.key} className={s.key === item ? 'is-selected' : undefined}>
                      <td>
                        <button type="button" className="link-btn" aria-pressed={s.key === item} onClick={() => setItem(s.key === item ? '' : s.key)}>
                          {s.name}
                        </button>
                      </td>
                      <td className="num">{s.lots}</td>
                      <td className="num">{fmt(s.qty)}kg</td>
                      <td className="num">{fmt(s.loss)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section>
            <h2 className="discards-title">
              폐기 건 {item && <span className="notice">· {byItem.get(item).name}만 </span>}
              {item && (
                <button type="button" className="btn btn-sm" onClick={() => setItem('')}>
                  전체 보기
                </button>
              )}
            </h2>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>폐기일</th>
                    <th>품종</th>
                    <th className="hide-mobile">입고일</th>
                    <th>소비기한</th>
                    <th className="num hide-mobile">입고량</th>
                    <th className="num">폐기량</th>
                    <th className="num">손실(원)</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((l) => (
                    <tr key={l.lot_id} title={l.lot_id}>
                      <td>{l.discarded_date}</td>
                      <td>{nameOf(l)}</td>
                      <td className="hide-mobile">{l.auction_date}</td>
                      <td>{l.expire_date}</td>
                      <td className="num hide-mobile">{fmt(l.in_qty)}kg</td>
                      <td className="num">
                        {fmt(l.discarded_qty)}kg <span className="notice">({rateOf(l)}%)</span>
                      </td>
                      <td className="num">{fmt(lossOf(l))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}

export default DiscardsTab
