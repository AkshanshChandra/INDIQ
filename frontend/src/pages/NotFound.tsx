import { Compass } from 'lucide-react'
import { Link } from 'react-router-dom'

import { buttonClass } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/States'

export default function NotFound() {
  return (
    <EmptyState title="This page doesn't exist" icon={<Compass size={18} />} className="mt-16"
      action={<Link to="/dashboard" className={buttonClass('primary')}>Go to overview</Link>}>
      The link may be outdated. Insights, for example, are regenerated after each data refresh.
    </EmptyState>
  )
}
