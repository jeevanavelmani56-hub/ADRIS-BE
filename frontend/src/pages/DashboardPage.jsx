import React from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Bot,
  Building2,
  Car,
  Droplets,
  Info,
  RefreshCw,
  ShieldCheck,
  Users,
  Video,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useSystem } from '@/context/SystemContext'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { formatNumber } from '@/lib/utils'

const PRIORITY_COLORS = {
  CRITICAL: '#ef4444',
  HIGH: '#f97316',
  MEDIUM: '#f59e0b',
  LOW: '#38bdf8',
}

export function DashboardPage() {
  const { summary, health, refreshSummary, wsEvents } = useSystem()

  const metrics = summary?.metrics || {}
  const processing = summary?.processing_status || {}
  const priorityDist = summary?.priority_distribution || []
  const recentDetections = summary?.recent_detections || []
  const aiSummary = summary?.ai_summary

  const kpis = [
    {
      label: 'Total Objects Detected',
      value: formatNumber(metrics.total_objects_detected ?? 0),
      icon: Activity,
      accent: 'text-sky-400',
    },
    {
      label: 'People Detected',
      value: formatNumber(metrics.people_detected ?? 0),
      icon: Users,
      accent: 'text-amber-400',
    },
    {
      label: 'Vehicles Detected',
      value: formatNumber(metrics.vehicles_detected ?? 0),
      icon: Car,
      accent: 'text-cyan-400',
    },
    {
      label: 'Buildings Mapped',
      value: formatNumber(metrics.buildings_detected ?? 0),
      icon: Building2,
      accent: 'text-slate-300',
    },
    {
      label: 'Potentially Affected Buildings',
      value: formatNumber(metrics.potentially_affected_buildings ?? 0),
      icon: AlertTriangle,
      accent: 'text-orange-400',
    },
    {
      label: 'Flood-Affected Area',
      value: `${formatNumber(metrics.flood_affected_area_sq_m ?? 0, 1)} m²`,
      sub: metrics.flood_affected_area_pct
        ? `${formatNumber(metrics.flood_affected_area_pct, 1)}% of analyzed frame`
        : 'From damage / GIS analysis',
      icon: Droplets,
      accent: 'text-red-400',
    },
  ]

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-bold tracking-tight text-slate-100">
              Command Center Dashboard
            </h1>
            {summary?.has_demo_data && <Badge variant="demo">DEMO DATA</Badge>}
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            Live situational awareness aggregated from drone CV detections, damage analysis, GIS layers, and AI agents.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" onClick={refreshSummary}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Telemetry
          </Button>
          <Link to="/drone">
            <Button size="sm">
              <Video className="h-3.5 w-3.5" />
              Analyze Drone Feed
            </Button>
          </Link>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3.5">
        {kpis.map((kpi) => {
          const Icon = kpi.icon
          return (
            <Card key={kpi.label} className="bg-[#0d1626]">
              <CardContent className="p-4">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-medium text-slate-400">{kpi.label}</span>
                  <Icon className={`h-4 w-4 ${kpi.accent}`} />
                </div>
                <div className="mt-2 text-2xl font-bold font-mono tracking-tight text-slate-100">
                  {kpi.value}
                </div>
                {kpi.sub && <div className="mt-1 text-[10px] text-slate-500">{kpi.sub}</div>}
              </CardContent>
            </Card>
          )
        })}
      </div>

      {/* Middle Row: Mission & Processing + Priority Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>
              <Bot className="h-4 w-4 text-amber-400" />
              AI-Generated Disaster Summary &amp; Mission Overview
            </CardTitle>
            <CardDescription>
              Decision-support synthesis from Damage, Priority, and Response agents (requires human verification)
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {aiSummary ? (
              <div className="rounded-md border border-amber-500/30 bg-amber-500/5 p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <Badge variant={aiSummary.used_fallback ? 'amber' : 'green'}>
                    {aiSummary.used_fallback
                      ? 'Deterministic Fallback Synthesis'
                      : `Ollama: ${aiSummary.model_used}`}
                  </Badge>
                  <span className="text-[11px] font-mono text-slate-400">
                    {new Date(aiSummary.generated_at).toLocaleString()}
                  </span>
                </div>
                <p className="text-xs leading-relaxed text-slate-200">{aiSummary.headline}</p>
                <div className="flex items-center gap-1.5 text-[11px] text-amber-300/90 pt-1">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  <span>Advisory output only — field commander verification required before dispatch.</span>
                </div>
              </div>
            ) : (
              <div className="rounded-md border border-[#1e2e4a] bg-[#09111f] p-4 text-xs text-slate-400 flex items-start gap-2.5">
                <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
                <div>
                  No AI agent summary generated yet. Upload or run a drone video / damage analysis, or load the Flood Disaster Demo Scenario from the{' '}
                  <Link to="/map" className="text-amber-400 underline">
                    Disaster GIS Map
                  </Link>{' '}
                  or{' '}
                  <Link to="/agents" className="text-amber-400 underline">
                    AI Agent Control Center
                  </Link>
                  .
                </div>
              </div>
            )}

            {/* Processing Status */}
            <div className="rounded-md border border-[#1a2842] bg-[#0a1222] p-3.5 space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-300">Active Pipeline Status</span>
                <Badge
                  variant={
                    processing.status === 'completed'
                      ? 'green'
                      : processing.status === 'processing'
                      ? 'amber'
                      : processing.status === 'failed'
                      ? 'red'
                      : 'default'
                  }
                >
                  {(processing.status || 'idle').toUpperCase()}
                </Badge>
              </div>
              <Progress value={processing.progress || 0} />
              <div className="flex items-center justify-between text-[11px] text-slate-400 font-mono">
                <span>{processing.filename || 'No video job queued'}</span>
                <span>{formatNumber(processing.progress || 0, 1)}%</span>
              </div>
            </div>

            {summary?.building_detection_note && (
              <p className="text-[11px] text-slate-400 border-l-2 border-sky-500/50 pl-2.5">
                {summary.building_detection_note}
              </p>
            )}
          </CardContent>
        </Card>

        {/* Priority Distribution */}
        <Card>
          <CardHeader>
            <CardTitle>Emergency Priority Distribution</CardTitle>
            <CardDescription>Ranked zones from Priority Assessment Agent</CardDescription>
          </CardHeader>
          <CardContent>
            {priorityDist.length > 0 ? (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={priorityDist} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1a2842" />
                    <XAxis dataKey="level" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#0d1626',
                        border: '1px solid #1e2e4a',
                        borderRadius: '6px',
                        fontSize: '12px',
                      }}
                    />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                      {priorityDist.map((entry) => (
                        <Cell
                          key={entry.level}
                          fill={PRIORITY_COLORS[entry.level] || '#38bdf8'}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="h-56 flex items-center justify-center text-center text-xs text-slate-400 px-4">
                Run the multi-agent pipeline to populate priority zone severity distribution.
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Bottom Row: Recent Detections & Live Telemetry Log */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Recent Detection Activity</CardTitle>
            <CardDescription>Latest georeferenced YOLO/ONNX detections stored in SQLite</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-[#0a1222] text-slate-400 border-b border-[#18253d]">
                  <tr>
                    <th className="py-2.5 px-4 font-medium">Class</th>
                    <th className="py-2.5 px-4 font-medium">Confidence</th>
                    <th className="py-2.5 px-4 font-medium">Frame / Time</th>
                    <th className="py-2.5 px-4 font-medium">Estimated GPS (WGS84)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#152238]">
                  {recentDetections.length > 0 ? (
                    recentDetections.map((det) => (
                      <tr key={det.id} className="hover:bg-[#111c30]">
                        <td className="py-2 px-4 font-medium capitalize">
                          <Badge variant={det.class_name === 'person' ? 'amber' : 'blue'}>
                            {det.class_name}
                          </Badge>
                        </td>
                        <td className="py-2 px-4 font-mono text-slate-300">
                          {(det.confidence * 100).toFixed(1)}%
                        </td>
                        <td className="py-2 px-4 font-mono text-slate-400">
                          #{det.frame_number} ({det.timestamp_sec.toFixed(2)}s)
                        </td>
                        <td className="py-2 px-4 font-mono text-slate-300">
                          {det.latitude != null && det.longitude != null
                            ? `${det.latitude.toFixed(5)}, ${det.longitude.toFixed(5)}`
                            : 'No telemetry'}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={4} className="py-8 text-center text-slate-400">
                        No detections recorded yet. Run Drone Intelligence analysis to detect objects.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Live Telemetry &amp; System Status</CardTitle>
            <CardDescription>Real-time WebSocket stream (/ws/progress)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <div className="rounded bg-[#09111f] border border-[#18253d] p-2">
                <div className="text-slate-400">YOLOv8n</div>
                <div className="font-mono text-slate-200 mt-0.5">
                  {health?.capabilities?.ultralytics ? 'Installed' : 'Unavailable'}
                </div>
              </div>
              <div className="rounded bg-[#09111f] border border-[#18253d] p-2">
                <div className="text-slate-400">ONNX Runtime</div>
                <div className="font-mono text-slate-200 mt-0.5">
                  {health?.capabilities?.onnxruntime ? 'Ready' : 'Unavailable'}
                </div>
              </div>
            </div>

            <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
              {wsEvents.length > 0 ? (
                wsEvents.slice(0, 8).map((ev, idx) => (
                  <div
                    key={idx}
                    className="rounded border border-[#18253d] bg-[#09111f] px-2.5 py-1.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between text-slate-400 font-mono text-[10px]">
                      <span>{ev.channel || 'event'}</span>
                      <span>{ev.status || ''}</span>
                    </div>
                    <div className="text-slate-200 mt-0.5">{ev.message}</div>
                  </div>
                ))
              ) : (
                <div className="text-xs text-slate-500 py-4 text-center">
                  Waiting for pipeline telemetry events...
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
