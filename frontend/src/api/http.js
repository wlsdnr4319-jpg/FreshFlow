// 백엔드 호출 공통. 액세스 토큰은 메모리에만 둔다 (RTR). 리프레시 토큰은 HttpOnly 쿠키라 JS 가 못 본다
let accessToken = null
let refreshing = null // 진행 중인 갱신 요청. 동시에 두 번 갱신하면 서버가 재사용으로 보고 세션을 폐기한다

export const setAccessToken = (token) => {
  accessToken = token
}

function send(path, { method = 'GET', body, csrf = false } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`
  if (csrf) headers['X-CSRF-Protection'] = '1' // 로그인·갱신·로그아웃에 필요 (API 공통 규칙)
  return fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'include', // 리프레시 쿠키를 같이 보내고 받는다
  })
}

// 오류는 { detail: { code, message } } 모양 → Error 에 status·code 를 붙여 던진다
async function parse(res) {
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const err = new Error(data?.detail?.message ?? `요청 실패 (${res.status})`)
    err.status = res.status
    err.code = data?.detail?.code
    throw err
  }
  return data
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