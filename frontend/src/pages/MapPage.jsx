import React, { useCallback, useEffect, useState } from 'react'
import {
  CircleMarker,
  MapContainer,
  Polygon,
  Polyline,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from 'react-leaflet'
import {
  Compass,
  Download,
  Layers,
  MapPin,
  RefreshCw,
  Ruler,
  Sparkles,
  Trash2,
} from 'lucide-react'
import {
  API_BASE_URL,
  clearDemoData,
  evaluateGeoreference,
  fetchGeospatialData,
  fetchMapGeoJson,
  fetchOsmOverpass,
  loadDemoGis,
} from '@/lib/api'
import { useSystem } from '@/context/SystemContext'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

function CursorTracker({ onMove }) {
  useMapEvents({
    mousemove(e) {
      onMove({ lat: e.latlng.lat, lng: e.latlng.lng })
    },
  })
  return null
}

function AutoFitBounds({ center }) {
  const map = useMap()
  useEffect(() => {
    if (center) {
      map.setView(center, 15)
    }
  }, [center?.[0], center?.[1]])
  return null
}

const ROAD_COLORS = {
  passable: '#10b981',
  flooded: '#ef4444',
  potentially_flooded: '#f97316',
  blocked: '#dc2626',
  unknown: '#94a3b8',
}

export function MapPage() {
  const { refreshSummary } = useSystem()
  const [gisData, setGisData] = useState(null)
  const [mapGeoJson, setMapGeoJson] = useState(null)
  const [selectedFeature, setSelectedFeature] = useState(null)
  const [cursor, setCursor] = useState({ lat: 29.7604, lng: -95.3698 })
  const [tileMode, setTileMode] = useState('dark')
  const [evalReport, setEvalReport] = useState(null)
  const [busy, setBusy] = useState(false)

  const [layers, setLayers] = useState({
    people: true,
    vehicles: true,
    buildings: true,
    floodZones: true,
    facilities: true,
    roads: true,
    route: true,
  })

  const loadAll = useCallback(async () => {
    try {
      const [gis, geo] = await Promise.all([fetchGeospatialData(), fetchMapGeoJson()])
      setGisData(gis)
      setMapGeoJson(geo)
    } catch {
      // handled gracefully
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const handleLoadDemoGis = async () => {
    setBusy(true)
    try {
      await loadDemoGis()
      await loadAll()
      await refreshSummary()
    } finally {
      setBusy(false)
    }
  }

  const handleFetchOsm = async () => {
    setBusy(true)
    try {
      const [lat, lng] = centerCoords
      await fetchOsmOverpass(lat, lng, 1000)
      await loadAll()
      await refreshSummary()
    } finally {
      setBusy(false)
    }
  }

  const handleClearDemo = async () => {
    setBusy(true)
    try {
      await clearDemoData()
      await loadAll()
      await refreshSummary()
      setSelectedFeature(null)
    } finally {
      setBusy(false)
    }
  }

  const handleRunDemoAccuracy = async () => {
    const res = await evaluateGeoreference({ use_demo_validation_set: true })
    setEvalReport(res)
  }

  const handleDownloadCombinedGeoJson = () => {
    if (!mapGeoJson) return
    const blob = new Blob([JSON.stringify(mapGeoJson, null, 2)], { type: 'application/geo+json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'adris_disaster_intelligence.geojson'
    a.click()
    URL.revokeObjectURL(url)
  }

  const features = mapGeoJson?.features || []
  const detectionPoints = features.filter((f) => f.properties?.feature_type === 'detection')
  const peoplePoints = detectionPoints.filter((f) => f.properties?.class_name === 'person')
  const vehiclePoints = detectionPoints.filter((f) =>
    ['car', 'bus', 'truck'].includes(f.properties?.class_name)
  )

  const floodZones = gisData?.flood_zones || []
  const buildings = gisData?.buildings || []
  const facilities = gisData?.facilities || []
  const roads = gisData?.roads || []
  const route = gisData?.recommended_route

  const centerCoords = gisData?.incident_centroid
    ? [gisData.incident_centroid.latitude, gisData.incident_centroid.longitude]
    : detectionPoints[0]
    ? [detectionPoints[0].geometry.coordinates[1], detectionPoints[0].geometry.coordinates[0]]
    : [29.7615, -95.3695]

  const toggleLayer = (key) => setLayers((prev) => ({ ...prev, [key]: !prev[key] }))

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-100">Disaster Intelligence Map</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Georeferenced UAV detections, flood polygons, OSM facilities, and passability-verified road networks.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" onClick={handleLoadDemoGis} disabled={busy}>
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            Load Demo Flood GIS
          </Button>
          <Button variant="secondary" size="sm" onClick={handleFetchOsm} disabled={busy}>
            <RefreshCw className="h-3.5 w-3.5 text-sky-400" />
            Query OSM Overpass
          </Button>
          <Button variant="outline" size="sm" onClick={handleClearDemo} disabled={busy}>
            <Trash2 className="h-3.5 w-3.5" />
            Clear Demo
          </Button>
          <Button variant="secondary" size="sm" onClick={handleDownloadCombinedGeoJson}>
            <Download className="h-3.5 w-3.5" />
            GeoJSON Export
          </Button>
          <a href={`${API_BASE_URL}/api/detection/export/geojson`}>
            <Button variant="outline" size="sm">Detections GeoJSON</Button>
          </a>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        {/* Left Controls */}
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>
                <Layers className="h-4 w-4 text-amber-400" />
                Map Layers &amp; Tiles
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              <div className="flex gap-1.5 pb-2 border-b border-[#1a2842]">
                <Button
                  size="sm"
                  variant={tileMode === 'dark' ? 'primary' : 'secondary'}
                  onClick={() => setTileMode('dark')}
                  className="flex-1"
                >
                  Dark Tactical
                </Button>
                <Button
                  size="sm"
                  variant={tileMode === 'osm' ? 'primary' : 'secondary'}
                  onClick={() => setTileMode('osm')}
                  className="flex-1"
                >
                  OpenStreetMap
                </Button>
              </div>

              {[
                { key: 'people', label: `People (${peoplePoints.length})`, color: 'bg-amber-400' },
                { key: 'vehicles', label: `Vehicles (${vehiclePoints.length})`, color: 'bg-sky-400' },
                { key: 'buildings', label: `Buildings (${buildings.length})`, color: 'bg-orange-400' },
                { key: 'floodZones', label: `Flood Zones (${floodZones.length})`, color: 'bg-red-500' },
                { key: 'facilities', label: `Hospitals & Shelters (${facilities.length})`, color: 'bg-emerald-400' },
                { key: 'roads', label: `Road Network (${roads.length})`, color: 'bg-slate-400' },
                { key: 'route', label: 'Passable Rescue Route', color: 'bg-emerald-300' },
              ].map((item) => (
                <label key={item.key} className="flex items-center justify-between cursor-pointer py-0.5">
                  <span className="flex items-center gap-2 text-slate-200">
                    <span className={`h-2.5 w-2.5 rounded-full ${item.color}`} />
                    {item.label}
                  </span>
                  <input
                    type="checkbox"
                    checked={layers[item.key]}
                    onChange={() => toggleLayer(item.key)}
                    className="accent-amber-500"
                  />
                </label>
              ))}

              <div className="pt-2 border-t border-[#1a2842] text-[11px] font-mono text-slate-400 flex items-center gap-1.5">
                <Compass className="h-3.5 w-3.5 text-sky-400" />
                <span>
                  {cursor.lat.toFixed(6)}, {cursor.lng.toFixed(6)}
                </span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>
                <MapPin className="h-4 w-4 text-sky-400" />
                Selected Feature Details
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs space-y-1.5">
              {selectedFeature ? (
                <>
                  <div className="font-semibold text-slate-100">{selectedFeature.title}</div>
                  {selectedFeature.is_demo && <Badge variant="demo">DEMO DATA</Badge>}
                  <pre className="mt-2 rounded bg-[#070d18] border border-[#18253d] p-2 text-[11px] font-mono text-slate-300 overflow-x-auto max-h-48">
                    {JSON.stringify(selectedFeature.details, null, 2)}
                  </pre>
                </>
              ) : (
                <p className="text-slate-400">Click any marker, road, or flood polygon on the map to inspect attributes.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>
                <Ruler className="h-4 w-4 text-amber-400" />
                Georeferencing Accuracy Eval
              </CardTitle>
              <CardDescription>Ground-truth error metrics (never assumes 10m unvalidated)</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              <Button size="sm" variant="secondary" className="w-full" onClick={handleRunDemoAccuracy}>
                <RefreshCw className="h-3.5 w-3.5" />
                Run Ground-Truth Eval (DEMO GCPs)
              </Button>
              {evalReport && (
                <div className="space-y-1.5 font-mono text-[11px] bg-[#09111f] p-2.5 rounded border border-[#18253d]">
                  {evalReport.is_demo && <Badge variant="demo">DEMO GCP SET</Badge>}
                  <div>Mean Error: {evalReport.mean_error_m} m</div>
                  <div>Median Error: {evalReport.median_error_m} m</div>
                  <div>RMSE: {evalReport.rmse_m} m</div>
                  <div>95th Percentile: {evalReport.p95_error_m} m</div>
                  <div>Max Error: {evalReport.max_error_m} m</div>
                  <div className={evalReport.meets_10m_p95_threshold ? 'text-emerald-400' : 'text-amber-300'}>
                    {evalReport.validation_note}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Leaflet Map */}
        <Card className="lg:col-span-3 overflow-hidden">
          <div className="h-[680px] w-full relative">
            <MapContainer center={centerCoords} zoom={15} className="h-full w-full z-0">
              <AutoFitBounds center={centerCoords} />
              <CursorTracker onMove={setCursor} />

              {tileMode === 'dark' ? (
                <TileLayer
                  attribution='&copy; OpenStreetMap contributors &copy; CARTO'
                  url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
                />
              ) : (
                <TileLayer
                  attribution='&copy; OpenStreetMap contributors'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
              )}

              {/* Flood Polygons */}
              {layers.floodZones &&
                floodZones.map((fz) => {
                  const ring = fz.geometry.coordinates[0].map(([lng, lat]) => [lat, lng])
                  return (
                    <Polygon
                      key={fz.id}
                      positions={ring}
                      pathOptions={{ color: '#ef4444', fillColor: '#38bdf8', fillOpacity: 0.25, weight: 2 }}
                      eventHandlers={{
                        click: () => setSelectedFeature({ title: fz.name, is_demo: fz.is_demo, details: fz }),
                      }}
                    >
                      <Popup>
                        <strong>{fz.name}</strong>
                        <br />
                        Area: {fz.properties?.area_sq_m} m²
                      </Popup>
                    </Polygon>
                  )
                })}

              {/* Buildings */}
              {layers.buildings &&
                buildings.map((b) => {
                  const ring = b.geometry.coordinates[0].map(([lng, lat]) => [lat, lng])
                  const affected = b.status === 'potentially_affected'
                  return (
                    <Polygon
                      key={b.id}
                      positions={ring}
                      pathOptions={{
                        color: affected ? '#f97316' : '#64748b',
                        fillColor: affected ? '#f97316' : '#475569',
                        fillOpacity: 0.35,
                        weight: 1.5,
                      }}
                      eventHandlers={{
                        click: () => setSelectedFeature({ title: b.name, is_demo: b.is_demo, details: b }),
                      }}
                    />
                  )
                })}

              {/* Roads */}
              {layers.roads &&
                roads.map((rd) => {
                  const coords = rd.geometry.coordinates.map(([lng, lat]) => [lat, lng])
                  const color = ROAD_COLORS[rd.effective_status] || '#94a3b8'
                  const dashed = rd.effective_status === 'unknown' || rd.effective_status === 'blocked'
                  return (
                    <Polyline
                      key={rd.id}
                      positions={coords}
                      pathOptions={{ color, weight: 4, dashArray: dashed ? '6 6' : undefined, opacity: 0.9 }}
                      eventHandlers={{
                        click: () => setSelectedFeature({ title: rd.name, is_demo: rd.is_demo, details: rd }),
                      }}
                    >
                      <Popup>
                        <strong>{rd.name}</strong>
                        <br />
                        Status: {rd.effective_status}
                      </Popup>
                    </Polyline>
                  )
                })}

              {/* Passable Rescue Route */}
              {layers.route && route?.route_found && route.coordinates?.length > 1 && (
                <Polyline
                  positions={route.coordinates}
                  pathOptions={{ color: '#34d399', weight: 6, opacity: 0.9 }}
                >
                  <Popup>
                    Verified Passable Route to {route.target_hospital} ({route.distance_m} m)
                  </Popup>
                </Polyline>
              )}

              {/* Facilities */}
              {layers.facilities &&
                facilities.map((fac) => (
                  <CircleMarker
                    key={fac.id}
                    center={[fac.latitude, fac.longitude]}
                    radius={8}
                    pathOptions={{
                      color: '#ffffff',
                      weight: 2,
                      fillColor:
                        fac.feature_type === 'hospital' || fac.feature_type === 'clinic'
                          ? '#ef4444'
                          : fac.feature_type === 'shelter'
                          ? '#10b981'
                          : '#f97316',
                      fillOpacity: 0.95,
                    }}
                    eventHandlers={{
                      click: () => setSelectedFeature({ title: fac.name, is_demo: fac.is_demo, details: fac }),
                    }}
                  >
                    <Popup>
                      <strong>{fac.name}</strong> ({fac.feature_type})
                      <br />
                      Distance: {fac.distance_from_incident_m ?? 'N/A'} m
                    </Popup>
                  </CircleMarker>
                ))}

              {/* People Detections */}
              {layers.people &&
                peoplePoints.map((p, i) => (
                  <CircleMarker
                    key={`p_${i}`}
                    center={[p.geometry.coordinates[1], p.geometry.coordinates[0]]}
                    radius={5}
                    pathOptions={{ color: '#f59e0b', fillColor: '#fbbf24', fillOpacity: 0.9, weight: 1.5 }}
                    eventHandlers={{
                      click: () =>
                        setSelectedFeature({
                          title: `Detected Person (${(p.properties.confidence * 100).toFixed(1)}%)`,
                          is_demo: p.properties.is_demo,
                          details: p.properties,
                        }),
                    }}
                  />
                ))}

              {/* Vehicle Detections */}
              {layers.vehicles &&
                vehiclePoints.map((v, i) => (
                  <CircleMarker
                    key={`v_${i}`}
                    center={[v.geometry.coordinates[1], v.geometry.coordinates[0]]}
                    radius={5}
                    pathOptions={{ color: '#0284c7', fillColor: '#38bdf8', fillOpacity: 0.9, weight: 1.5 }}
                    eventHandlers={{
                      click: () =>
                        setSelectedFeature({
                          title: `Detected ${v.properties.class_name} (${(v.properties.confidence * 100).toFixed(1)}%)`,
                          is_demo: v.properties.is_demo,
                          details: v.properties,
                        }),
                    }}
                  />
                ))}
            </MapContainer>
          </div>
        </Card>
      </div>
    </div>
  )
}
