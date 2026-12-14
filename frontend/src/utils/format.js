export const CATEGORIES = ['전체', '채소', '나물', '과일', '버섯', '서류']
export const keyOf = (it) => `${it.item_code}-${it.kind_code}`
export const nameOf = (it) => (it.item_name === it.kind_name ? it.item_name : `${it.item_name} (${it.kind_name})`)
export const fmt = (n) => n.toLocaleString('ko-KR') // 숫자에 쉼표 (원·kg 공통)

// 'YYYY-MM-DD' 에 n일 더하기 (UTC 자정으로 읽어서 시간대 영향 없음)
export const addDays = (date, n) => {
  const d = new Date(date)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

// 주문 상태 배지 색 (화면설계서 C-03)
export const ORDER_BADGE = { 접수: 'badge-amber', 출고: 'badge-green', 취소: 'badge-gray' }

const CHOSUNG = ['ㄱ', 'ㄲ', 'ㄴ', 'ㄷ', 'ㄸ', 'ㄹ', 'ㅁ', 'ㅂ', 'ㅃ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅉ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']

export function getChosung(text) {
  let out = ''
  for (const ch of String(text ?? '')) {
    const code = ch.charCodeAt(0)
    if (code >= 0xac00 && code <= 0xd7a3) {
      out += CHOSUNG[Math.floor((code - 0xac00) / 588)]
    } else {
      out += ch
    }
  }
  return out
}

export function matchesKorean(text, query) {
  const q = String(query ?? '').trim().toLowerCase()
  if (!q) return true
  const target = String(text ?? '').toLowerCase()
  return target.includes(q) || getChosung(target).includes(q)
}
