import type { ReactNode } from 'react'
import { Navigate, useLocation, useParams } from 'react-router-dom'

import { regionPath } from './paths'

/** /economy/regions/:id -> the region's canonical URL (/india, /states/..., /states/.../...), keeping the query. */
export function LegacyProfileRedirect({ fallback }: { fallback: ReactNode }) {
  const { id = '' } = useParams()
  const { search } = useLocation()
  const target = regionPath(id)
  return target.startsWith('/economy/regions/') ? <>{fallback}</> : <Navigate to={target + search} replace />
}
