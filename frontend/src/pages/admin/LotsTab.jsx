import { useEffect, useState } from 'react'
import { useAuth } from '../../auth/AuthContext'
import { addDays, fmt, matchesKorean, nameOf } from '../../utils/format'
import { getLots, uploadLots } from '../../api/admin'

const DAYS = ['일', '월', '화', '수', '목', '금', '토']
const weekday = (date) => DAYS[new Date(date).getUTCDay()]
const range = (from, to) => `${from.slice(5)}~${to.slice(5)}`
const daysLeft = (expireDate, baseDate) => Math.round((new Date(expireDate) - new Date(baseDate)) / 86400000)

function LotsTab() {
  const { account } = useAuth()
  const today = account.base_date
  const [draftFrom, setDraftFrom] = useState(() => addDays(today, -29))
  const [draftTo, setDraftTo] = useState(today)
  const [queryFrom, setQueryFrom] = useState(() => addDays(today, -29))
  const [queryTo, setQueryTo] = useState(today)
  const [remaining, setRemaining] = useState(true)
  const [selectedDate, setSelectedDate] = useState('') // '' = 전체 날짜
  const [q, setQ] = useState('') // 품종명·초성 검색
  const [sortOrder, setSortOrder] = useState('desc') // 'desc' 최신순 | 'asc' 오래된순
  const [openDates, setOpenDates] = useState(() => new Set()) // 기본은 모두 접힌 상태
  const [version, setVersion] = useState(0) // 올린 뒤 1 올려서 목록을 다시 받는다
  const [lots, setLots] = useState(null)
  const [file, setFile] = useState(null)
  const [upload, setUpload] = useState(null) // 올린 결과 { ok, message, errors }

  useEffect(() => {
    let ignore = false // 필터를 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    getLots({ from: queryFrom, to: queryTo, remaining }).then((data) => {
      if (!ignore) setLots(data)
    })
    return () => {
      ignore = true
    }
  }, [queryFrom, queryTo, remaining, version])

  function applyRange(from, to) {
    setDraftFrom(from)
    setDraftTo(to)
    setQueryFrom(from)
    setQueryTo(to)
    setSelectedDate('')
    setOpenDates(new Set())
  }

  function submitQuery(e) {
    e.preventDefault()
    if (!draftFrom || !draftTo || draftFrom > draftTo) return
    setQueryFrom(draftFrom)
    setQueryTo(draftTo)
    setSelectedDate('')
    setOpenDates(new Set())
  }

  async function uploadCsv(e) {
    e.preventDefault()
    const form = e.currentTarget // await 뒤에는 currentTarget 이 비어서 미리 잡아 둔다
    setUpload(null)
    try {
      let res
      try {
        res = await uploadLots(file)
      } catch (err) {
        if (err.code !== 'LOT_DUPLICATE') throw err // 다른 오류는 아래 catch 로
        const rows = err.duplicates.map((d) => `${d.row}번째 줄 (${d.lot_id})`).join(', ')
        if (!window.confirm(`이미 입고된 것과 같은 줄이 있습니다: ${rows}\n같은 낙찰을 또 산 게 맞으면 확인을 누르세요.`)) {
          setUpload({ ok: false, message: '올리기를 취소했습니다. 저장한 것은 없습니다', errors: [] })
          return
        }
        res = await uploadLots(file, true)
      }
      setUpload({ ok: true, message: `${res.saved}건 입고했습니다`, errors: [] })
      setFile(null)
      form.reset() // 파일 칸 비우기
      setOpenDates(new Set())
      setVersion((v) => v + 1)
    } catch (err) {
      setUpload({ ok: false, message: err.message, errors: err.errors ?? [] })
    }
  }

  if (!lots) return <p>불러오는 중…</p>

  // 품종 검색 → 실제 입고된 날짜별 그룹 만들기
  const shown = q.trim() ? lots.filter((l) => matchesKorean(nameOf(l), q)) : lots
  const searchQty = shown.reduce((s, l) => s + l.in_qty, 0)
  const searchAvgPrice = searchQty ? Math.round(shown.reduce((s, l) => s + l.in_qty * l.in_price, 0) / searchQty) : 0
  const groupMap = new Map()
  for (const l of shown) {
    if (!groupMap.has(l.auction_date)) groupMap.set(l.auction_date, [])
    groupMap.get(l.auction_date).push(l)
  }

  const allDates = [...groupMap.keys()].sort((a, b) => (sortOrder === 'desc' ? b.localeCompare(a) : a.localeCompare(b)))
  const effectiveDate = allDates.includes(selectedDate) ? selectedDate : ''
  const visibleDates = effectiveDate ? [effectiveDate] : allDates

  const isGroupOpen = (d) => (effectiveDate || q.trim() ? true : openDates.has(d)) // 검색 중이면 다 펼침

  function toggleGroup(d) {
    setOpenDates((prev) => {
      const next = new Set(prev)
      if (next.has(d)) next.delete(d)
      else next.add(d)
      return next
    })
  }

  const presets = [
    ['오늘', today, today],
    ['7일', addDays(today, -6), today],
    ['30일', addDays(today, -29), today],
    ['90일', addDays(today, -89), today],
  ]

  return (
    <div className="lots-tab">
      <form className="inventory-filters" onSubmit={uploadCsv}>
        <label>
          낙찰 내역 CSV{' '}
          <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] ?? null)} />
        </label>
        <button type="submit" className="btn btn-primary" disabled={!file}>
          올리기
        </button>
        <span className="notice">열: item_code,kind_code,auction_date,in_qty,in_price (UTF-8)</span>
      </form>

      {upload && (
        <div role={upload.ok ? 'status' : 'alert'} className={upload.ok ? 'banner banner-blue' : 'banner banner-red'}>
          <p>{upload.message}</p>
          {upload.errors.length > 0 && (
            <ul>
              {upload.errors.map((er, i) => (
                <li key={i}>
                  {er.row}번째 줄: {er.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <form className="lot-query-bar" onSubmit={submitQuery}>
        <div className="lot-presets" role="group" aria-label="빠른 기간">
          {presets.map(([label, f, t]) => {
            const active = queryFrom === f && queryTo === t
            return (
              <button
                key={label}
                type="button"
                className={active ? 'btn btn-primary btn-sm' : 'btn btn-sm'}
                aria-pressed={active}
                onClick={() => applyRange(f, t)}
              >
                {label}
              </button>
            )
          })}
        </div>

        <label className="lot-date-range">
          기간
          <input
            className="input"
            type="date"
            aria-label="조회 시작일"
            value={draftFrom}
            max={draftTo}
            onChange={(e) => setDraftFrom(e.target.value)}
          />
          <span>~</span>
          <input
            className="input"
            type="date"
            aria-label="조회 종료일"
            value={draftTo}
            min={draftFrom}
            onChange={(e) => setDraftTo(e.target.value)}
          />
        </label>

        <button
          type="submit"
          className="btn btn-primary"
          disabled={!draftFrom || !draftTo || draftFrom > draftTo}
        >
          조회
        </button>

        <label className="lot-remaining-check">
          <input type="checkbox" checked={remaining} onChange={(e) => setRemaining(e.target.checked)} /> 남은 것만
        </label>

        <select
          className="input lot-date-select"
          aria-label="입고된 날짜 선택"
          value={effectiveDate}
          onChange={(e) => setSelectedDate(e.target.value)}
        >
          <option value="">전체 날짜 ({allDates.length}일 · {shown.length}건)</option>
          {allDates.map((d) => (
            <option key={d} value={d}>
              {d} ({weekday(d)}) · {groupMap.get(d).length}건
            </option>
          ))}
        </select>
      </form>

      <div className="lot-search">
        <input
          className="input"
          type="search"
          placeholder="품종명·초성 검색 (예: 멜론, ㅁㄹ)"
          aria-label="품종 검색"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        {q.trim() && (
          <span className="notice" role="status">
            {shown.length > 0
              ? `${range(queryFrom, queryTo)} 입고 ${shown.length}건 · 총 ${fmt(searchQty)}kg · 평균 낙찰가 ${fmt(searchAvgPrice)}원/kg`
              : '이 기간에 맞는 입고가 없습니다'}
            {remaining && ' · 남은 것만 켜져 있어 다 팔린 입고는 빠져 있습니다'}
          </span>
        )}
      </div>

      {allDates.length > 0 && (
        <div className="lot-group-controls">
          <span className="notice">입고 날짜별로 묶어 보여줍니다. 날짜를 누르면 펼쳐집니다.</span>
          <div className="lot-group-btns">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setSortOrder((s) => (s === 'desc' ? 'asc' : 'desc'))}
            >
              {sortOrder === 'desc' ? '최신순 ↓' : '오래된순 ↑'}
            </button>
            {!effectiveDate && !q.trim() && (
              <>
                <button type="button" className="btn btn-sm" onClick={() => setOpenDates(new Set(visibleDates))}>
                  모두 펼치기
                </button>
                <button type="button" className="btn btn-sm" onClick={() => setOpenDates(new Set())}>
                  모두 접기
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {visibleDates.length === 0 ? (
        <p className="lot-empty">해당 기간에 맞는 입고 건이 없습니다</p>
      ) : (
        <div className="lot-groups">
          {visibleDates.map((d) => {
            const items = groupMap.get(d)
            const totalIn = items.reduce((s, l) => s + l.in_qty, 0)
            const totalRem = items.reduce((s, l) => s + l.current_qty, 0)
            const expiringCount = items.filter((l) => {
              if (l.current_qty <= 0 || l.discarded_qty > 0) return false
              const left = daysLeft(l.expire_date, today)
              return left >= 0 && left <= 2
            }).length
            const open = isGroupOpen(d)
            return (
              <section key={d} className="lot-group">
                <button
                  type="button"
                  className="lot-group-head"
                  aria-expanded={open}
                  onClick={() => toggleGroup(d)}
                >
                  <span className="lot-group-title">
                    <span className="lot-group-arrow">{open ? '▾' : '▸'}</span>
                    <strong>
                      {d} ({weekday(d)})
                    </strong>
                    <span className="badge badge-gray">{items.length}건</span>
                    {expiringCount > 0 && <span className="badge badge-pink">임박 {expiringCount}건</span>}
                  </span>
                  <span className="lot-group-meta notice">
                    입고 {fmt(totalIn)}kg · 잔량 {fmt(totalRem)}kg
                  </span>
                </button>
                {open && (
                  <div className="lot-group-body">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>품종</th>
                          <th className="num">낙찰가(원/kg)</th>
                          <th className="num">입고량(kg)</th>
                          <th className="num">잔량(kg)</th>
                          <th>소비기한</th>
                          <th>폐기</th>
                        </tr>
                      </thead>
                      <tbody>
                        {items.map((l) => {
                          const left = daysLeft(l.expire_date, today)
                          const isExpiring = l.current_qty > 0 && l.discarded_qty === 0 && left >= 0 && left <= 2
                          return (
                            <tr key={l.lot_id} title={l.lot_id}>
                              <td>{nameOf(l)}</td>
                              <td className="num">{fmt(l.in_price)}원</td>
                              <td className="num">{fmt(l.in_qty)}kg</td>
                              <td className="num">{fmt(l.current_qty)}kg</td>
                              <td>
                                {l.expire_date}
                                {isExpiring && (
                                  <>
                                    {' '}
                                    <span className="badge badge-pink">임박 D-{left}</span>
                                  </>
                                )}
                              </td>
                              <td>
                                {l.discarded_qty > 0 ? (
                                  <>
                                    <span className="badge badge-gray">{fmt(l.discarded_qty)}kg 폐기</span> {l.discarded_date}
                                  </>
                                ) : (
                                  '-'
                                )}
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default LotsTab
