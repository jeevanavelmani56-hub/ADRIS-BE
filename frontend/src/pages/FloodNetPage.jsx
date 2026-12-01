import React, { useEffect, useState } from 'react'
import { AlertTriangle, FileUp, Layers, Database, Image as ImageIcon } from 'lucide-react'
import {
  analyzeFloodNetImage,
  analyzeFloodNetSample,
  fetchFloodNetStatus,
  listFloodNetSamples,
} from '@/lib/api'
import { API_BASE_URL } from '@/lib/api'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

const COLOR_HEX = {
  0: '#282828', 1: '#dc0000', 2: '#00b400', 3: '#ff7800', 4: '#c8c800',
  5: '#0064c8', 6: '#00783c', 7: '#dcdcdc', 8: '#c800c8', 9: '#3cb43c',
}

export function FloodNetPage() {
  const [status, setStatus] = useState(null)
  const [samples, setSamples] = useState([])
  const [split, setSplit] = useState('')
  const [selectedSample, setSelectedSample] = useState('')
  const [imageFile, setImageFile] = useState(null)
  const [maskFile, setMaskFile] = useState(null)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const refresh = async () => {
    try {
      const s = await fetchFloodNetStatus(split || null, 30)
      setStatus(s)
      if (s.dataset?.available) {
        const list = await listFloodNetSamples(split || null, 50, 0)
        setSamples(list.samples || [])
      }
    } catch (e) {
      setError(e?.response?.data?.detail || e.message)
    }
  }

  useEffect(() => { refresh() }, [split])

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!imageFile) return
    setBusy(true); setError(null)
    try {
      const res = await analyzeFloodNetImage(imageFile, maskFile, 'auto')
      setResult(res)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    } finally { setBusy(false) }
  }

  const handleSample = async () => {
    if (!selectedSample) return
    setBusy(true); setError(null)
    try {
      const res = await analyzeFloodNetSample(selectedSample, 'auto')
      setResult(res)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    } finally { setBusy(false) }
  }

  const stats = result?.statistics
  const damage = result?.damage_summary
  const legend = result?.legend || (status?.classes ? Object.entries(status.classes).map(([k, v]) => ({ id: Number(k), name: v })) : [])

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">FloodNet Aerial Segmentation</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            FloodNet dataset integration, semantic segmentation, and explainable damage assessment.
          </p>
        </div>
        {status?.dataset?.available ? (
          <Badge variant="green">Dataset available ({status.dataset.sample_count} samples)</Badge>
        ) : (
          <Badge variant="amber">Dataset not found</Badge>
        )}
      </div>

      {error && (
        <div className="rounded border border-red-500/40 bg-red-500/10 px-4 py-2 text-xs text-red-300">{error}</div>
      )}

      {!status?.dataset?.available && status?.instructions && (
        <Card>
          <CardHeader>
            <CardTitle><Database className="h-4 w-4 text-amber-400" /> Dataset Setup</CardTitle>
            <CardDescription>Download and extract the official FloodNet dataset</CardDescription>
          </CardHeader>
          <CardContent className="text-xs text-slate-300 space-y-2">
            <p>{status.instructions}</p>
            <p className="text-slate-400">Expected location: <span className="font-mono">datasets/FloodNet/</span></p>
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card>
          <CardHeader>
            <CardTitle><Database className="h-4 w-4 text-amber-400" /> Dataset Sample</CardTitle>
            <CardDescription>Select a FloodNet image (uses ground-truth mask if present)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div>
              <label className="block text-slate-300 mb-1">Split</label>
              <select value={split} onChange={(e) => setSplit(e.target.value)}
                className="w-full rounded border border-[#1e2e4a] bg-[#09111f] px-2.5 py-1.5 text-slate-100">
                <option value="">All</option>
                {(status?.dataset?.by_split ? Object.keys(status.dataset.by_split) : []).map((s) => (
                  <option key={s} value={s}>{s} ({status.dataset.by_split[s]})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Sample</label>
              <select value={selectedSample} onChange={(e) => setSelectedSample(e.target.value)}
                className="w-full rounded border border-[#1e2e4a] bg-[#09111f] px-2.5 py-1.5 text-slate-100">
                <option value="">-- select --</option>
                {samples.map((s) => (
                  <option key={s.id + s.image_path} value={s.id}>{s.id} ({s.split}) {s.has_mask ? '✓mask' : ''}</option>
                ))}
              </select>
            </div>
            <Button className="w-full" onClick={handleSample} disabled={!selectedSample || busy}>
              <Layers className="h-3.5 w-3.5" /> {busy ? 'Processing...' : 'Analyze Sample'}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle><FileUp className="h-4 w-4 text-amber-400" /> Upload Image</CardTitle>
            <CardDescription>Upload an aerial image (optional mask for ground truth)</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpload} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-300 mb-1">Aerial Image</label>
                <input type="file" accept="image/*" onChange={(e) => setImageFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-[#1a2942] file:text-amber-300 bg-[#09111f] border border-[#1e2e4a] rounded p-1" />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Optional Mask (ground truth)</label>
                <input type="file" accept="image/*" onChange={(e) => setMaskFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-[#1a2942] file:text-amber-300 bg-[#09111f] border border-[#1e2e4a] rounded p-1" />
              </div>
              <Button type="submit" className="w-full" disabled={!imageFile || busy}>
                <Layers className="h-3.5 w-3.5" /> {busy ? 'Processing...' : 'Analyze Uploaded Image'}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Result Source</CardTitle>
            <CardDescription>How segmentation was produced</CardDescription>
          </CardHeader>
          <CardContent className="text-xs space-y-2">
            {result ? (
              <>
                <div><span className="text-slate-400">Source:</span> <Badge variant={result.source === 'ground_truth_mask' ? 'green' : 'amber'}>{result.source}</Badge></div>
                <div><span className="text-slate-400">Method:</span> <span className="font-mono text-slate-200">{result.method}</span></div>
                <div><span className="text-slate-400">Model used:</span> {result.model_used ? 'Yes' : 'No (no trained weights)'}</div>
                <div className="text-amber-200/90 border border-amber-500/30 bg-amber-500/5 rounded p-2">{result.note}</div>
              </>
            ) : (
              <div className="text-slate-400">No result yet.</div>
            )}
          </CardContent>
        </Card>
      </div>

      {result && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {[
              { label: '1. Original', url: result.image_url },
              { label: '2. Segmentation Overlay', url: result.overlay_url },
              { label: '3. Predicted/GT Mask', url: result.mask_url },
            ].map((item) => (
              <Card key={item.label} className="overflow-hidden">
                <CardHeader className="py-2.5 px-3"><CardTitle className="text-xs">{item.label}</CardTitle></CardHeader>
                <CardContent className="p-2 bg-[#070d18]">
                  {item.url ? (
                    <img src={`${API_BASE_URL}${item.url}`} alt={item.label} className="w-full h-52 object-contain rounded" />
                  ) : (
                    <div className="h-52 flex items-center justify-center text-xs text-slate-500">Unavailable</div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card>
              <CardHeader><CardTitle>Class Legend &amp; Statistics</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-xs">
                {legend.map((l) => {
                  const name = l.name
                  const pct = stats?.percentages?.[name]
                  const cnt = stats?.counts?.[name]
                  return (
                    <div key={l.id} className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="inline-block h-3 w-3 rounded" style={{ backgroundColor: COLOR_HEX[l.id] || '#888' }} />
                        <span className="truncate">{name}</span>
                      </div>
                      <div className="font-mono text-slate-300">{cnt ?? 0} px ({pct ?? 0}%)</div>
                    </div>
                  )
                })}
              </CardContent>
            </Card>

            <Card>
              <CardHeader><CardTitle>Damage Assessment Summary</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-xs">
                {damage && Object.entries(damage).map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between gap-2 border-b border-[#18253d] pb-1">
                    <span className="text-slate-400">{k.replace(/_/g, ' ')}</span>
                    <span className="font-mono text-slate-200">{String(v)}</span>
                  </div>
                ))}
                <div className="text-amber-200/90 border border-amber-500/30 bg-amber-500/5 rounded p-2 mt-2">
                  Pixel-level inundation of building footprints is not verified structural damage.
                </div>
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
