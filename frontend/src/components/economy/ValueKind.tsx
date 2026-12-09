import { Calculator, ClipboardList, Landmark, Users } from 'lucide-react'

import { Badge } from '@/components/ui/Badge'
import type { EconIndicator } from '@/types/api'

const ICON = { official_estimate: Landmark, survey_estimate: ClipboardList, census_count: Users, derived: Calculator } as const

/** Says what kind of number this is: an official estimate, a survey estimate, a census count or derived by INDIQ. */
export function ValueKindBadge({ indicator }: { indicator: Pick<EconIndicator, 'value_kind' | 'value_kind_label'> }) {
  const Icon = ICON[indicator.value_kind as keyof typeof ICON] ?? Landmark
  return <Badge tone={indicator.value_kind === 'derived' ? 'warning' : 'neutral'} icon={<Icon size={11} aria-hidden />}>{indicator.value_kind_label}</Badge>
}

export function RevisionBadge({ revision }: { revision?: string | null }) {
  if (!revision) return null
  const provisional = /advance|provisional/i.test(revision)
  return <Badge tone={provisional ? 'warning' : 'neutral'}>{revision.replace(' Estimates', '')}</Badge>
}
