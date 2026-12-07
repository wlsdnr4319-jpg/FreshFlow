import { keyOf } from './format'

// 계약 목록(최근부터)에서 이 계약 바로 전 계약
export const previousOf = (list, contractId) => {
  const i = list.findIndex((c) => c.contract_id === contractId)
  return i >= 0 ? (list[i + 1] ?? null) : null
}

// 지난 계약 끝 값 대비 지금 계약가: Map(품종 키 → { before, diff, rate })
// before = 지난 계약에서 판매 중이던 마지막 계약가. 지난 계약에 없던(또는 중단) 품종은 before = null (새 품종)
export function priceChanges(items, prevDetail) {
  const before = new Map((prevDetail?.items ?? []).filter((it) => it.is_active).map((it) => [keyOf(it), it.unit_price]))
  return new Map(
    items.map((it) => {
      const b = before.get(keyOf(it)) ?? null
      const diff = b == null ? 0 : it.unit_price - b
      return [keyOf(it), { before: b, diff, rate: b ? diff / b : 0 }]
    }),
  )
}

// '▲ 300원 (+7.5%)' / '▼ …' / '-'
export const changeText = ({ before, diff, rate }) => {
  if (before == null) return '새 품종'
  if (diff === 0) return '-'
  return `${diff > 0 ? '▲' : '▼'} ${Math.abs(diff).toLocaleString('ko-KR')}원 (${diff > 0 ? '+' : ''}${(rate * 100).toFixed(1)}%)`
}
