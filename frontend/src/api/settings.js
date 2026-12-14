import { api } from './http'

// API 13·14·15 (실제 백엔드). 비율은 소수(0.25 = 25%)로 주고받는다

// 13번: 기본 수익률·최소 수익률·안전 재고 비율·계약 주기·기준 날짜
export const getSettings = () => api('/api/admin/settings')

// 14번: 바꿀 값만 보낸다 ({ base_margin, min_margin, safety_rate } 중 일부)
export const updateSettings = (changes) => api('/api/admin/settings', { method: 'PATCH', body: changes })

// 15번: 기준 날짜를 앞으로만 옮긴다. 서버가 폐기 처리·계약 초안을 같이 돌린다
export const setBaseDate = (baseDate) =>
  api('/api/admin/settings/base-date', { method: 'PUT', body: { base_date: baseDate } })
