import { api, qs } from './http'

// admin API (실제 백엔드). 모양은 API 명세 그대로. 오류는 http.js 가 Error(message, code, status, …) 로 던진다
const post = (path, body) => api(path, { method: 'POST', body })
const patch = (path, body) => api(path, { method: 'PATCH', body })

// ── 재고·입고 ──
// 29번
export const getInventory = ({ category = '', q = '' } = {}) => api(`/api/admin/inventory${qs({ category, q })}`)
// 30번
export const getInventoryLots = (itemCode, kindCode) => api(`/api/admin/inventory/${itemCode}/${kindCode}`)
// 27번
// discarded = true 면 폐기된 건만, 기간은 폐기일 기준
export const getLots = ({ from = '', to = '', remaining = false, discarded = false } = {}) =>
  api(`/api/admin/lots${qs({ from, to, remaining: remaining ? 'true' : '', discarded: discarded ? 'true' : '' })}`)
// 28번
export const updateLotExpire = (lotId, expireDate) => patch(`/api/admin/lots/${lotId}`, { expire_date: expireDate })
// 26번. 400 이면 err.errors = [{ row, message }], 409 LOT_DUPLICATE 면 err.duplicates → confirm=true 로 다시 보낸다
export function uploadLots(file, confirm = false) {
  const form = new FormData()
  form.append('file', file)
  return post(`/api/admin/lots/upload${qs({ confirm: confirm ? 'true' : '' })}`, form)
}

// ── 알림·대시보드·예측 ──
// 35번
export const getAlerts = (type = '') => api(`/api/admin/alerts${qs({ type })}`)
// 36번
export const confirmPriceAlert = (payload) => post('/api/admin/alerts/price/confirm', payload)
// 40번
export const getDashboard = ({ unit = 'week', group = 'category' } = {}) =>
  api(`/api/admin/dashboard${qs({ unit, group })}`)
// 37번
export const getSalesForecast = ({ itemCode = '', kindCode = '' } = {}) =>
  api(`/api/admin/forecasts/sales${qs({ item_code: itemCode, kind_code: kindCode })}`)
// 38번
export const getPriceForecast = (category = '') => api(`/api/admin/forecasts/prices${qs({ category })}`)
// 39번
export const getRecommendations = (category = '') => api(`/api/admin/recommendations${qs({ category })}`)

// ── 주문 ──
// 22번
export const getOrders = ({ from = '', to = '', clientId = '', status = '' } = {}) =>
  api(`/api/admin/orders${qs({ from, to, client_id: clientId, status })}`)
// 23번
export const getOrder = (orderId) => api(`/api/admin/orders/${orderId}`)
// 24번
export const shipOrder = (orderId) => post(`/api/admin/orders/${orderId}/ship`)
// 25번
export const cancelOrder = (orderId) => post(`/api/admin/orders/${orderId}/cancel`)

// ── 거래처 ──
// 9번
export const getClients = () => api('/api/admin/clients')
// 10번
export const createClient = (client) => post('/api/admin/clients', client)
// 11번 (바꿀 칸만)
export const updateClient = (clientId, changes) => patch(`/api/admin/clients/${clientId}`, changes)
// 12번
export const resetClientPassword = (clientId, newPassword) =>
  api(`/api/admin/clients/${clientId}/password`, { method: 'PUT', body: { new_password: newPassword } })

// ── 가격 계약 ──
// 16번
export const getContracts = ({ clientId = '', status = '', date = '' } = {}) =>
  api(`/api/admin/contracts${qs({ client_id: clientId, status, date })}`)
// 17번 (수정 기록까지 모든 줄, 오늘 적용 줄은 current)
export const getContract = (contractId) => api(`/api/admin/contracts/${contractId}`)
// 18번. changes = [{ item_code, kind_code, unit_price | remove | add }]
export const updateDraftLines = (contractId, changes) => patch(`/api/admin/contracts/${contractId}/lines`, { lines: changes })
// 19번
export const confirmContract = (contractId) => post(`/api/admin/contracts/${contractId}/confirm`)
// 43번
export const getCandidates = (contractId) => api(`/api/admin/contracts/${contractId}/candidates`)
// 20번. { item_code, kind_code, unit_price?, is_active?, reason }
export const changeContract = (contractId, change) => post(`/api/admin/contracts/${contractId}/changes`, change)
// 21번. { item_code, kind_code, reason }
export const addToAllContracts = (item) => post('/api/admin/contracts/current/items', item)
// 42번 (from 기본값은 서버가 정한다)
export const getPriceHistory = (itemCode, kindCode, { from = '', to = '' } = {}) =>
  api(`/api/admin/products/${itemCode}/${kindCode}/prices${qs({ from, to })}`)

// ── 품종 추가 요청 ──
// 54번: 목록 (status 비우면 전체, 처리 전 먼저)
export const getItemRequests = (status = '') => api(`/api/admin/item-requests${qs({ status })}`)
// 54번: 처리 { action: '반영'|'거절', reply } — 반영하면 그 거래처의 진행 중 계약에 품종이 들어간다
export const decideItemRequest = (requestId, decision) => post(`/api/admin/item-requests/${requestId}/decision`, decision)
