import { api, apiBlob, qs } from './http'

// user(거래처) API (실제 백엔드). 모양은 API 명세 그대로

// 3번: 내 계약 품목·계약가
export const getContract = () => api('/api/user/contract')

// 4번: lines = [{ item_code, kind_code, qty }]
export const createOrder = (lines) => api('/api/user/orders', { method: 'POST', body: { lines } })

// 5번 (값을 비우면 걸러내지 않는다)
export const getOrders = ({ from = '', to = '', status = '' } = {}) => api(`/api/user/orders${qs({ from, to, status })}`)

// 6번: 주문 상세 { order_id, status, total_amount, lines: [{ item_code, kind_code, item_name, kind_name, qty, unit_price, amount }] }
export const getOrder = (orderId) => api(`/api/user/orders/${orderId}`)

// 7번: 주문서 PDF 다운로드
export const downloadOrderPdf = (orderId) => apiBlob(`/api/user/orders/${orderId}/pdf`)

// 8번
export const cancelOrder = (orderId) => api(`/api/user/orders/${orderId}/cancel`, { method: 'POST' })

// 46번: 내 계약 목록 (확정한 것, 최근부터) [{ contract_id, start_date, end_date, state: '진행 중'|'종료'|'예정', item_count }]
export const getMyContracts = () => api('/api/user/contracts')

// 47번: 계약 상세 { ..., as_of, items: [{ category, item_name, kind_name, unit_price, is_active, history: [{ valid_from, unit_price, is_active }] }] }
export const getMyContract = (contractId) => api(`/api/user/contracts/${contractId}`)

// 48번: 주문서 여러 건을 한 PDF 로 (최대 50건)
export const downloadOrdersPdf = (orderIds) => apiBlob(`/api/user/order-pdfs${qs({ ids: orderIds.join(',') })}`)

// 49번: 계약서 PDF
export const downloadContractPdf = (contractId) => apiBlob(`/api/user/contracts/${contractId}/pdf`)

// 50번: 품종별 구매 통계 (취소 제외) { order_count, total_amount, items: [{ ..., order_count, total_qty, total_amount, last_date, last_qty }], months: [{ month, amount }] }
export const getOrderStats = ({ from, to }) => api(`/api/user/order-stats${qs({ from, to })}`)

// 51번: 요청할 수 있는 품종 (판매 가능한데 지금 계약에 없는 것) [{ item_code, kind_code, item_name, kind_name, category, requested }]
export const getRequestableItems = () => api('/api/user/requestable-items')

// 52번: 내 품종 추가 요청 [{ request_id, item_name, kind_name, memo, status: '요청'|'반영'|'거절', requested_at, handled_at, reply }]
export const getItemRequests = () => api('/api/user/item-requests')

// 53번: 품종 추가 요청 { item_code, kind_code, memo }
export const createItemRequest = (request) => api('/api/user/item-requests', { method: 'POST', body: request })
