import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { fetchHealth, fetchDashboardSummary, getWebSocketUrl } from '@/lib/api'

const SystemContext = createContext(null)

export function SystemProvider({ children }) {
  const [health, setHealth] = useState(null)
  const [healthError, setHealthError] = useState(null)
  const [summary, setSummary] = useState(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [wsEvents, setWsEvents] = useState([])
  const [latestProgress, setLatestProgress] = useState(null)
  const wsRef = useRef(null)

  const refreshHealth = useCallback(async () => {
    try {
      const data = await fetchHealth()
      setHealth(data)
      setHealthError(null)
    } catch (err) {
      setHealthError(err?.message || 'Backend unreachable')
    }
  }, [])

  const refreshSummary = useCallback(async () => {
    try {
      const data = await fetchDashboardSummary()
      setSummary(data)
    } catch {
      // handled via healthError if backend is down
    }
  }, [])

  useEffect(() => {
    refreshHealth()
    refreshSummary()
    const timer = setInterval(() => {
      refreshHealth()
    }, 15000)
    return () => clearInterval(timer)
  }, [refreshHealth, refreshSummary])

  useEffect(() => {
    let active = true
    let reconnectTimer = null

    const connect = () => {
      if (!active) return
      const ws = new WebSocket(getWebSocketUrl())
      wsRef.current = ws

      ws.onopen = () => {
        if (!active) return
        setWsConnected(true)
      }

      ws.onmessage = (evt) => {
        if (!active) return
        try {
          const payload = JSON.parse(evt.data)
          setLatestProgress(payload)
          setWsEvents((prev) => [payload, ...prev].slice(0, 40))
          if (
            payload.status === 'completed' ||
            payload.channel === 'agent_status' ||
            payload.channel === 'damage_progress'
          ) {
            refreshSummary()
          }
        } catch {
          // ignore malformed messages
        }
      }

      ws.onclose = () => {
        if (!active) return
        setWsConnected(false)
        reconnectTimer = setTimeout(connect, 4000)
      }

      ws.onerror = () => {
        ws.close()
      }
    }

    connect()
    return () => {
      active = false
      if (reconnectTimer) clearTimeout(reconnectTimer)
      if (wsRef.current) wsRef.current.close()
    }
  }, [refreshSummary])

  return (
    <SystemContext.Provider
      value={{
        health,
        healthError,
        summary,
        wsConnected,
        wsEvents,
        latestProgress,
        refreshHealth,
        refreshSummary,
      }}
    >
      {children}
    </SystemContext.Provider>
  )
}

export function useSystem() {
  const ctx = useContext(SystemContext)
  if (!ctx) throw new Error('useSystem must be used within SystemProvider')
  return ctx
}
