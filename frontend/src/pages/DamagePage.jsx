import React, { useEffect, useState } from 'react'
import { AlertTriangle, FileUp, Layers, Sparkles } from 'lucide-react'
import { API_BASE_URL, analyzeDamage, fetchLatestDamage, runDemoDamage } from '@/lib/api'
import { useSystem } from '@/context/SystemContext'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

export function DamagePage() {
  const { refreshSummary } = useSystem()
  const [beforeFile, setBeforeFile] = useState(null)
  const [afterFile, setAfterFile] = useState(null)
  const [gsd, setGsd] = useState(0.35)
  const [analysis, setAnalysis] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetchLatestDamage()
      .then((res) => setAnalysis(res.analysis))
      .catch(() => {})
  }, [])

  const handleAnalyze = async (e) => {
    e.preventDefault()
    if (!beforeFile || !afterFile) return
    setBusy(true)
    setError(null)
    try {
      const res = await analyzeDamage(beforeFile, afterFile, gsd)
      setAnalysis(res.analysis)
      refreshSummary()
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    } finally {
      setBusy(false)
    }
  }

  const handleDemo = async () => {
    setBusy(true)
    setError(null)
    try {
      const res = await runDemoDamage()
      setAnalysis(res.analysis)
      refreshSummary()
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    } finally {
      setBusy(false)
    }
  }

  const dmgBreakdown = analysis?.details?.buildings?.damage_breakdown || {}

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Before / After Damage Assessment</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            ORB homography image registration, change detection, flood segmentation, and building footprint analysis.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={handleDemo} disabled={busy}>
          <Sparkles className="h-3.5 w-3.5 text-amber-400" />
          Run Demo Flood Imagery
        </Button>
      </div>

      {error && (
        <div className="rounded border border-red-500/40 bg-red-500/10 px-4 py-2 text-xs text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>
              <FileUp className="h-4 w-4 text-amber-400" />
              Imagery Pair Upload
            </CardTitle>
            <CardDescription>Upload pre-disaster and post-disaster aerial/satellite frames</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleAnalyze} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-300 mb-1">Before-Disaster Image</label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => setBeforeFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-[#1a2942] file:text-amber-300 bg-[#09111f] border border-[#1e2e4a] rounded p-1"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">After-Disaster Image</label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => setAfterFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-[#1a2942] file:text-amber-300 bg-[#09111f] border border-[#1e2e4a] rounded p-1"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Ground Sample Distance (m/px)</label>
                <input
                  type="number"
                  step="0.05"
                  min="0.05"
                  value={gsd}
                  onChange={(e) => setGsd(Number(e.target.value))}
                  className="w-full rounded border border-[#1e2e4a] bg-[#09111f] px-2.5 py-1.5 text-slate-100 font-mono"
                />
              </div>
              <Button type="submit" className="w-full" disabled={!beforeFile || !afterFile || busy}>
                <Layers className="h-3.5 w-3.5" />
                {busy ? 'Analyzing...' : 'Run Registration & Damage Analysis'}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex items-center justify-between flex-wrap gap-2">
              <CardTitle>Analysis Metrics &amp; Uncertainty Indicators</CardTitle>
              <div className="flex gap-2">
                {analysis?.is_demo && <Badge variant="demo">DEMO IMAGERY</Badge>}
                {analysis && (
                  <Badge variant={analysis.registration_status === 'registered' ? 'green' : 'amber'}>
                    Reg: {analysis.registration_status} ({analysis.registration_inliers} inliers)
                  </Badge>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {analysis ? (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="rounded border border-[#18253d] bg-[#09111f] p-3">
                    <div className="text-slate-400">Flood Area</div>
                    <div className="text-lg font-bold font-mono text-sky-400 mt-1">
                      {analysis.flood_area_pct}%
                    </div>
                    <div className="text-[10px] font-mono text-slate-500">
                      {analysis.flood_area_sq_m} m²
                    </div>
                  </div>
                  <div className="rounded border border-[#18253d] bg-[#09111f] p-3">
                    <div className="text-slate-400">Visual Change</div>
                    <div className="text-lg font-bold font-mono text-amber-300 mt-1">
                      {analysis.visual_change_pct}%
                    </div>
                    <div className="text-[10px] text-slate-500">Pixel difference only</div>
                  </div>
                  <div className="rounded border border-[#18253d] bg-[#09111f] p-3">
                    <div className="text-slate-400">Affected Buildings</div>
                    <div className="text-lg font-bold font-mono text-orange-400 mt-1">
                      {analysis.potentially_affected_buildings} / {analysis.estimated_buildings_total}
                    </div>
                    <div className="text-[10px] text-slate-500">Proxy / Custom Hook</div>
                  </div>
                  <div className="rounded border border-[#18253d] bg-[#09111f] p-3">
                    <div className="text-slate-400">Reg Confidence</div>
                    <div className="text-lg font-bold font-mono text-emerald-400 mt-1">
                      {(analysis.registration_confidence * 100).toFixed(0)}%
                    </div>
                    <div className="text-[10px] text-slate-500">RANSAC Homography</div>
                  </div>
                </div>

                {Object.keys(dmgBreakdown).length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(dmgBreakdown).map(([k, v]) => (
                      <Badge key={k} variant={k.includes('destroyed') ? 'red' : k.includes('major') ? 'amber' : 'default'}>
                        {k.replace(/_/g, ' ')}: {v}
                      </Badge>
                    ))}
                  </div>
                )}

                {analysis.uncertainty_notes?.length > 0 && (
                  <div className="rounded border border-amber-500/30 bg-amber-500/5 p-3 space-y-1 text-[11px] text-amber-200/90">
                    <div className="font-semibold flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Uncertainty &amp; Methodological Caveats
                    </div>
                    {analysis.uncertainty_notes.map((n, i) => (
                      <div key={i}>• {n}</div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="py-10 text-center text-xs text-slate-400">
                Upload a before/after imagery pair or click <strong>Run Demo Flood Imagery</strong>.
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Side-by-Side Visual Comparisons */}
      {analysis && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {[
            { label: '1. Before Disaster', url: analysis.before_image_url },
            { label: '2. Aligned After (Registered)', url: analysis.aligned_after_url },
            { label: '3. Flood Segmentation Overlay', url: analysis.flood_overlay_url },
            { label: '4. Visual Change & Building Proxy', url: analysis.building_overlay_url },
          ].map((item) => (
            <Card key={item.label} className="overflow-hidden">
              <CardHeader className="py-2.5 px-3">
                <CardTitle className="text-xs">{item.label}</CardTitle>
              </CardHeader>
              <CardContent className="p-2 bg-[#070d18]">
                {item.url ? (
                  <img
                    src={`${API_BASE_URL}${item.url}`}
                    alt={item.label}
                    className="w-full h-52 object-contain rounded"
                  />
                ) : (
                  <div className="h-52 flex items-center justify-center text-xs text-slate-500">Unavailable</div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
