// 백엔드 호출 공통. 액세스 토큰은 메모리에만 둔다 (RTR). 리프레시 토큰은 HttpOnly 쿠키라 JS 가 못 본다
let accessToken = null
let refreshing = null // 진행 중인 갱신 요청. 동시에 두 번 갱신하면 서버가 재사용으로 보고 세션을 폐기한다

export const setAccessToken = (token) => {
  accessToken = token
}

function send(path, { method = 'GET', body, csrf = false } = {}) {
  const headers = {}
  const isForm = body instanceof FormData // 파일 올리기: Content-Type 은 브라우저가 경계값과 함께 정한다
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`
  if (csrf) headers['X-CSRF-Protection'] = '1' // 로그인·갱신·로그아웃에 필요 (API 공통 규칙)
  return fetch(path, {
    method,
    headers,
    body: body === undefined || isForm ? body : JSON.stringify(body),
    credentials: 'include', // 리프레시 쿠키를 같이 보내고 받는다
  })
}

// 오류는 { detail: { code, message, ... } } 모양 → detail 의 칸(code·errors·duplicates 등)과 status 를 Error 에 붙여 던진다
async function parse(res) {
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = data?.detail && typeof data.detail === 'object' ? data.detail : {}
    const message = detail.message ?? (typeof data?.detail === 'string' ? data.detail : `요청 실패 (${res.status})`)
    throw Object.assign(new Error(message), detail, { status: res.status })
  }
  return data
}

// 쿼리 문자열: 빈 값('', null, undefined, false)은 뺀다
export function qs(params) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== '' && v != null && v !== false) q.set(k, v)
  const s = q.toString()
  return s ? `?${s}` : ''
}

// API 44번. 쿠키로 새 액세스 토큰을 받는다 (쿠키도 새 것으로 바뀐다). 진행 중이면 그 요청을 같이 기다린다
export function refreshAccessToken() {
  refreshing ??= send('/api/auth/refresh', { method: 'POST', csrf: true })
    .then(parse)
    .then((data) => {
      accessToken = data.access_token
      return data
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

// 일반 API 호출. 401 이면 한 번만 갱신하고 다시 보낸다 (인증 API 자신은 제외)
export async function api(path, options = {}) {
  let res = await send(path, options)
  if (res.status === 401 && !path.startsWith('/api/auth/')) {
    await refreshAccessToken()
    res = await send(path, options)
  }
  return parse(res)
}

export async function apiBlob(path, options = {}) {
  let res = await send(path, options)
  if (res.status === 401 && !path.startsWith('/api/auth/')) {
    await refreshAccessToken()
    res = await send(path, options)
  }
  if (!res.ok) return parse(res)
  return res.blob()
}