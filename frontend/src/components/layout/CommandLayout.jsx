import React, { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Bot,
  ChevronLeft,
  ChevronRight,
  Layers,
  LayoutDashboard,
  Droplets,
  Map,
  Radio,
  Settings,
  ShieldAlert,
  Video,
} from 'lucide-react'
import { useSystem } from '@/context/SystemContext'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
  { to: '/', label: 'Command Center', icon: LayoutDashboard, end: true },
  { to: '/drone', label: 'Drone Intelligence', icon: Video },
  { to: '/map', label: 'Disaster GIS Map', icon: Map },
  { to: '/damage', label: 'Damage Assessment', icon: Layers },
  { to: '/floodnet', label: 'FloodNet Segmentation', icon: Droplets },
  { to: '/agents', label: 'AI Agent Control', icon: Bot },
  { to: '/response', label: 'Emergency Response', icon: ShieldAlert },
  { to: '/settings', label: 'System Settings', icon: Settings },
]

export function CommandLayout() {
  const [collapsed, setCollapsed] = useState(false)
  const { health, healthError, wsConnected, latestProgress, summary } = useSystem()

  const backendOnline = Boolean(health && !healthError)
  const ollamaOnline = Boolean(health?.ollama?.connected)

  return (
    <div className="min-h-screen flex bg-[#070d18] text-slate-100">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-amber-500 focus:px-3 focus:py-1.5 focus:text-xs focus:font-semibold focus:text-slate-950"
      >
        Skip to main content
      </a>
      {/* Sidebar */}
      <aside
        aria-label="Primary Sidebar"
        className={cn(
          'flex flex-col border-r border-[#1a2842] bg-[#0a1222] transition-all duration-200 shrink-0',
          collapsed ? 'w-16' : 'w-64'
        )}
      >
        <div className="h-14 flex items-center justify-between px-3.5 border-b border-[#1a2842]">
          {!collapsed && (
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="h-8 w-8 rounded-md bg-amber-500/15 border border-amber-500/40 flex items-center justify-center shrink-0">
                <Radio className="h-4 w-4 text-amber-400" />
              </div>
              <div className="truncate">
                <div className="text-sm font-bold tracking-wider text-slate-100">ADRIS</div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-amber-400/90">
                  Disaster Ops C2
                </div>
              </div>
            </div>
          )}
          {collapsed && (
            <div className="mx-auto h-8 w-8 rounded-md bg-amber-500/15 border border-amber-500/40 flex items-center justify-center">
              <Radio className="h-4 w-4 text-amber-400" />
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? 'Expand navigation sidebar' : 'Collapse navigation sidebar'}
            aria-expanded={!collapsed}
            className="hidden lg:inline-flex p-1 rounded text-slate-400 hover:text-white hover:bg-[#152238] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav aria-label="Main Navigation" className="flex-1 p-2.5 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-3 rounded-md px-3 py-2.5 text-xs font-medium transition-colors',
                    isActive
                      ? 'bg-amber-500/15 text-amber-300 border border-amber-500/35'
                      : 'text-slate-300 hover:bg-[#121e33] hover:text-white border border-transparent'
                  )
                }
                title={collapsed ? item.label : undefined}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            )
          })}
        </nav>

        {!collapsed && (
          <div className="p-3 border-t border-[#1a2842] text-[11px] space-y-2">
            <div className="flex items-center justify-between text-slate-400">
              <span>Scenario</span>
              <Badge variant="amber">FLOOD OPS</Badge>
            </div>
            <div className="flex items-center justify-between text-slate-400">
              <span>Decision Mode</span>
              <span className="text-slate-300 font-mono">Human-in-Loop</span>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Telemetry Bar */}
        <header className="h-14 border-b border-[#1a2842] bg-[#0a1222]/90 px-4 lg:px-6 flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <span className="text-xs font-mono uppercase tracking-wider text-slate-400 hidden sm:inline">
              Agentic Disaster Response &amp; Intelligence System
            </span>
            {summary?.has_demo_data && (
              <Badge variant="demo">DEMO DATA ACTIVE</Badge>
            )}
          </div>

          <div className="flex items-center gap-2.5 flex-wrap justify-end">
            {latestProgress?.message && (
              <div className="hidden xl:flex items-center gap-1.5 text-xs text-sky-300 bg-sky-500/10 border border-sky-500/30 rounded px-2.5 py-1 max-w-xs truncate">
                <Activity className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{latestProgress.message}</span>
              </div>
            )}

            <Badge variant={backendOnline ? 'green' : 'red'}>
              <span
                className={cn(
                  'h-1.5 w-1.5 rounded-full',
                  backendOnline ? 'bg-emerald-400' : 'bg-red-400'
                )}
              />
              API {backendOnline ? 'ONLINE' : 'OFFLINE'}
            </Badge>

            <Badge variant={wsConnected ? 'blue' : 'default'}>
              WS {wsConnected ? 'LIVE' : 'DISCONNECTED'}
            </Badge>

            <Badge variant={ollamaOnline ? 'green' : 'amber'}>
              Ollama {ollamaOnline ? 'READY' : 'FALLBACK'}
            </Badge>
          </div>
        </header>

        {healthError && (
          <div className="bg-red-500/10 border-b border-red-500/30 px-4 lg:px-6 py-2 flex items-center gap-2 text-xs text-red-300">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>Backend API connection error: {healthError}. Ensure FastAPI is running on port 8000.</span>
          </div>
        )}

        <main id="main-content" tabIndex={-1} className="flex-1 p-4 lg:p-6 overflow-y-auto focus:outline-none">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
