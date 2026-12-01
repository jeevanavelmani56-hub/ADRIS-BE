import React from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { SystemProvider } from '@/context/SystemContext'
import { CommandLayout } from '@/components/layout/CommandLayout'
import { DashboardPage } from '@/pages/DashboardPage'
import { DronePage } from '@/pages/DronePage'
import { MapPage } from '@/pages/MapPage'
import { DamagePage } from '@/pages/DamagePage'
import { FloodNetPage } from '@/pages/FloodNetPage'
import { AgentsPage } from '@/pages/AgentsPage'
import { ResponsePage } from '@/pages/ResponsePage'
import { SettingsPage } from '@/pages/SettingsPage'

export default function App() {
  return (
    <SystemProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<CommandLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="drone" element={<DronePage />} />
            <Route path="map" element={<MapPage />} />
            <Route path="damage" element={<DamagePage />} />
          <Route path="floodnet" element={<FloodNetPage />} />
            <Route path="agents" element={<AgentsPage />} />
            <Route path="response" element={<ResponsePage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </SystemProvider>
  )
}
