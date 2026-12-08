import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'

import { AppShell, PageFallback } from '@/components/layout/AppShell'

const Landing = lazy(() => import('@/pages/Landing'))
const Dashboard = lazy(() => import('@/pages/Dashboard'))
const Explore = lazy(() => import('@/pages/Explore'))
const RegionDashboard = lazy(() => import('@/pages/RegionDashboard'))
const Datasets = lazy(() => import('@/pages/Datasets'))
const DatasetDetails = lazy(() => import('@/pages/DatasetDetails'))
const Compare = lazy(() => import('@/pages/Compare'))
const Insights = lazy(() => import('@/pages/Insights'))
const InsightDetail = lazy(() => import('@/pages/InsightDetail'))
const DeveloperAPI = lazy(() => import('@/pages/DeveloperAPI'))
const Settings = lazy(() => import('@/pages/Settings'))
const NotFound = lazy(() => import('@/pages/NotFound'))

export default function App() {
  return (
    <Suspense fallback={<PageFallback />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/explore" element={<Explore />} />
          <Route path="/regions/:id" element={<RegionDashboard />} />
          <Route path="/datasets" element={<Datasets />} />
          <Route path="/datasets/:id" element={<DatasetDetails />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/insights" element={<Insights />} />
          <Route path="/insights/:id" element={<InsightDetail />} />
          <Route path="/developers" element={<DeveloperAPI />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
