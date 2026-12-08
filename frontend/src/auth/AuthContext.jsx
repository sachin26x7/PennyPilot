import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, clearTokens, hasAccessToken, saveTokens } from '../api/client'
import { AuthContext } from './context'

export function AuthProvider({ children }) {
  const [account, setAccount] = useState(null)
  const [loading, setLoading] = useState(true)

  const clearSession = useCallback(() => {
    clearTokens()
    setAccount(null)
  }, [])

  useEffect(() => {
    let active = true
    const expireSession = () => {
      clearTokens()
      if (active) setAccount(null)
    }
    window.addEventListener('expense-analyzer:session-expired', expireSession)

    async function loadAccount() {
      if (!hasAccessToken()) {
        if (active) setLoading(false)
        return
      }

      try {
        const response = await api.get('auth/me/')
        if (active) setAccount(response.data)
      } catch {
        if (active) setAccount(null)
      } finally {
        if (active) setLoading(false)
      }
    }

    loadAccount()
    return () => {
      active = false
      window.removeEventListener('expense-analyzer:session-expired', expireSession)
    }
  }, [])

  const login = useCallback(async (credentials) => {
    const response = await api.post('auth/login/', credentials)
    saveTokens(response.data)
    try {
      const accountResponse = await api.get('auth/me/')
      setAccount(accountResponse.data)
    } catch (error) {
      clearTokens()
      throw error
    }
  }, [])

  const register = useCallback(async (details) => {
    const response = await api.post('auth/register/', details)
    saveTokens(response.data)
    try {
      const accountResponse = await api.get('auth/me/')
      setAccount(accountResponse.data)
    } catch (error) {
      clearTokens()
      throw error
    }
    return response.data
  }, [])

  const logout = useCallback(async () => {
    const refresh = window.sessionStorage.getItem('expense-analyzer.refresh')
    try {
      if (refresh) await api.post('auth/logout/', { refresh })
    } finally {
      clearSession()
    }
  }, [clearSession])

  const updateAccount = useCallback((data) => {
    setAccount(data)
  }, [])

  const value = useMemo(
    () => ({ account, loading, login, register, logout, updateAccount }),
    [account, loading, login, register, logout, updateAccount],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
