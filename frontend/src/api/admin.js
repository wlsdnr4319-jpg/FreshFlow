import { bufferRates, clients, clientShares, contractChanges, contractItemKeys, contracts, dashboardSummary, fixedAlerts, lots, orders, priceForecast, products, salesForecast, weeklySales } from '../mocks/adminData'
import { keyOf } from '../utils/format'

const TODAY = '2026-10-30' // 기준 날짜 (가짜)

// shortcut: 가짜 데이터로 서버 계산을 흉내 낸다. 로그인 연결 단계에서 axios 호출로 바꾼다 (모양은 API 명세 그대로)

const daysLeft = (date) => Math.round((new Date(date) - new Date(TODAY)) / 86400000)
// 소비기한 안이고 남은 양이 있는 로트
const liveLots = (p) =>
  lots.filter(
    (l) => keyOf(l) === keyOf(p) && l.current_qty > 0 && l.expire_date >= TODAY,
  )
const sum = (list) => list.reduce((s, l) => s + l.current_qty, 0)

// 출고 전(접수) 주문 수량 합계
const pendingOf = (p) =>
  orders
    .filter((o) => o.status === '접수')
    .flatMap((o) => o.lines)
    .filter((l) => keyOf(l) === keyOf(p))
    .reduce((s, l) => s + l.qty, 0)

// API 29번
export async function getInventory() {
  return products.map((p) => {
    const mine = liveLots(p)
    const stock = sum(mine)
    const pending = pendingOf(p)
    return {
      ...p,
      stock_qty: stock,
      pending_qty: pending,
      available_qty: Math.max(stock - pending, 0),
      expiring_qty: sum(mine.filter((l) => daysLeft(l.expire_date) <= 2)),
      lot_count: mine.length,
      nearest_expire: mine.map((l) => l.expire_date).sort()[0] ?? null,
    }
  })
}

// API 30번 (소비기한 이른 순)
export async function getInventoryLots(itemCode, kindCode) {
  return liveLots({ item_code: itemCode, kind_code: kindCode })
    .map((l) => ({
      lot_id: l.lot_id,
      auction_date: l.auction_date,
      in_qty: l.in_qty,
      expire_date: l.expire_date,
      days_left: daysLeft(l.expire_date),
      current_qty: l.current_qty,
      in_price: l.in_price,
    }))
    .sort((a, b) => a.expire_date.localeCompare(b.expire_date))
}


const productOf = (l) => products.find((p) => keyOf(p) === keyOf(l))

// API 27번 (값을 비우면 걸러내지 않는다, 최근 입고 먼저)
export async function getLots({ from = '', to = '', remaining = false } = {}) {
  return lots
    .filter(
      (l) =>
        (!from || l.auction_date >= from) &&
        (!to || l.auction_date <= to) &&
        (!remaining || l.current_qty > 0),
    )
    .map((l) => {
      const p = productOf(l)
      return {
        ...l,
        item_name: p.item_name,
        kind_name: p.kind_name,
        discarded_qty: l.discarded_qty ?? 0,
        discarded_date: l.discarded_date ?? null,
      }
    })
    .sort((a, b) => b.auction_date.localeCompare(a.auction_date))
}

// API 28번 (소비기한만 고친다)
export async function updateLotExpire(lotId, expireDate) {
  const lot = lots.find((l) => l.lot_id === lotId)
  if (!lot) throw new Error('없는 입고 건입니다') // 실제 API는 404
  if (lot.discarded_qty) throw new Error('이미 폐기한 입고 건입니다') // 실제 API는 400
  if (expireDate < lot.auction_date) throw new Error('소비기한은 입고일보다 앞일 수 없습니다') // 400
  lot.expire_date = expireDate
  return lot
}

