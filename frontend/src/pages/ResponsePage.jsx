import React, { useEffect, useState } from 'react'
import { AlertTriangle, Building, Download, Navigation, RefreshCw, ShieldCheck } from 'lucide-react'
import { API_BASE_URL, fetchEmergencyReport } from '@/lib/api'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

export function ResponsePage() {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(false)

  const loadReport = async () => {
    setLoading(true)
    try {
      const data = await fetchEmergencyReport()
      setReport(data)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadReport()
  }, [])

  const priorityZones = report?.priority_assessment?.priority_zones || []
  const actions = report?.response_plan?.recommended_actions || []
  const destinations = report?.response_plan?.suggested_destinations || []
  const warnings = report?.response_plan?.safety_warnings || []
  const facilities = report?.geospatial_facilities || []
  const roadSummary = report?.road_status_summary || {}
  const route = report?.recommended_passable_route

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-bold text-slate-100">Emergency Response Center</h1>
            {report?.is_demo_data && <Badge variant="demo">DEMO DATA</Badge>}
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            Priority zones, evacuation &amp; rescue actions, hospital/shelter capacities, and verified road accessibility.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" onClick={loadReport} disabled={loading}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Report
          </Button>
          <a href={`${API_BASE_URL}/api/report/export?download=true`}>
            <Button size="sm">
              <Download className="h-3.5 w-3.5" />
              Export JSON Report
            </Button>
          </a>
        </div>
      </div>

      {report?.human_verification_notice && (
        <div className="rounded-md border border-amber-500/35 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200 flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 shrink-0 text-amber-400" />
          <span>{report.human_verification_notice}</span>
        </div>
      )}

      {/* Priority Zones & Recommended Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Ranked Priority Zones ({priorityZones.length})</CardTitle>
            <CardDescription>Produced by Priority Assessment Agent</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {priorityZones.length > 0 ? (
              priorityZones.map((z) => (
                <div key={z.zone_id} className="rounded border border-[#18253d] bg-[#09111f] p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-100">{z.zone_name}</span>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-amber-300">Score: {z.priority_score}</span>
                      <Badge variant={z.severity === 'CRITICAL' ? 'red' : z.severity === 'HIGH' ? 'amber' : 'blue'}>
                        {z.severity}
                      </Badge>
                    </div>
                  </div>
                  <div className="text-[11px] text-slate-400">
                    People: {z.people_detected} | Vehicles: {z.vehicles_detected}
                    {z.latitude != null && ` | (${z.latitude.toFixed(4)}, ${z.longitude.toFixed(4)})`}
                  </div>
                  {z.reasons?.map((r, i) => (
                    <div key={i} className="text-[11px] text-slate-300">• {r}</div>
                  ))}
                </div>
              ))
            ) : (
              <div className="text-slate-400 py-6 text-center">
                Execute the Multi-Agent pipeline in AI Agent Control Center to rank priority zones.
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recommended Rescue &amp; Assessment Actions</CardTitle>
            <CardDescription>Explainable decision-support recommendations</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {actions.length > 0 ? (
              actions.map((act) => (
                <div key={act.action_id} className="rounded border border-[#18253d] bg-[#09111f] p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-sky-300">{act.action_id} — {act.target_zone}</span>
                    <Badge variant={act.priority === 'CRITICAL' ? 'red' : 'amber'}>{act.priority}</Badge>
                  </div>
                  <p className="text-slate-100 font-medium">{act.action}</p>
                  <p className="text-[11px] text-slate-400">Rationale: {act.rationale}</p>
                </div>
              ))
            ) : (
              <div className="text-slate-400 py-6 text-center">
                No response plan generated yet. Run the AI agents to create actionable recommendations.
              </div>
            )}

            {warnings.length > 0 && (
              <div className="rounded border border-red-500/30 bg-red-500/5 p-2.5 space-y-1 text-[11px] text-red-200">
                <div className="font-semibold flex items-center gap-1">
                  <AlertTriangle className="h-3.5 w-3.5" /> Safety Warnings
                </div>
                {warnings.map((w, i) => (
                  <div key={i}>• {w}</div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Hospitals, Shelters & Road Accessibility */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>
              <Building className="h-4 w-4 text-emerald-400" />
              Hospitals, Clinics, Shelters &amp; Fire Stations
            </CardTitle>
            <CardDescription>WGS84 geodesic distances from affected area</CardDescription>
          </CardHeader>
          <CardContent className="p-0 overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#0a1222] text-slate-400 border-b border-[#18253d]">
                <tr>
                  <th className="py-2 px-3">Facility</th>
                  <th className="py-2 px-3">Type</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 px-3">Distance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#152238]">
                {(facilities.length > 0 ? facilities : destinations).length > 0 ? (
                  facilities.map((fac) => (
                    <tr key={fac.id} className="hover:bg-[#111c30]">
                      <td className="py-2 px-3 font-medium text-slate-100">{fac.name}</td>
                      <td className="py-2 px-3 capitalize text-slate-300">{fac.feature_type.replace('_', ' ')}</td>
                      <td className="py-2 px-3">
                        <Badge variant={fac.status === 'operational' ? 'green' : 'amber'}>{fac.status}</Badge>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-300">
                        {fac.distance_from_incident_m != null ? `${fac.distance_from_incident_m} m` : '—'}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-slate-500">
                      Load GIS data on the Disaster GIS Map page to populate facilities.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              <Navigation className="h-4 w-4 text-sky-400" />
              Road Accessibility &amp; Routing
            </CardTitle>
            <CardDescription>Only verified passable roads are routed</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
              <div className="rounded bg-emerald-500/10 border border-emerald-500/30 p-2">
                <div className="text-emerald-300">Passable</div>
                <div className="text-base font-bold text-slate-100">{roadSummary.passable ?? 0}</div>
              </div>
              <div className="rounded bg-red-500/10 border border-red-500/30 p-2">
                <div className="text-red-300">Flooded / At Risk</div>
                <div className="text-base font-bold text-slate-100">
                  {(roadSummary.flooded ?? 0) + (roadSummary.potentially_flooded ?? 0)}
                </div>
              </div>
              <div className="rounded bg-slate-800/70 border border-slate-700 p-2">
                <div className="text-slate-300">Unknown Status</div>
                <div className="text-base font-bold text-slate-100">{roadSummary.unknown ?? 0}</div>
              </div>
              <div className="rounded bg-orange-500/10 border border-orange-500/30 p-2">
                <div className="text-orange-300">Blocked</div>
                <div className="text-base font-bold text-slate-100">{roadSummary.blocked ?? 0}</div>
              </div>
            </div>

            {route && (
              <div className="rounded border border-[#18253d] bg-[#09111f] p-2.5 text-[11px] space-y-1">
                <div className="font-semibold text-slate-200">
                  Route to {route.target_hospital || 'Nearest Hospital'}
                </div>
                {route.route_found ? (
                  <>
                    <div className="text-emerald-400">Passable corridor found ({route.distance_m} m)</div>
                    <div className="text-slate-400">Via: {route.roads_used?.join(' → ')}</div>
                  </>
                ) : (
                  <div className="text-amber-300">{route.reason}</div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
