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
