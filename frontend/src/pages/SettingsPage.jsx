import React, { useState } from 'react'
import { CheckCircle2, Cpu, Database, Download, RefreshCw, Server, XCircle } from 'lucide-react'
import { exportOnnxModel } from '@/lib/api'
import { useSystem } from '@/context/SystemContext'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

function StatusPill({ ok, okText = 'Connected', failText = 'Unavailable' }) {
  return (
    <Badge variant={ok ? 'green' : 'red'}>
      {ok ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
      {ok ? okText : failText}
    </Badge>
  )
}

export function SettingsPage() {
  const { health, healthError, refreshHealth } = useSystem()
  const [exporting, setExporting] = useState(false)
  const [exportMsg, setExportMsg] = useState(null)

  const handleExportOnnx = async () => {
    setExporting(true)
    setExportMsg(null)
    try {
      const res = await exportOnnxModel(640)
      setExportMsg(`Exported ONNX (${res.model_size_mb} MB) to ${res.onnx_path}`)
      await refreshHealth()
    } catch (err) {
      setExportMsg(`ONNX export error: ${err?.response?.data?.detail || err.message}`)
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-slate-100">System Settings &amp; Diagnostics</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Live backend connectivity, CV/ONNX runtime status, Ollama LLM integration, and storage paths.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={refreshHealth}>
          <RefreshCw className="h-3.5 w-3.5" />
          Re-check Health
        </Button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>
              <Server className="h-4 w-4 text-sky-400" />
              Backend API Connection
            </CardTitle>
            <CardDescription>FastAPI + Uvicorn service status</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Status</span>
              <StatusPill ok={Boolean(health && !healthError)} okText="Healthy" failText="Offline" />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Environment</span>
              <span className="font-mono text-slate-200">{health?.environment || '—'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Last Checked</span>
              <span className="font-mono text-slate-300">
                {health?.timestamp ? new Date(health.timestamp).toLocaleTimeString() : '—'}
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              <Cpu className="h-4 w-4 text-amber-400" />
              Vision &amp; Edge Models
            </CardTitle>
            <CardDescription>YOLOv8n PyTorch &amp; ONNX Runtime</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Ultralytics YOLO</span>
              <StatusPill ok={health?.capabilities?.ultralytics} okText="Installed" failText="Missing" />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">ONNX Runtime</span>
              <StatusPill ok={health?.capabilities?.onnxruntime} okText="Installed" failText="Missing" />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Default Backend</span>
              <span className="font-mono text-slate-200">{health?.models?.default_backend || '—'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Custom Building Model</span>
              <Badge variant={health?.models?.custom_building_detector_enabled ? 'green' : 'amber'}>
                {health?.models?.custom_building_detector_enabled ? 'Configured' : 'Hook Ready (Disabled)'}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">ONNX Exported</span>
              <StatusPill ok={health?.models?.onnx_present} okText="Ready" failText="Not Exported" />
            </div>
            <Button size="sm" variant="secondary" className="w-full mt-2" onClick={handleExportOnnx} disabled={exporting}>
              <Download className="h-3.5 w-3.5" />
              {exporting ? 'Exporting YOLOv8n -> ONNX...' : 'Export YOLOv8n to ONNX'}
            </Button>
            {exportMsg && <div className="text-[11px] font-mono text-sky-300 break-all">{exportMsg}</div>}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              <Database className="h-4 w-4 text-emerald-400" />
              Ollama &amp; Storage
            </CardTitle>
            <CardDescription>Local LLM &amp; SQLite persistence</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Ollama Server</span>
              <StatusPill
                ok={health?.ollama?.connected}
                okText="Connected"
                failText="Unavailable (Fallback Active)"
              />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Configured Model</span>
              <span className="font-mono text-slate-200">{health?.ollama?.configured_model || '—'}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">External LLM API</span>
              <Badge variant={health?.llm?.external_api_configured ? 'green' : 'default'}>
                {health?.llm?.external_api_configured ? health.llm.external_model : 'Not Configured'}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400">FloodNet Mode</span>
              <span className="font-mono text-[11px] text-slate-300">
                {health?.models?.floodnet?.model_ready ? 'Trained Model' : 'Heuristic Fallback'}
              </span>
            </div>
            <div className="pt-1 text-[11px] text-slate-400 space-y-1">
              <div className="flex justify-between">
                <span>Database</span>
                <span className="font-mono text-slate-300 uppercase">{health?.storage?.database_backend || 'sqlite'}</span>
              </div>
              <div className="flex justify-between">
                <span>Uploads / Exports</span>
                <span className="font-mono text-emerald-400">
                  {health?.storage?.output_configured ? 'Ready' : '—'}
                </span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
