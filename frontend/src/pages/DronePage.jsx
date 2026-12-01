import React, { useCallback, useEffect, useState } from 'react'
import {
  Cpu,
  Download,
  FileSpreadsheet,
  FileUp,
  Info,
  MapPin,
  Play,
  Sparkles,
  Square,
  Video,
} from 'lucide-react'
import {
  API_BASE_URL,
  fetchDetectionResults,
  getVideoJob,
  listVideoJobs,
  loadDemoVideo,
  runDetection,
  stopDetection,
  uploadVideo,
} from '@/lib/api'
import { useSystem } from '@/context/SystemContext'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'

export function DronePage() {
  const { latestProgress, refreshSummary } = useSystem()
  const [jobs, setJobs] = useState([])
  const [activeJob, setActiveJob] = useState(null)
  const [detections, setDetections] = useState([])
  const [counts, setCounts] = useState({})
  const [videoFile, setVideoFile] = useState(null)
  const [telemetryFile, setTelemetryFile] = useState(null)

  const [backend, setBackend] = useState('pytorch')
  const [confThreshold, setConfThreshold] = useState(0.35)
  const [imgSize, setImgSize] = useState(640)
  const [frameStride, setFrameStride] = useState(2)
  const [useDemoTelemetry, setUseDemoTelemetry] = useState(false)

  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const loadJobsAndResults = useCallback(async (preferredJobId = null) => {
    try {
      const { jobs: jobList } = await listVideoJobs()
      setJobs(jobList || [])
      const target = preferredJobId
        ? jobList.find((j) => j.id === preferredJobId) || jobList[0]
        : activeJob
        ? jobList.find((j) => j.id === activeJob.id) || jobList[0]
        : jobList[0]

      if (target) {
        setActiveJob(target)
        const res = await fetchDetectionResults({ job_id: target.id, limit: 300 })
        setDetections(res.detections || [])
        setCounts(res.counts || {})
      }
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    }
  }, [activeJob?.id])

  useEffect(() => {
    loadJobsAndResults()
  }, [])

  // Poll active job while processing
  useEffect(() => {
    if (!activeJob || activeJob.status !== 'processing') return
    const timer = setInterval(async () => {
      try {
        const { job } = await getVideoJob(activeJob.id)
        setActiveJob(job)
        if (job.status !== 'processing') {
          const res = await fetchDetectionResults({ job_id: job.id, limit: 300 })
          setDetections(res.detections || [])
          setCounts(res.counts || {})
          refreshSummary()
          loadJobsAndResults(job.id)
        }
      } catch {
        // ignore transient poll error
      }
    }, 1500)
    return () => clearInterval(timer)
  }, [activeJob?.id, activeJob?.status, refreshSummary])

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!videoFile) return
    setBusy(true)
    setError(null)
    try {
      const { job } = await uploadVideo(videoFile, telemetryFile)
      setActiveJob(job)
      setDetections([])
      setCounts({})
      await loadJobsAndResults(job.id)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    } finally {
      setBusy(false)
    }
  }

  const handleLoadDemo = async () => {
    setBusy(true)
    setError(null)
    try {
      const { job } = await loadDemoVideo()
      setActiveJob(job)
      setDetections([])
      setCounts({})
      await loadJobsAndResults(job.id)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    } finally {
      setBusy(false)
    }
  }

  const handleStart = async () => {
    if (!activeJob) return
    setError(null)
    try {
      await runDetection({
        job_id: activeJob.id,
        backend,
        confidence_threshold: Number(confThreshold),
        img_size: Number(imgSize),
        frame_stride: Number(frameStride),
        use_demo_telemetry: useDemoTelemetry,
      })
      setActiveJob((prev) => (prev ? { ...prev, status: 'processing', progress: 1 } : prev))
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    }
  }

  const handleStop = async () => {
    if (!activeJob) return
    try {
      await stopDetection(activeJob.id)
    } catch (err) {
      setError(err?.response?.data?.detail || err.message)
    }
  }

  const livePct =
    latestProgress?.job_id === activeJob?.id && latestProgress?.progress != null
      ? latestProgress.progress
      : activeJob?.progress || 0

  const edge = activeJob?.edge_metrics || {}

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Drone Intelligence</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Streaming YOLOv8n / ONNX Runtime detection for people, cars, buses, and trucks with optional UAV GPS georeferencing.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={handleLoadDemo} disabled={busy}>
          <Sparkles className="h-3.5 w-3.5 text-amber-400" />
          Load Demo Video &amp; Telemetry
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Upload & Inference Controls */}
        <Card>
          <CardHeader>
            <CardTitle>
              <FileUp className="h-4 w-4 text-amber-400" />
              Video Ingestion &amp; Pipeline Config
            </CardTitle>
            <CardDescription>MP4, MOV, AVI + optional UAV telemetry (CSV/JSON)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <form onSubmit={handleUpload} className="space-y-3">
              <div>
                <label className="block text-slate-300 mb-1 font-medium">Drone Video File</label>
                <input
                  type="file"
                  accept=".mp4,.mov,.avi,video/*"
                  onChange={(e) => setVideoFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-[#1a2942] file:text-amber-300 file:cursor-pointer bg-[#09111f] border border-[#1e2e4a] rounded p-1"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1 font-medium">
                  UAV Telemetry CSV/JSON (Optional)
                </label>
                <input
                  type="file"
                  accept=".csv,.json"
                  onChange={(e) => setTelemetryFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-[#1a2942] file:text-sky-300 file:cursor-pointer bg-[#09111f] border border-[#1e2e4a] rounded p-1"
                />
              </div>
              <Button type="submit" className="w-full" disabled={!videoFile || busy}>
                <FileUp className="h-3.5 w-3.5" />
                {busy ? 'Uploading...' : 'Upload Video'}
              </Button>
            </form>

            <div className="border-t border-[#1a2842] pt-3 space-y-3">
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-slate-400 mb-1">Inference Backend</label>
                  <select
                    value={backend}
                    onChange={(e) => setBackend(e.target.value)}
                    className="w-full rounded border border-[#1e2e4a] bg-[#09111f] px-2.5 py-1.5 text-xs text-slate-100"
                  >
                    <option value="pytorch">YOLOv8n (PyTorch CPU)</option>
                    <option value="onnx">YOLOv8n (ONNX Runtime)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Input Size</label>
                  <select
                    value={imgSize}
                    onChange={(e) => setImgSize(Number(e.target.value))}
                    className="w-full rounded border border-[#1e2e4a] bg-[#09111f] px-2.5 py-1.5 text-xs text-slate-100"
                  >
                    <option value={640}>640 px</option>
                    <option value={416}>416 px (Edge Fast)</option>
                    <option value={320}>320 px (Edge Ultra)</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="block text-slate-400 mb-1">
                    Confidence: <span className="font-mono text-amber-300">{confThreshold}</span>
                  </label>
                  <input
                    type="range"
                    min="0.15"
                    max="0.85"
                    step="0.05"
                    value={confThreshold}
                    onChange={(e) => setConfThreshold(Number(e.target.value))}
                    className="w-full accent-amber-500"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Frame Stride</label>
                  <select
                    value={frameStride}
                    onChange={(e) => setFrameStride(Number(e.target.value))}
                    className="w-full rounded border border-[#1e2e4a] bg-[#09111f] px-2.5 py-1.5 text-xs text-slate-100"
                  >
                    <option value={1}>Every frame (1)</option>
                    <option value={2}>Every 2nd frame</option>
                    <option value={4}>Every 4th frame</option>
                  </select>
                </div>
              </div>

              <label className="flex items-start gap-2 text-[11px] text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={useDemoTelemetry}
                  onChange={(e) => setUseDemoTelemetry(e.target.checked)}
                  className="mt-0.5 accent-amber-500"
                />
                <span>
                  Use simulated <strong>DEMO</strong> UAV telemetry if no telemetry file is attached (coordinates labeled as simulated).
                </span>
              </label>

              <div className="flex gap-2">
                <Button
                  className="flex-1"
                  onClick={handleStart}
                  disabled={!activeJob || activeJob.status === 'processing'}
                >
                  <Play className="h-3.5 w-3.5" />
                  Start Analysis
                </Button>
                <Button
                  variant="danger"
                  onClick={handleStop}
                  disabled={!activeJob || activeJob.status !== 'processing'}
                >
                  <Square className="h-3.5 w-3.5" />
                  Stop
                </Button>
              </div>
            </div>

            <div className="rounded border border-sky-500/25 bg-sky-500/5 p-2.5 text-[11px] text-slate-300 flex gap-2">
              <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
              <span>
                Standard YOLOv8n COCO detects <strong>person, car, bus, truck</strong> only. Building detection requires a custom model in <code className="text-sky-300">config/models.json</code>.
              </span>
            </div>
          </CardContent>
        </Card>

        {/* Video Preview & Annotated Output */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex items-center justify-between flex-wrap gap-2">
              <CardTitle>
                <Video className="h-4 w-4 text-amber-400" />
                Video Stream &amp; Annotated Output
              </CardTitle>
              <div className="flex items-center gap-2">
                {activeJob?.is_demo && <Badge variant="demo">DEMO DATA</Badge>}
                {activeJob && (
                  <Badge
                    variant={
                      activeJob.status === 'completed'
                        ? 'green'
                        : activeJob.status === 'processing'
                        ? 'amber'
                        : activeJob.status === 'failed'
                        ? 'red'
                        : 'default'
                    }
                  >
                    {activeJob.status.toUpperCase()}
                  </Badge>
                )}
              </div>
            </div>
            <CardDescription>
              {activeJob ? `Active Job: ${activeJob.filename} (${activeJob.id})` : 'Upload a video or load the demo stream'}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {activeJob && (
              <div className="space-y-1.5">
                <div className="flex justify-between text-[11px] font-mono text-slate-400">
                  <span>{latestProgress?.job_id === activeJob.id ? latestProgress.message : `Status: ${activeJob.status}`}</span>
                  <span>{Number(livePct).toFixed(1)}%</span>
                </div>
                <Progress value={livePct} />
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="rounded border border-[#1a2842] bg-[#070d18] p-2">
                <div className="text-[11px] font-medium text-slate-400 mb-1.5">Original Input Video</div>
                {activeJob?.uploaded_video_url ? (
                  <video
                    key={activeJob.uploaded_video_url}
                    controls
                    className="w-full rounded max-h-60 bg-black"
                    src={`${API_BASE_URL}${activeJob.uploaded_video_url}`}
                  />
                ) : (
                  <div className="h-44 flex items-center justify-center text-xs text-slate-500">
                    No input video selected
                  </div>
                )}
              </div>

              <div className="rounded border border-[#1a2842] bg-[#070d18] p-2">
                <div className="text-[11px] font-medium text-slate-400 mb-1.5">Annotated Detection Video</div>
                {activeJob?.annotated_video_url ? (
                  <video
                    key={activeJob.annotated_video_url}
                    controls
                    className="w-full rounded max-h-60 bg-black"
                    src={`${API_BASE_URL}${activeJob.annotated_video_url}`}
                  />
                ) : (
                  <div className="h-44 flex items-center justify-center text-xs text-slate-500">
                    Run analysis to generate annotated MP4
                  </div>
                )}
              </div>
            </div>

            {/* Action / Export Bar */}
            {activeJob && (
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap gap-2">
                  {Object.entries(counts).map(([cls, cnt]) => (
                    <Badge key={cls} variant={cls === 'person' ? 'amber' : 'blue'}>
                      {cls}: {cnt}
                    </Badge>
                  ))}
                </div>
                <div className="flex flex-wrap gap-2">
                  {activeJob.annotated_video_url && (
                    <a
                      href={`${API_BASE_URL}${activeJob.annotated_video_url}`}
                      download={`${activeJob.id}_annotated.mp4`}
                    >
                      <Button variant="secondary" size="sm">
                        <Download className="h-3.5 w-3.5" />
                        Annotated MP4
                      </Button>
                    </a>
                  )}
                  <a href={`${API_BASE_URL}/api/detection/export/csv?job_id=${activeJob.id}`}>
                    <Button variant="secondary" size="sm">
                      <FileSpreadsheet className="h-3.5 w-3.5" />
                      Export CSV
                    </Button>
                  </a>
                  <a href={`${API_BASE_URL}/api/detection/export/geojson?job_id=${activeJob.id}`}>
                    <Button variant="secondary" size="sm">
                      <MapPin className="h-3.5 w-3.5" />
                      Export GeoJSON
                    </Button>
                  </a>
                </div>
              </div>
            )}

            {/* Edge Performance Metrics */}
            {edge.frames_inferred > 0 && (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-2 border-t border-[#1a2842] text-[11px]">
                <div className="rounded bg-[#09111f] p-2 border border-[#18253d]">
                  <div className="text-slate-400 flex items-center gap-1"><Cpu className="h-3 w-3" />Backend</div>
                  <div className="font-mono text-slate-100 mt-0.5 uppercase">{edge.backend}</div>
                </div>
                <div className="rounded bg-[#09111f] p-2 border border-[#18253d]">
                  <div className="text-slate-400">Inference FPS</div>
                  <div className="font-mono text-emerald-400 mt-0.5">{edge.avg_fps} fps</div>
                </div>
                <div className="rounded bg-[#09111f] p-2 border border-[#18253d]">
                  <div className="text-slate-400">Latency / Frame</div>
                  <div className="font-mono text-amber-300 mt-0.5">{edge.avg_inference_ms} ms</div>
                </div>
                <div className="rounded bg-[#09111f] p-2 border border-[#18253d]">
                  <div className="text-slate-400">Model Size</div>
                  <div className="font-mono text-slate-200 mt-0.5">{edge.model_size_mb} MB</div>
                </div>
                <div className="rounded bg-[#09111f] p-2 border border-[#18253d]">
                  <div className="text-slate-400">Peak RAM (RSS)</div>
                  <div className="font-mono text-sky-300 mt-0.5">{edge.peak_rss_mb} MB</div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Job Selector & Detections Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Uploaded Video Jobs</CardTitle>
            <CardDescription>Select a job to inspect detections</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 max-h-80 overflow-y-auto">
            {jobs.length > 0 ? (
              jobs.map((j) => (
                <button
                  key={j.id}
                  onClick={() => loadJobsAndResults(j.id)}
                  className={`w-full text-left rounded border p-2.5 text-xs transition-colors ${
                    activeJob?.id === j.id
                      ? 'border-amber-500/50 bg-amber-500/10'
                      : 'border-[#18253d] bg-[#09111f] hover:bg-[#111c30]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-200 truncate">{j.filename}</span>
                    <Badge variant={j.status === 'completed' ? 'green' : 'default'}>{j.status}</Badge>
                  </div>
                  <div className="text-[11px] font-mono text-slate-400 mt-1 flex justify-between">
                    <span>{j.total_detections} detections</span>
                    <span>{j.inference_backend}</span>
                  </div>
                </button>
              ))
            ) : (
              <div className="text-xs text-slate-500 py-6 text-center">No video jobs yet.</div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Detected Objects ({detections.length})</CardTitle>
            <CardDescription>Bounding boxes, timestamps, confidence, and WGS84 projection status</CardDescription>
          </CardHeader>
          <CardContent className="p-0 max-h-80 overflow-y-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#0a1222] text-slate-400 sticky top-0 border-b border-[#18253d]">
                <tr>
                  <th className="py-2 px-3">Class</th>
                  <th className="py-2 px-3">Conf</th>
                  <th className="py-2 px-3">Frame / Time</th>
                  <th className="py-2 px-3">BBox (xyxy)</th>
                  <th className="py-2 px-3">GPS &amp; Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#152238]">
                {detections.length > 0 ? (
                  detections.slice(0, 150).map((d) => (
                    <tr key={d.id} className="hover:bg-[#111c30]">
                      <td className="py-1.5 px-3 capitalize">
                        <Badge variant={d.class_name === 'person' ? 'amber' : 'blue'}>{d.class_name}</Badge>
                      </td>
                      <td className="py-1.5 px-3 font-mono">{(d.confidence * 100).toFixed(1)}%</td>
                      <td className="py-1.5 px-3 font-mono text-slate-400">
                        #{d.frame_number} ({d.timestamp_sec}s)
                      </td>
                      <td className="py-1.5 px-3 font-mono text-[11px] text-slate-400">
                        [{d.bbox.map((v) => Math.round(v)).join(', ')}]
                      </td>
                      <td className="py-1.5 px-3 font-mono text-[11px]">
                        {d.latitude != null ? (
                          <span className="text-emerald-300">
                            {d.latitude.toFixed(5)}, {d.longitude.toFixed(5)}{' '}
                            {d.georef_source?.includes('DEMO') && (
                              <span className="text-orange-300">(DEMO)</span>
                            )}
                          </span>
                        ) : (
                          <span className="text-slate-500">No telemetry</span>
                        )}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-500">
                      No detections for this video job yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
