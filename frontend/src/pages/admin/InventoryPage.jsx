import { Fragment, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { getInventory, getInventoryLots } from '../../api/admin'
import { CATEGORIES, fmt, keyOf, matchesKorean, nameOf } from '../../utils/format'
import DiscardsTab from './DiscardsTab'
import LotsTab from './LotsTab'
import './InventoryPage.css'

const STOCK_FILTERS = {
  전체: () => true,
  부족: (r) => r.pending_qty > r.stock_qty,
  '임박 있음': (r) => r.expiring_qty > 0,
  '보유 중': (r) => r.stock_qty > 0,
  '재고 없음': (r) => r.stock_qty === 0 && r.pending_qty === 0,
}
const FILTER_PARAM = { expiring: '임박 있음', short: '부족' }

const isEmptyRow = (r) => r.stock_qty === 0 && r.pending_qty === 0

function compareUrgency(a, b) {
  const shortA = Math.max(0, a.pending_qty - a.stock_qty)
  const shortB = Math.max(0, b.pending_qty - b.stock_qty)
  if (shortA !== shortB) return shortB - shortA

  const expA = a.expiring_qty > 0
  const expB = b.expiring_qty > 0
  if (expA !== expB) return expA ? -1 : 1
  if (expA && expB) {
    const expDateCmp = (a.nearest_expire ?? '9999-12-31').localeCompare(b.nearest_expire ?? '9999-12-31')
    if (expDateCmp !== 0) return expDateCmp
    if (a.expiring_qty !== b.expiring_qty) return b.expiring_qty - a.expiring_qty
  }

  const hasA = a.stock_qty > 0
  const hasB = b.stock_qty > 0
  if (hasA !== hasB) return hasA ? -1 : 1
  if (a.stock_qty !== b.stock_qty) return b.stock_qty - a.stock_qty

  return nameOf(a).localeCompare(nameOf(b), 'ko')
}

function compareRows(a, b, sortBy, sortDir) {
  if (sortBy === 'urgency') return compareUrgency(a, b)
  const dir = sortDir === 'asc' ? 1 : -1
  if (sortBy === 'nearest_expire') {
    if (!a.nearest_expire && !b.nearest_expire) return nameOf(a).localeCompare(nameOf(b), 'ko')
    if (!a.nearest_expire) return 1
    if (!b.nearest_expire) return -1
    const cmp = a.nearest_expire.localeCompare(b.nearest_expire)
    return cmp !== 0 ? cmp * dir : nameOf(a).localeCompare(nameOf(b), 'ko')
  }
  const diff = (a[sortBy] - b[sortBy]) * dir
  return diff !== 0 ? diff : nameOf(a).localeCompare(nameOf(b), 'ko')
}

function InventoryPage() {
  // 홈/대시보드에서 ?item=253-00, ?filter=expiring|short, ?tab=lots|discards 로 들어올 수 있다
  const [params] = useSearchParams()
  const [rows, setRows] = useState(null)
  const [category, setCategory] = useState('전체')
  const [q, setQ] = useState('')
  const [stockFilter, setStockFilter] = useState(() => FILTER_PARAM[params.get('filter')] ?? '전체')
  const [hideEmpty, setHideEmpty] = useState(true)
  const [sortBy, setSortBy] = useState('urgency')
  const [sortDir, setSortDir] = useState('desc')
  const [selectedKey, setSelectedKey] = useState(() => params.get('item'))
  const [lots, setLots] = useState([])
  const [lotsLoading, setLotsLoading] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [tab, setTab] = useState(() => ({ lots: '입고 로트', discards: '폐기 내역' })[params.get('tab')] ?? '품종별 재고')

  // 탭을 바꿀 때마다 다시 받는다 (입고 로트 탭에서 고친 내용이 보이게)
  useEffect(() => {
    let ignore = false
    setLoadError('')
    getInventory()
      .then((d) => {
        if (!ignore) setRows(d)
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [tab])

  useEffect(() => {
    if (!selectedKey) return
    let ignore = false // 다른 품종을 빨리 누를 때 늦게 온 예전 응답은 버린다
    const [itemCode, kindCode] = selectedKey.split('-')
    setLotsLoading(true)
    getInventoryLots(itemCode, kindCode)
      .then((data) => {
        if (ignore) return
        setLots(data)
        setLotsLoading(false)
      })
      .catch((e) => {
        if (ignore) return
        setLoadError(e.message)
        setLotsLoading(false)
      })
    return () => {
      ignore = true
    }
  }, [selectedKey])

  if (loadError && !rows) return <p role="alert" className="banner banner-red">재고 정보를 불러오지 못했습니다: {loadError}</p>
  if (!rows) return <p>불러오는 중…</p>

  const shortRows = rows.filter(STOCK_FILTERS.부족)
  const expiringRows = rows.filter(STOCK_FILTERS['임박 있음'])
  const inStockRows = rows.filter(STOCK_FILTERS['보유 중'])
  const emptyRows = rows.filter(STOCK_FILTERS['재고 없음'])

  const totalShortQty = shortRows.reduce((sum, r) => sum + (r.pending_qty - r.stock_qty), 0)
  const totalExpiringQty = expiringRows.reduce((sum, r) => sum + r.expiring_qty, 0)
  const totalStockQty = inStockRows.reduce((sum, r) => sum + r.stock_qty, 0)

  const summaryCards = [
    { key: '전체', label: '전체 보기', count: rows.length, sub: `보유 ${inStockRows.length} · 부족 ${shortRows.length}`, tone: 'all' },
    { key: '부족', label: '부족 품종', count: shortRows.length, sub: shortRows.length > 0 ? `총 ${fmt(totalShortQty)}kg 부족` : '부족 없음', tone: shortRows.length > 0 ? 'warn' : 'ok' },
    { key: '임박 있음', label: '임박 품종 (2일 이내)', count: expiringRows.length, sub: expiringRows.length > 0 ? `총 ${fmt(totalExpiringQty)}kg 임박` : '임박 없음', tone: expiringRows.length > 0 ? 'pink' : 'ok' },
    { key: '보유 중', label: '재고 보유 품종', count: inStockRows.length, sub: `총 ${fmt(totalStockQty)}kg`, tone: 'ok' },
    { key: '재고 없음', label: '재고·주문 없음', count: emptyRows.length, sub: '미입고·대기 없음', tone: 'muted' },
  ]

  const query = q.trim()
  const applyHideEmpty = hideEmpty && stockFilter === '전체' && query === ''
  const shown = rows
    .filter(
      (r) =>
        (category === '전체' || r.category === category) &&
        matchesKorean(nameOf(r), query) &&
        STOCK_FILTERS[stockFilter](r) &&
        (!applyHideEmpty || !isEmptyRow(r) || keyOf(r) === selectedKey),
    )
    .sort((a, b) => compareRows(a, b, sortBy, sortDir))

  function toggleSort(column) {
    if (sortBy === column) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))
    } else {
      setSortBy(column)
      setSortDir(column === 'nearest_expire' ? 'asc' : 'desc')
    }
  }

  function sortIndicator(column) {
    if (sortBy !== column) return ''
    return sortDir === 'asc' ? ' ↑' : ' ↓'
  }

  return (
    <div>
      <div className="tabs">
        {['품종별 재고', '입고 로트', '폐기 내역'].map((t) => (
          <button
            key={t}
            type="button"
            className={t === tab ? 'tab is-active' : 'tab'}
            aria-pressed={t === tab}
            onClick={() => {
              setTab(t)
              setSelectedKey(null)
            }}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === '입고 로트' ? (
        <LotsTab />
      ) : tab === '폐기 내역' ? (
        <DiscardsTab />
      ) : (
        <>
          <div className="inv-summary">
            {summaryCards.map((c) => {
              const active = stockFilter === c.key
              return (
                <button
                  key={c.key}
                  type="button"
                  className={`inv-summary-card inv-tone-${c.tone} ${active ? 'is-active' : ''}`}
                  aria-pressed={active}
                  onClick={() => setStockFilter(c.key === '전체' || active ? '전체' : c.key)}
                >
                  <span className="inv-summary-label">{c.label}</span>
                  <strong className="inv-summary-value">{c.count}종</strong>
                  <span className="notice">{c.sub}</span>
                </button>
              )
            })}
          </div>

          <div className="inventory-filters">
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
            {sortBy !== 'urgency' && (
              <button type="button" className="btn btn-sm" onClick={() => setSortBy('urgency')}>
                긴급도순으로
              </button>
            )}
            <label className="inv-hide-empty">
              <input type="checkbox" checked={hideEmpty} onChange={(e) => setHideEmpty(e.target.checked)} /> 재고·주문 없는 품종 숨기기 ({emptyRows.length}종)
            </label>
            <input
              className="input inv-search"
              type="search"
              placeholder="품종명·초성 검색 (예: 감자, ㄱㅈ)"
              aria-label="품종 검색"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>

          {loadError && <p role="alert" className="banner banner-red">{loadError}</p>}

          <div className="table-wrap">
          <table className="table inventory-table">
            <thead>
              <tr>
                <th>품종</th>
                <th>분류</th>
                <th className="num">
                  <button type="button" className="sort-btn" onClick={() => toggleSort('stock_qty')}>
                    재고(kg){sortIndicator('stock_qty')}
                  </button>
                </th>
                <th className="num">
                  <button type="button" className="sort-btn" onClick={() => toggleSort('pending_qty')}>
                    출고 전 주문{sortIndicator('pending_qty')}
                  </button>
                </th>
                <th className="num">
                  <button type="button" className="sort-btn" onClick={() => toggleSort('available_qty')}>
                    쓸 수 있는 재고{sortIndicator('available_qty')}
                  </button>
                </th>
                <th className="num">
                  <button type="button" className="sort-btn" onClick={() => toggleSort('expiring_qty')}>
                    임박(2일 이내){sortIndicator('expiring_qty')}
                  </button>
                </th>
                <th>
                  <button type="button" className="sort-btn" onClick={() => toggleSort('nearest_expire')}>
                    가장 빠른 소비기한{sortIndicator('nearest_expire')}
                  </button>
                </th>
                <th className="num">로트 수</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => {
                const rowKey = keyOf(r)
                const shortage = r.pending_qty - r.stock_qty
                const isSelected = rowKey === selectedKey
                return (
                  <Fragment key={rowKey}>
                    <tr className={`${isSelected ? 'is-selected' : ''} ${shortage > 0 ? 'row-short' : ''}`.trim()}>
                      <td>
                        <button
                          type="button"
                          className="link-btn"
                          aria-expanded={isSelected}
                          onClick={() => setSelectedKey(isSelected ? null : rowKey)}
                        >
                          {nameOf(r)}
                        </button>
                        {shortage > 0 && <span className="badge badge-amber">부족</span>}
                        {r.expiring_qty > 0 && <span className="badge badge-pink">임박</span>}
                        {isEmptyRow(r) && <span className="badge badge-gray">없음</span>}
                      </td>
                      <td>{r.category}</td>
                      <td className={`num ${r.stock_qty === 0 ? 'num-zero' : ''}`}>{fmt(r.stock_qty)}</td>
                      <td className={`num ${r.pending_qty === 0 ? 'num-zero' : ''}`}>{fmt(r.pending_qty)}</td>
                      <td className={`num ${r.available_qty === 0 && shortage <= 0 ? 'num-zero' : ''}`}>
                        {fmt(r.available_qty)}
                        {shortage > 0 && (
                          <>
                            {' '}
                            <span className="badge badge-amber">{fmt(shortage)} 부족</span>
                          </>
                        )}
                      </td>
                      <td className={`num ${r.expiring_qty === 0 ? 'num-zero' : ''}`}>
                        {r.expiring_qty > 0 ? <span className="badge badge-pink">{fmt(r.expiring_qty)}kg</span> : 0}
                      </td>
                      <td className={!r.nearest_expire ? 'num-zero' : ''}>{r.nearest_expire ?? '-'}</td>
                      <td className={`num ${r.lot_count === 0 ? 'num-zero' : ''}`}>{r.lot_count}</td>
                    </tr>
                    {isSelected && (
                      <tr className="lot-inline-row">
                        <td colSpan="8">
                          <div className="lot-inline-head">
                            <strong>{nameOf(r)} 입고 상세</strong>
                            <button type="button" className="btn btn-sm" onClick={() => setTab('입고 로트')}>
                              입고 내역 보기 →
                            </button>
                          </div>
                          {lotsLoading ? (
                            <p className="notice">내역을 불러오는 중…</p>
                          ) : lots.length === 0 ? (
                            <p className="notice">남은 재고가 없습니다</p>
                          ) : (
                            <table className="table">
                              <thead>
                                <tr>
                                  <th>입고일</th>
                                  <th className="num">낙찰가(원/kg)</th>
                                  <th className="num">입고량(kg)</th>
                                  <th className="num">잔량(kg)</th>
                                  <th>소비기한</th>
                                  <th>상태</th>
                                </tr>
                              </thead>
                              <tbody>
                                {lots.map((l) => (
                                  <tr key={l.lot_id} title={l.lot_id}>
                                    <td>{l.auction_date}</td>
                                    <td className="num">{fmt(l.in_price)}</td>
                                    <td className="num">{fmt(l.in_qty)}</td>
                                    <td className="num">{fmt(l.current_qty)}</td>
                                    <td>{l.expire_date}</td>
                                    <td>
                                      {l.days_left <= 2 ? (
                                        <span className="badge badge-pink">임박 D-{l.days_left}</span>
                                      ) : (
                                        `D-${l.days_left}`
                                      )}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
              {shown.length === 0 && (
                <tr>
                  <td colSpan="8">맞는 품종이 없습니다</td>
                </tr>
              )}
            </tbody>
          </table>
          </div>

          <p className="notice">소비기한이 지나면 기준 날짜를 넘길 때 자동 폐기됩니다. 품종을 누르면 아래에 로트 상세가 펼쳐집니다.</p>
        </>
      )}
    </div>
  )
}

export default InventoryPage
