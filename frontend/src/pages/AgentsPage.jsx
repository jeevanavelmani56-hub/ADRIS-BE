import React, { useEffect, useState } from 'react'
import { AlertCircle, ArrowRight, Bot, Clock, Play, ShieldAlert } from 'lucide-react'
import { fetchAgentsStatus, runAgentsPipeline } from '@/lib/api'
import { useSystem } from '@/context/SystemContext'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

const AGENT_META = {
  damage_agent: {
    title: '1. Damage Assessment Agent',
    role: 'Synthesizes CV detections, before/after imagery changes, flood mask, and GIS infrastructure.',
  },
  priority_agent: {
    title: '2. Priority Assessment Agent',
    role: 'Ranks affected sectors by human presence, flood depth/extent, and critical facility proximity.',
  },
  response_agent: {
    title: '3. Emergency Response Planning Agent',
    role: 'Generates passability-aware routing, destination hospitals/shelters, and safety warnings.',
  },
}

export function AgentsPage() {
  const { health, refreshSummary } = useSystem()
  const [agents, setAgents] = useState([])
  const [runId, setRunId] = useState(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState(null)

  const loadStatus = async () => {
    try {
      const res = await fetchAgentsStatus()
      setAgents(res.agents || [])
      setRunId(res.last_run_id)
    } catch (err) {
      setError(err?.message)
    }
  }

  useEffect(() => {
    loadStatus()
  }, [])

  const handleRun = async () => {
    setRunning(true)
    setError(null)
    try {
      const res = await runAgentsPipeline()
      setAgents(res.agents || [])
      setRunId(res.run_id)
      refreshSummary()
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">AI Agent Control Center</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Sequential multi-agent orchestration (Damage &rarr; Priority &rarr; Response) with Pydantic JSON validation and Ollama fallback.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={health?.ollama?.connected ? 'green' : 'amber'}>
            Ollama: {health?.ollama?.connected ? health.ollama.configured_model : 'Offline (Fallback Ready)'}
          </Badge>
          <Button onClick={handleRun} disabled={running}>
            <Play className="h-3.5 w-3.5" />
            {running ? 'Running Pipeline...' : 'Execute All 3 Agents'}
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded border border-red-500/40 bg-red-500/10 px-4 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Pipeline Chain Banner */}
      <Card>
        <CardContent className="p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="blue">1. Damage Assessment</Badge>
            <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
            <Badge variant="amber">2. Priority Assessment</Badge>
            <ArrowRight className="h-3.5 w-3.5 text-slate-500" />
            <Badge variant="green">3. Emergency Response Planning</Badge>
          </div>
          {runId && <span className="font-mono text-slate-400">Last Run: {runId}</span>}
        </CardContent>
      </Card>

      {agents.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-xs text-slate-400">
            No multi-agent execution recorded yet. Click <strong>Execute All 3 Agents</strong> to synthesize current detections, imagery, and GIS layers.
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          {agents.map((ag) => {
            const meta = AGENT_META[ag.agent_name] || { title: ag.agent_name, role: '' }
            return (
              <Card key={ag.id} className="flex flex-col">
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle>
                      <Bot className="h-4 w-4 text-amber-400" />
                      {meta.title}
                    </CardTitle>
                    <Badge variant={ag.used_fallback ? 'amber' : ag.status === 'completed' ? 'green' : 'red'}>
                      {ag.used_fallback ? 'FALLBACK' : ag.status.toUpperCase()}
                    </Badge>
                  </div>
                  <CardDescription>{meta.role}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-xs flex-1">
                  <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                    <span className="flex items-center gap-1">
                      <Clock className="h-3 w-3" /> {ag.execution_ms} ms
                    </span>
                    <span>{new Date(ag.created_at).toLocaleTimeString()}</span>
                  </div>

                  <div className="rounded bg-[#09111f] border border-[#18253d] p-2.5">
                    <div className="text-[11px] font-semibold text-sky-300 mb-1">Reasoning Summary</div>
                    <p className="text-slate-200 leading-relaxed">{ag.reasoning_summary}</p>
                  </div>

                  {ag.error_message && (
                    <div className="rounded bg-amber-500/10 border border-amber-500/30 p-2 text-[11px] text-amber-200 flex gap-1.5">
                      <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                      <span className="break-all">{ag.error_message}</span>
                    </div>
                  )}

                  <details className="rounded border border-[#18253d] bg-[#070d18]">
                    <summary className="px-2.5 py-1.5 cursor-pointer font-medium text-slate-300">
                      Input Evidence JSON
                    </summary>
                    <pre className="p-2.5 text-[10px] font-mono text-slate-400 overflow-x-auto max-h-48">
                      {JSON.stringify(ag.input_evidence, null, 2)}
                    </pre>
                  </details>

                  <details open className="rounded border border-[#18253d] bg-[#070d18]">
                    <summary className="px-2.5 py-1.5 cursor-pointer font-medium text-slate-300">
                      Structured Output JSON
                    </summary>
                    <pre className="p-2.5 text-[10px] font-mono text-emerald-300/90 overflow-x-auto max-h-60">
                      {JSON.stringify(ag.output_result, null, 2)}
                    </pre>
                  </details>
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}

      <div className="rounded border border-[#1e2e4a] bg-[#0a1222] px-4 py-2.5 text-[11px] text-slate-400 flex items-center gap-2">
        <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0" />
        <span>
          Privacy &amp; Safety: Private model chain-of-thought is never exposed. Outputs strictly reflect structured Pydantic evidence summaries requiring human command verification.
        </span>
      </div>
    </div>
  )
}
