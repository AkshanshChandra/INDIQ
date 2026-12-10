import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import { AppShell, PageFallback } from '@/components/layout/AppShell'
import { LegacyProfileRedirect } from '@/seo/LegacyProfileRedirect'
import { SeoHead } from '@/seo/SeoHead'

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
const Intelligence = lazy(() => import('@/pages/intelligence/Intelligence'))
const ReportStudio = lazy(() => import('@/pages/reports/ReportStudio'))
const EconomyOverview = lazy(() => import('@/pages/economy/EconomyOverview'))
const EconomicProfile = lazy(() => import('@/pages/economy/EconomicProfile'))
const ComparisonStudio = lazy(() => import('@/pages/economy/ComparisonStudio'))
const EconomySources = lazy(() => import('@/pages/economy/EconomySources'))
const RegionPage = lazy(() => import('@/pages/seo/RegionPage'))
const StatesIndex = lazy(() => import('@/pages/seo/StatesIndex'))
const DistrictsIndex = lazy(() => import('@/pages/seo/DistrictsIndex'))
const ArticlesIndex = lazy(() => import('@/pages/seo/Articles').then((m) => ({ default: m.ArticlesIndex })))
const ArticlePage = lazy(() => import('@/pages/seo/Articles').then((m) => ({ default: m.ArticlePage })))
const AdminArticles = lazy(() => import('@/pages/admin/AdminArticles'))
const ArticleEditor = lazy(() => import('@/pages/admin/ArticleEditor'))
const ArticlePreview = lazy(() => import('@/pages/admin/ArticleEditor').then((m) => ({ default: m.ArticlePreviewPage })))
const EconomySection = lazy(() => import('@/pages/economy/EconomySection').then((m) => ({ default: m.EconomySection })))

export default function App() {
  return (
    <Suspense fallback={<PageFallback />}>
      <SeoHead />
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
          <Route path="/economy" element={<EconomyOverview />} />
          <Route path="/economy/states" element={<EconomySection kind="states" title="State Economy" />} />
          <Route path="/economy/districts" element={<EconomySection kind="districts" title="District Economy" />} />
          <Route path="/economy/industry" element={<EconomySection kind="theme" category="econ-industry" title="Industry and Business" />} />
          <Route path="/economy/agriculture" element={<EconomySection kind="theme" category="econ-agriculture" title="Agriculture" />} />
          <Route path="/economy/employment" element={<EconomySection kind="theme" category="econ-employment" title="Employment" />} />
          <Route path="/economy/infrastructure" element={<EconomySection kind="theme" category="econ-infrastructure" title="Infrastructure and Development" />} />
          <Route path="/economy/living-standards" element={<EconomySection kind="theme" category="econ-living" title="Living Standards" />} />
          <Route path="/economy/regions/:id" element={<LegacyProfileRedirect fallback={<EconomicProfile />} />} />
          <Route path="/india" element={<RegionPage india />} />
          <Route path="/states" element={<StatesIndex />} />
          <Route path="/states/:state" element={<RegionPage />} />
          <Route path="/states/:state/:district" element={<RegionPage />} />
          <Route path="/districts" element={<DistrictsIndex />} />
          <Route path="/articles" element={<ArticlesIndex />} />
          <Route path="/articles/category/:category" element={<ArticlesIndex />} />
          <Route path="/articles/:slug" element={<ArticlePage />} />
          <Route path="/admin" element={<Navigate to="/admin/articles" replace />} />
          <Route path="/admin/articles" element={<AdminArticles />} />
          <Route path="/admin/articles/:id" element={<ArticleEditor />} />
          <Route path="/admin/articles/:id/preview" element={<ArticlePreview />} />
          <Route path="/economy/compare" element={<ComparisonStudio />} />
          <Route path="/economy/sources" element={<EconomySources />} />
          <Route path="/intelligence" element={<Intelligence />} />
          <Route path="/intelligence/:id" element={<Intelligence />} />
          <Route path="/reports" element={<ReportStudio />} />
          <Route path="/reports/:id" element={<ReportStudio />} />
          <Route path="/developers" element={<DeveloperAPI />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  )
}