const isPositiveInt = (s) => /^[1-9]\d*$/.test(s ?? '')
// 2026-02-30 같은 없는 날짜는 다음 달로 넘어가서 원래 글자와 달라진다
const isDate = (s) => !Number.isNaN(Date.parse(s)) && new Date(s).toISOString().slice(0, 10) === s
const addDays = (date, n) => {
  const d = new Date(date) // 'YYYY-MM-DD' 는 UTC 자정으로 읽힌다
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

// API 26번
// shortcut: 서버가 할 CSV 검사·같은 낙찰 확인(409)을 브라우저에서 흉내 낸다 (따옴표 든 칸은 못 읽음). axios 로 바꿀 때 지운다
export async function uploadLots(file, confirm = false) {
  const lines = (await file.text()).trim().split(/\r?\n/).slice(1) // 첫 줄은 제목
  if (lines.length === 0) throw new Error('입고할 줄이 없습니다')

  const errors = []
  const duplicates = [] // 이미 입고된 건과 네 값이 같은 줄
  const rows = lines.map((line, i) => {
    const row = i + 2 // 파일 줄 번호 (제목 = 1)
    const [item_code, kind_code, auction_date, in_qty, in_price] = line.split(',').map((s) => s.trim())
    const p = products.find((it) => it.item_code === item_code && it.kind_code === kind_code)
    if (!p) errors.push({ row, message: `없는 품종 코드 (${item_code}/${kind_code})` })
    if (!isDate(auction_date)) errors.push({ row, message: '경매일 형식이 틀렸습니다 (YYYY-MM-DD)' })
    else if (auction_date > TODAY) errors.push({ row, message: '경매일이 기준 날짜보다 뒤입니다' })
    if (!isPositiveInt(in_qty)) errors.push({ row, message: '입고량은 1 이상 정수여야 합니다' })
    if (!isPositiveInt(in_price)) errors.push({ row, message: '낙찰가는 1 이상 정수여야 합니다' })
    // 품종·경매일·입고량·낙찰가가 모두 같으면 같은 파일을 또 올렸을 수 있다 (파일 안 같은 줄은 진짜 낙찰일 수 있어 막지 않음)
    const same = lots.find(
      (l) =>
        l.item_code === item_code && l.kind_code === kind_code && l.auction_date === auction_date &&
        l.in_qty === Number(in_qty) && l.in_price === Number(in_price),
    )
    if (same) duplicates.push({ row, lot_id: same.lot_id })
    return { p, auction_date, in_qty: Number(in_qty), in_price: Number(in_price) }
  })
  // 한 줄이라도 틀리면 아무것도 저장하지 않는다
  if (errors.length) throw Object.assign(new Error('CSV에 오류가 있습니다'), { errors })

  // 400 오류가 없을 때만 묻는다. confirm=true 로 다시 보내면 그대로 저장
  if (duplicates.length && !confirm)
    throw Object.assign(new Error('이미 입고된 것과 같은 줄이 있습니다'), { code: 'LOT_DUPLICATE', duplicates })

  const lotIds = rows.map(({ p, auction_date, in_qty, in_price }) => {
    const sameDay = lots.filter((l) => l.auction_date === auction_date)
    const seq = Math.max(0, ...sameDay.map((l) => Number(l.lot_id.slice(-6)))) + 1
    const lot_id = `LOT-${auction_date.replaceAll('-', '')}-${String(seq).padStart(6, '0')}`
    lots.push({
      lot_id,
      item_code: p.item_code,
      kind_code: p.kind_code,
      auction_date,
      expire_date: addDays(auction_date, p.shelf_days),
      in_qty,
      in_price,
      current_qty: in_qty,
    })
    return lot_id
  })
  return { saved: lotIds.length, lot_ids: lotIds }
}

const itemOf = ({ item_code, kind_code, item_name, kind_name }) => ({ item_code, kind_code, item_name, kind_name })
// 소비기한이 0~2일 남고 남은 양이 있는 로트
const expiringLots = () =>
  lots.filter((l) => l.current_qty > 0 && l.expire_date >= TODAY && daysLeft(l.expire_date) <= 2)

// API 35번 (type 을 비우면 다섯 종류 모두)
export async function getAlerts(type = '') {
  const expiry = expiringLots().map((l) => ({
    type: 'expiry',
    lot_id: l.lot_id,
    ...itemOf(productOf(l)),
    expire_date: l.expire_date,
    days_left: daysLeft(l.expire_date),
    current_qty: l.current_qty,
  }))
  const stock = (await getInventory())
    .filter((r) => r.pending_qty > r.stock_qty)
    .map((r) => ({ type: 'stock', ...itemOf(r), available_qty: r.stock_qty, need_qty: r.pending_qty - r.stock_qty }))
  const all = [...expiry, ...stock, ...fixedAlerts]
  return type ? all.filter((a) => a.type === type) : all
}

// shortcut: 주를 월요일이 속한 달에 통째로 넣는다 (두 달에 걸친 주도 나누지 않음). 실제 API는 날짜별로 합친다
const toMonth = (period) => `${period.slice(0, 8)}01`

// 기간·key 가 같은 줄을 합친다 (월별로 묶을 때, 거래처별로 묶을 때)
const sumRows = (rows, periodOf = (p) => p) => {
  const out = new Map()
  for (const r of rows) {
    const period = periodOf(r.period)
    const id = `${period}|${r.key}`
    const prev = out.get(id) ?? { ...r, period, sold_qty: 0, sales_amount: 0 }
    out.set(id, { ...prev, sold_qty: prev.sold_qty + r.sold_qty, sales_amount: prev.sales_amount + r.sales_amount })
  }
  return [...out.values()]
}

// API 40번 (기간은 가짜 데이터 전체, group 은 category·client)
export async function getDashboard({ unit = 'week', group = 'category', clientId = '' } = {}) {
  const picked = clientShares.filter((c) => !clientId || c.client_id === clientId)
  if (clientId && !picked.length) throw new Error('거래처를 찾을 수 없습니다') // 실제 API 는 404
  // 거래처가 걸리면 분류별 판매를 거래처 몫으로 나눈다 (가짜 판매에 거래처 열이 없어서)
  const rows =
    clientId || group === 'client'
      ? picked.flatMap((c) =>
          weeklySales.map((r) => ({
            ...r,
            ...(group === 'client' && { key: c.client_id, name: c.name }),
            sold_qty: Math.round(r.sold_qty * c.share[r.key]),
            sales_amount: Math.round(r.sales_amount * c.share[r.key]),
          })),
        )
      : weeklySales
  return {
    summary: { ...dashboardSummary, expiring_lots: expiringLots().length },
    sales: sumRows(rows, unit === 'month' ? toMonth : undefined),
    clients: clientShares.map(({ client_id, name, share }) => ({
      client_id,
      name,
      sales_amount: weeklySales.reduce((sum, r) => sum + Math.round(r.sales_amount * share[r.key]), 0),
    })),
  }
}

// 주문 기록이 28일보다 짧아 예측에서 빠진 거래처 (알림 가짜 데이터와 같은 것을 쓴다)
const unpredictableClients = () =>
  fixedAlerts
    .filter((a) => a.type === 'forecast')
    .map((a) => ({ client_id: a.client_id, name: a.client_name, record_days: a.record_days }))

// API 37번 (품종을 비우면 모든 품종)
export async function getSalesForecast({ itemCode = '', kindCode = '' } = {}) {
  return {
    base_date: TODAY,
    unpredictable_clients: unpredictableClients(),
    rows: salesForecast.filter(
      (r) => (!itemCode || r.item_code === itemCode) && (!kindCode || r.kind_code === kindCode),
    ),
  }
}

const inCategory = (category) => (r) => !category || productOf(r).category === category

// API 38번
export async function getPriceForecast(category = '') {
  return {
    base_date: TODAY,
    rows: priceForecast.filter(inCategory(category)).map((r) => ({
      ...itemOf(productOf(r)),
      ...r,
      change_rate: Math.round((r.pred_price / r.today_price - 1) * 10000) / 10000,
    })),
  }
}

const COVER_DAYS = 1 // 다음 구매까지 일수 (경매 매일, 당일 입고)
const SAFETY_RATE = 0.05

// API 39번
export async function getRecommendations(category = '') {
  const until = addDays(TODAY, COVER_DAYS)
  const rows = products.filter(inCategory(category)).map((p) => {
    const mine = liveLots(p)
    const pending = pendingOf(p)
    const endingToday = sum(mine.filter((l) => l.expire_date === TODAY))
    // 출고 전 주문이 오늘까지인 로트를 먼저 가져가고 남는 양만 뺀다. 음수도 그대로 둔다 (그만큼 더 산다)
    const available = sum(mine) - pending - Math.max(0, endingToday - pending)
    const pred = salesForecast
      .filter((r) => keyOf(r) === keyOf(p) && r.target_date > TODAY && r.target_date <= until)
      .reduce((s, r) => s + r.pred_qty, 0)
    const predQty = Math.round(pred * 10) / 10
    const safety = Math.ceil(predQty * SAFETY_RATE - 1e-9) // 60 × 0.05 = 3.0000000000000004 같은 오차로 1kg 더 올리지 않게
    return {
      ...itemOf(p),
      pred_qty: predQty,
      available_qty: available,
      safety_qty: safety,
      recommend_qty: Math.max(0, Math.ceil(predQty + safety - available)),
    }
  })
  return {
    base_date: TODAY,
    cover_days: COVER_DAYS,
    safety_rate: SAFETY_RATE,
    excluded_clients: unpredictableClients().map((c) => c.client_id),
    rows,
  }
}

const isShort = (line) => line.qty > sum(liveLots(line))

// 소비기한 이른 로트부터 qty 만큼 고른다 (REQ-23). 재고가 모자라면 있는 만큼만
const pickLots = (line) => {
  let left = line.qty
  return liveLots(line)
    .sort((a, b) => a.expire_date.localeCompare(b.expire_date))
    .map((lot) => {
      const qty = Math.min(left, lot.current_qty)
      left -= qty
      return { lot, qty }
    })
    .filter((p) => p.qty > 0)
}

// 줄 금액·품종 이름과 총금액을 붙인다
const withAmount = (o) => {
  const lines = o.lines.map((l) => ({ ...l, ...itemOf(productOf(l)), amount: l.qty * l.unit_price }))
  return { ...o, lines, total_amount: lines.reduce((s, l) => s + l.amount, 0) }
}

const findOrder = (orderId) => {
  const order = orders.find((o) => o.order_id === orderId)
  if (!order) throw new Error('없는 주문입니다') // 실제 API는 404
  return order
}

// API 22번 (값을 비우면 걸러내지 않음). 주문 번호에 날짜가 있어서 번호 늦은 순 = 주문일 늦은 순
export async function getOrders({ from = '', to = '', clientId = '', status = '' } = {}) {
  return orders
    .filter(
      (o) =>
        (!from || o.order_date >= from) &&
        (!to || o.order_date <= to) &&
        (!clientId || o.client_id === clientId) &&
        (!status || o.status === status),
    )
    .map((o) => {
      const { lines, ...rest } = withAmount(o)
      return { ...rest, line_count: lines.length, short: o.status === '접수' && o.lines.some(isShort) }
    })
    .sort((a, b) => b.order_id.localeCompare(a.order_id))
}

// API 23번. 줄마다 재고·모자란 양·출고하면 줄일 로트 미리보기 (저장하지 않음)
export async function getOrder(orderId) {
  const o = withAmount(findOrder(orderId))
  return {
    ...o,
    lines: o.lines.map((l) => {
      const stock = sum(liveLots(l))
      return {
        ...l,
        stock_qty: stock,
        short: l.qty > stock,
        short_qty: Math.max(0, l.qty - stock),
        picks: pickLots(l).map(({ lot, qty }) => ({ lot_id: lot.lot_id, expire_date: lot.expire_date, qty })),
      }
    }),
  }
}

// API 24번. 한 줄이라도 모자라면 아무것도 바꾸지 않는다 (나눠 출고 없음)
export async function shipOrder(orderId) {
  const order = findOrder(orderId)
  if (order.status === '취소') throw new Error('취소된 주문은 출고할 수 없습니다') // 실제 API는 409
  if (order.status === '출고') return { order_id: orderId, status: '출고', shipped_date: order.shipped_date, picked: [] } // 재고를 다시 줄이지 않는다
  if (order.lines.some(isShort)) throw new Error('재고가 부족해 주문을 출고할 수 없습니다') // 409 INSUFFICIENT_STOCK
  const picked = order.lines.flatMap((l) =>
    pickLots(l).map(({ lot, qty }) => {
      lot.current_qty -= qty
      return { item_code: l.item_code, kind_code: l.kind_code, lot_id: lot.lot_id, qty }
    }),
  )
  order.status = '출고'
  order.shipped_date = TODAY
  return { order_id: orderId, status: '출고', shipped_date: TODAY, picked }
}

// API 25번. 접수일 때만 취소, 이미 취소면 그대로
export async function cancelOrder(orderId) {
  const order = findOrder(orderId)
  if (order.status === '출고') throw new Error('출고된 주문은 취소할 수 없습니다') // 실제 API는 409
  order.status = '취소'
  return { order_id: orderId, status: '취소' }
}

const BASE_MARGIN = 0.25 // 기본 수익률 (shortcut: 설정 API 13번 가짜가 생기면 거기서 읽는다)

const findClient = (clientId) => {
  const client = clients.find((c) => c.client_id === clientId)
  if (!client) throw new Error('없는 거래처입니다') // 실제 API는 404
  return client
}

// API 9번
export async function getClients() {
  return clients.map((c) => ({
    ...c,
    applied_margin: Math.round((BASE_MARGIN + c.margin_adj) * 10000) / 10000, // 0.25 + 0.03 = 0.28000000000000003 방지
    record_days: c.first_order_date ? Math.round((new Date(TODAY) - new Date(c.first_order_date)) / 86400000) : 0,
    order_count: orders.filter((o) => o.client_id === c.client_id && o.status !== '취소').length,
  }))
}

// API 10번. 아이디가 겹치면 409. 비밀번호는 저장하지 않는다 (실제 서버는 bcrypt 해시만 저장)
export async function createClient({ name, manager, phone, address, login_id, margin_adj }) {
  if (clients.some((c) => c.login_id === login_id)) throw new Error('이미 쓰는 아이디입니다') // 409 LOGIN_ID_EXISTS
  const client_id = `CL-${String(clients.length + 1).padStart(3, '0')}`
  const client = { client_id, name, manager, phone, address, login_id, margin_adj, active: 1, created_date: TODAY, first_order_date: null }
  clients.push(client)
  // shortcut: 가짜 계약이 아직 없어 초안 번호만 만든다. 가격 계약 화면(SCR-06) 단계에서 초안도 만든다
  return { ...client, contract_id: `CT-${TODAY.replaceAll('-', '')}-${client_id.replace('-', '')}` }
}

// API 11번. 바꿀 칸만 받는다
export async function updateClient(clientId, changes) {
  const client = findClient(clientId)
  Object.assign(client, changes)
  return { ...client }
}

// API 12번. 응답 204 (가짜는 저장하지 않는다)
export async function resetClientPassword(clientId, newPassword) {
  findClient(clientId)
  if (!newPassword) throw new Error('새 비밀번호를 입력하세요') // 400
}

const MIN_MARGIN = 0.1 // 최소 수익률 (shortcut: 설정 API 13번 가짜가 생기면 거기서 읽는다)
const round10 = (n) => Math.round(n / 10) * 10
const marginOf = (clientId) => Math.round((BASE_MARGIN + findClient(clientId).margin_adj) * 10000) / 10000

// 추천가와 근거 (REQ-11). 모델을 안 쓰는 품종은 P̂2 자리에 P7 을 쓴다
// shortcut: P7(최근 7일 평균) 대신 오늘 경락가를 쓴다. 경락가 이력(42번) 가짜를 만들 때 평균으로 바꾼다
function suggest(p, margin) {
  const f = priceForecast.find((r) => keyOf(r) === keyOf(p))
  const p7 = f.today_price
  const p2 = f.use_model ? f.pred_price : null
  const hat = p2 ?? p7
  const b = bufferRates[keyOf(p)]
  return {
    recent_price: p7,
    pred_price: p2,
    buffer_rate: b,
    base_cost: Math.round((p7 + hat) / 2),
    suggested_price: round10(Math.max(((p7 + hat * (1 + b)) / 2) * (1 + margin), Math.max(p7, hat) * (1 + MIN_MARGIN))),
    volatile: f.volatile,
  }
}

// 계약 줄. 처음에 한 번 만든다: 계약마다 시작일 줄(계약가 = 추천가), 그 뒤 바꾼 기록은 직전 줄을 복사해 더한다
const contractLines = contracts.flatMap((c) =>
  products
    .filter((p) => contractItemKeys.includes(keyOf(p)))
    .map((p) => {
      const s = suggest(p, marginOf(c.client_id))
      return { contract_id: c.contract_id, item_code: p.item_code, kind_code: p.kind_code, valid_from: c.start_date, ...s, unit_price: s.suggested_price, is_active: 1, reason: null, changed_by: null }
    }),
)
contractChanges.forEach((ch) => {
  const prev = contractLines.filter((l) => l.contract_id === ch.contract_id && keyOf(l) === keyOf(ch)).at(-1)
  contractLines.push({ ...prev, ...ch })
})

const findContract = (contractId) => {
  const contract = contracts.find((c) => c.contract_id === contractId)
  if (!contract) throw new Error('없는 계약입니다') // 실제 API는 404
  return contract
}

// API 16번 (값을 비우면 걸러내지 않음). date 를 주면 그날 기간 안인 계약
export async function getContracts({ clientId = '', status = '', date = '' } = {}) {
  return contracts
    .filter(
      (c) =>
        (!clientId || c.client_id === clientId) &&
        (!status || c.status === status) &&
        (!date || (c.start_date <= date && date <= c.end_date)),
    )
    .map((c) => ({ ...c, client_name: findClient(c.client_id).name }))
}

// API 17번. 수정 기록까지 모든 줄 (품종·적용일 순). 오늘(초안은 시작일) 적용되는 줄이 current
export async function getContract(contractId) {
  const c = findContract(contractId)
  const asOf = c.status === '초안' && c.start_date > TODAY ? c.start_date : TODAY
  const inPeriod = c.start_date <= asOf && asOf <= c.end_date
  const mine = contractLines
    .filter((l) => l.contract_id === contractId)
    .sort((a, b) => keyOf(a).localeCompare(keyOf(b)) || a.valid_from.localeCompare(b.valid_from))
  // 품종마다 asOf 까지 적용된 줄 중 가장 늦은 줄
  const isCurrent = (l) => inPeriod && l === mine.filter((x) => keyOf(x) === keyOf(l) && x.valid_from <= asOf).at(-1)
  return {
    ...c,
    client_name: findClient(c.client_id).name,
    margin: marginOf(c.client_id),
    lines: mine.map((l) => ({ ...itemOf(productOf(l)), ...l, current: isCurrent(l) })),
  }
}

// API 18번. 초안만 고친다. unit_price 바꾸기 / remove 줄 빼기 / add 품종 넣기 (계약가를 비우면 추천가)
export async function updateDraftLines(contractId, changes) {
  const c = findContract(contractId)
  if (c.status !== '초안') throw new Error('확정된 계약은 고칠 수 없습니다') // 409
  for (const ch of changes) {
    const i = contractLines.findIndex((l) => l.contract_id === contractId && keyOf(l) === keyOf(ch))
    if (ch.remove) {
      if (i >= 0) contractLines.splice(i, 1) // 초안은 주문에 쓰인 적이 없어 기록 없이 지운다
    } else if (ch.add) {
      if (i >= 0) throw new Error('이미 초안에 있는 품종입니다') // 400 DUPLICATE_ITEM
      const p = productOf(ch)
      if (!p) throw new Error('판매할 수 없는 품종입니다') // 400 NOT_IN_CONTRACT
      const s = suggest(p, marginOf(c.client_id))
      contractLines.push({ contract_id: contractId, item_code: p.item_code, kind_code: p.kind_code, valid_from: c.start_date, ...s, unit_price: ch.unit_price ?? s.suggested_price, is_active: 1, reason: null, changed_by: null })
    } else {
      if (i < 0) throw new Error('초안에 없는 품종입니다') // 400 NOT_IN_CONTRACT
      if (!(ch.unit_price > 0)) throw new Error('계약가는 0보다 커야 합니다') // 400
      contractLines[i].unit_price = ch.unit_price
    }
  }
  return getContract(contractId)
}

// API 19번. 이미 확정이면 그대로 돌려준다
export async function confirmContract(contractId) {
  const c = findContract(contractId)
  if (c.status === '확정') return getContract(contractId)
  if (!contractLines.some((l) => l.contract_id === contractId)) throw new Error('품종이 하나도 없어 확정할 수 없습니다') // 400
  if (findClient(c.client_id).active === 0) throw new Error('사용 중지한 거래처는 확정할 수 없습니다') // 400
  c.status = '확정'
  c.confirmed_by = 'AD-001' // shortcut: 실제 서버는 토큰의 account_id
  c.confirmed_at = `${TODAY} 09:00:00`
  return getContract(contractId)
}

// API 43번. 오늘 판매 가능한 품종 중 이 계약에서 판매 중이 아닌 것 (판매 중단한 품종은 stopped: true → 화면에서 '재개')
// 판매 가능 = 소비기한 안 재고가 있거나 최근 7일 안에 경락가가 있음
// shortcut: 가짜 경락가(priceForecast)는 모두 오늘 값이라, 거기 있는 품종은 다 판매 가능으로 본다
export async function getCandidates(contractId) {
  const detail = await getContract(contractId)
  const now = detail.lines.filter((l) => l.current)
  const selling = now.filter((l) => l.is_active === 1).map(keyOf)
  const stopped = now.filter((l) => l.is_active === 0).map(keyOf)
  return products
    .filter((p) => priceForecast.some((f) => keyOf(f) === keyOf(p)) && !selling.includes(keyOf(p)))
    .map((p) => ({ ...itemOf(p), ...suggest(p, detail.margin), stopped: stopped.includes(keyOf(p)) }))
}

// 이 계약에서 그 품종의 오늘까지 가장 늦은 줄 (없으면 undefined)
const latestLine = (contractId, key) =>
  contractLines
    .filter((l) => l.contract_id === contractId && keyOf(l) === keyOf(key) && l.valid_from <= TODAY)
    .sort((a, b) => a.valid_from.localeCompare(b.valid_from))
    .at(-1)

// API 20번. 기간 안의 확정 계약에 오늘 날짜 새 줄을 더한다 (같은 품종 오늘 줄이 있으면 덮어쓴다)
// 판매 중 → 가격 변경 또는 중단 / 중단 → 재개 / 없음 → 추가. 재개·추가는 추천 근거를 오늘 기준으로 다시 계산
// shortcut: '오늘보다 뒤에 적용되는 줄만 있는 품종 409' 는 가짜 데이터에 그런 줄이 없어 뺐다
export async function changeContract(contractId, { item_code, kind_code, unit_price, is_active, reason }) {
  const c = findContract(contractId)
  if (c.status !== '확정' || TODAY < c.start_date || c.end_date < TODAY) throw new Error('기간 안의 확정 계약만 고칠 수 있습니다') // 409 CONTRACT_STATE
  if (!reason?.trim()) throw new Error('사유를 적어 주세요') // 400
  if (unit_price != null && is_active === 0) throw new Error('가격과 판매 중단을 같이 보낼 수 없습니다') // 400 BAD_REQUEST
  const key = { item_code, kind_code }
  const prev = latestLine(contractId, key)
  let line
  if (prev?.is_active === 1) {
    if (is_active === 0) line = { ...prev, is_active: 0 }
    else if (unit_price > 0) line = { ...prev, unit_price }
    else throw new Error('바꿀 계약가를 적어 주세요') // 400 BAD_REQUEST
  } else {
    if (is_active === 0) throw new Error('판매 중이 아닌 품종은 중단할 수 없습니다') // 400 NOT_IN_CONTRACT
    const p = productOf(key)
    if (!p || !priceForecast.some((f) => keyOf(f) === keyOf(p))) throw new Error('판매할 수 없는 품종입니다') // 400 NOT_IN_CONTRACT
    const s = suggest(p, marginOf(c.client_id))
    line = { contract_id: contractId, ...key, ...s, unit_price: unit_price ?? s.suggested_price, is_active: 1 }
  }
  Object.assign(line, { valid_from: TODAY, reason: reason.trim(), changed_by: 'AD-001' }) // shortcut: 실제는 토큰의 account_id
  const same = contractLines.findIndex((l) => l.contract_id === contractId && keyOf(l) === keyOf(key) && l.valid_from === TODAY)
  if (same >= 0) contractLines[same] = line
  else contractLines.push(line)
  return { ...itemOf(productOf(key)), ...line }
}

// API 21번. 오늘 유효한 확정 계약 전부(사용 중인 거래처)에 한 품종을 넣는다. 계약마다 20번 기준으로 판단
// 판매 중 → 건너뜀 / 중단 → 재개 / 없음 → 추가. 계약가는 거래처별 추천가
export async function addToAllContracts({ item_code, kind_code, reason }) {
  if (!reason?.trim()) throw new Error('사유를 적어 주세요') // 400
  const key = { item_code, kind_code }
  const p = productOf(key)
  if (!p || !priceForecast.some((f) => keyOf(f) === keyOf(p))) throw new Error('판매할 수 없는 품종입니다') // 400 NOT_IN_CONTRACT
  const targets = contracts.filter(
    (c) => c.status === '확정' && c.start_date <= TODAY && TODAY <= c.end_date && findClient(c.client_id).active !== 0,
  )
  const added = []
  const skipped = []
  for (const c of targets) {
    const prev = latestLine(c.contract_id, key)
    if (prev?.is_active === 1) {
      skipped.push({ contract_id: c.contract_id, reason: '이미 판매 중' })
      continue
    }
    const line = await changeContract(c.contract_id, { ...key, reason })
    added.push({ contract_id: c.contract_id, unit_price: line.unit_price, resumed: prev?.is_active === 0 })
  }
  return { added, skipped } // shortcut: 실제는 한 트랜잭션. 가짜는 실패할 검사를 앞에서 다 해서 되돌릴 일이 없다
}

// 가짜 경락가 이력: 오늘 시세(priceForecast.today_price)를 중심으로 요일마다 출렁이고, 주마다 조금씩 오른다
// shortcut: 마스터.csv 대신 만든 값. 진짜 API 를 붙이면 지운다
const WAVE = [0, 2, 1, -1, -2, -1, 1]
const daysBetween = (a, b) => Math.round((new Date(b) - new Date(a)) / 86400000)
const avg = (list) => (list.length ? Math.round(list.reduce((s, p) => s + p.price, 0) / list.length) : null)

// API 42번. from 기본값 = to 의 29일 전 (30일), to 는 오늘보다 늦으면 오늘로 자른다
export async function getPriceHistory(itemCode, kindCode, { from = '', to = TODAY } = {}) {
  const f = priceForecast.find((r) => keyOf(r) === keyOf({ item_code: itemCode, kind_code: kindCode }))
  if (!f) throw new Error('경락가 기록이 없는 품종입니다') // 404
  const end = to > TODAY ? TODAY : to
  const start = from || addDays(end, -29)
  const step = round10(f.today_price * (f.volatile ? 0.05 : 0.02)) // 변동 큼 품종은 더 크게 출렁인다
  const prices = []
  for (let d = start; d <= end; d = addDays(d, 1)) {
    if (new Date(d).getUTCDay() === 0) continue // 일요일은 경매 없음
    const back = daysBetween(d, end)
    prices.push({ price_date: d, price: round10(f.today_price + step * (WAVE[back % 7] - Math.floor(back / 7))) })
  }
  const within = (n) => prices.filter((p) => daysBetween(p.price_date, end) < n)
  return {
    item_code: itemCode,
    kind_code: kindCode,
    market: '가락도매', // shortcut: 품종마다 시장이 다르지만 가짜 데이터엔 시장 칸이 없다
    p7: avg(within(7)) ?? prices.at(-1)?.price ?? null,
    p3: avg(within(3)),
    prices,
  }
}