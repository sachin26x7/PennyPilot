import axios from 'axios'

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || '/api/'
const apiBase = new URL(apiBaseUrl, window.location.origin)
if (apiBase.pathname === '/') {
  apiBase.pathname = '/api/'
} else if (!apiBase.pathname.endsWith('/')) {
  apiBase.pathname += '/'
}
const baseURL = apiBase.toString()
const ACCESS_TOKEN_KEY = 'expense-analyzer.access'
const REFRESH_TOKEN_KEY = 'expense-analyzer.refresh'

export const api = axios.create({
  baseURL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 15000,
})

export function saveTokens({ access, refresh }) {
  if (!access || !refresh) {
    throw new Error('The authentication response did not contain both tokens.')
  }
  window.sessionStorage.setItem(ACCESS_TOKEN_KEY, access)
  window.sessionStorage.setItem(REFRESH_TOKEN_KEY, refresh)
}

export function clearTokens() {
  window.sessionStorage.removeItem(ACCESS_TOKEN_KEY)
  window.sessionStorage.removeItem(REFRESH_TOKEN_KEY)
}

export function hasAccessToken() {
  return Boolean(window.sessionStorage.getItem(ACCESS_TOKEN_KEY))
}

api.interceptors.request.use((config) => {
  const access = window.sessionStorage.getItem(ACCESS_TOKEN_KEY)
  if (access) {
    config.headers.Authorization = `Bearer ${access}`
  }
  return config
})

let refreshRequest

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config
    const url = request?.url || ''
    const isAuthRequest = /auth\/(login|register|token\/refresh)/.test(url)

    if (error.response?.status !== 401 || !request || request._retry || isAuthRequest) {
      return Promise.reject(error)
    }

    const refresh = window.sessionStorage.getItem(REFRESH_TOKEN_KEY)
    if (!refresh) {
      clearTokens()
      window.dispatchEvent(new Event('expense-analyzer:session-expired'))
      return Promise.reject(error)
    }

    request._retry = true
    try {
      refreshRequest ??= axios.post(`${baseURL}auth/token/refresh/`, { refresh }, {
        headers: { 'Content-Type': 'application/json' },
        timeout: 15000,
      })
      const { data } = await refreshRequest
      saveTokens({
        access: data.access,
        refresh: data.refresh || refresh,
      })
      request.headers.Authorization = `Bearer ${data.access}`
      if (url.endsWith('auth/logout/') && typeof request.data === 'string') {
        request.data = JSON.stringify({ refresh: data.refresh || refresh })
      } else if (url.endsWith('auth/logout/') && request.data) {
        request.data = { ...request.data, refresh: data.refresh || refresh }
      }
      return api(request)
    } catch (refreshError) {
      clearTokens()
      window.dispatchEvent(new Event('expense-analyzer:session-expired'))
      return Promise.reject(refreshError)
    } finally {
      refreshRequest = undefined
    }
  },
)
