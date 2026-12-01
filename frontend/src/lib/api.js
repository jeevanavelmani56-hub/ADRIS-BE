import axios from 'axios'

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

export const api = axios.create({
  baseURL: `${API_BASE_URL}/api`,
  timeout: 120000,
})

export function getWebSocketUrl() {
  if (API_BASE_URL) {
    return `${API_BASE_URL.replace(/^http/, 'ws')}/ws/progress`
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/ws/progress`
}

export const fetchHealth = async () => (await api.get('/health')).data
export const fetchDashboardSummary = async () => (await api.get('/dashboard/summary')).data

// Video & Detection
export const uploadVideo = async (videoFile, telemetryFile = null) => {
  const form = new FormData()
  form.append('file', videoFile)
  if (telemetryFile) form.append('telemetry_file', telemetryFile)
  return (await api.post('/video/upload', form)).data
}
export const loadDemoVideo = async () => (await api.post('/video/demo')).data
export const listVideoJobs = async () => (await api.get('/video/jobs')).data
export const getVideoJob = async (jobId) => (await api.get(`/video/jobs/${jobId}`)).data
export const runDetection = async (payload) => (await api.post('/detection/run', payload)).data
export const stopDetection = async (jobId) => (await api.post('/detection/stop', { job_id: jobId })).data
export const fetchDetectionResults = async (params = {}) => (await api.get('/detection/results', { params })).data

// Damage Assessment
export const analyzeDamage = async (beforeFile, afterFile, gsd = 0.35) => {
  const form = new FormData()
  form.append('before_image', beforeFile)
  form.append('after_image', afterFile)
  form.append('gsd_meters_per_pixel', String(gsd))
  return (await api.post('/damage/analyze', form)).data
}
export const runDemoDamage = async () => (await api.post('/damage/demo')).data
export const fetchLatestDamage = async () => (await api.get('/damage/latest')).data

// FloodNet
export const fetchFloodNetStatus = async (split = null, limit = 20) =>
  (await api.get('/floodnet/status', { params: { split, limit } })).data
export const listFloodNetSamples = async (split = null, limit = 50, offset = 0) =>
  (await api.get('/floodnet/samples', { params: { split, limit, offset } })).data
export const analyzeFloodNetImage = async (imageFile, maskFile = null, method = 'auto') => {
  const form = new FormData()
  form.append('image', imageFile)
  if (maskFile) form.append('mask', maskFile)
  form.append('method', method)
  return (await api.post('/floodnet/analyze', form)).data
}
export const analyzeFloodNetSample = async (sampleId, method = 'auto') =>
  (await api.post('/floodnet/analyze-sample', { sample_id: sampleId, method })).data

// Geospatial & Georeferencing
export const fetchGeospatialData = async () => (await api.get('/geospatial/data')).data
export const fetchMapGeoJson = async () => (await api.get('/map/data')).data
export const loadDemoGis = async () => (await api.post('/geospatial/demo')).data
export const fetchOsmOverpass = async (latitude, longitude, radius_m = 1000) =>
  (await api.post('/geospatial/osm-fetch', { latitude, longitude, radius_m })).data
export const clearDemoData = async () => (await api.post('/geospatial/clear-demo')).data
export const evaluateGeoreference = async (payload) => (await api.post('/georeference/evaluate', payload)).data

// Multi-Agent AI
export const runAgentsPipeline = async (model = null) => (await api.post('/agents/run', model ? { model } : {})).data
export const fetchAgentsStatus = async () => (await api.get('/agents/status')).data

// Reports & Edge
export const fetchEmergencyReport = async () => (await api.get('/report/export')).data
export const exportOnnxModel = async (imgSize = 640) => (await api.post(`/edge/export-onnx?img_size=${imgSize}`)).data
