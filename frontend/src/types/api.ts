// Mirrors backend/app/schemas.py. Keep in sync when the API changes.
export type RegionLevel = 'country' | 'state' | 'district' | 'city' | 'former_state'

export interface Page<T> { items: T[]; total: number; page: number; page_size: number }

export interface Source {
  id: string; name: string; provider: string; homepage_url: string; access_method: string
  requires_credentials: boolean; status: string; status_detail: string | null; terms_notes: string | null
}

export interface Indicator {
  id: string; dataset_id: string; name: string; short_name: string; description: string; unit: string
  comparability_key: string; granularity: string; aggregation: string; higher_is: 'better' | 'worse' | 'neutral'
  geographic_levels: string[]; methodology: string | null
}

export interface QualityComponent { key: string; label: string; value: number; weight: number; detail: string }
export interface Quality { score: number | null; grade: string | null; components: QualityComponent[]; not_applicable: string[]; disclaimer: string }

export interface DatasetSummary {
  id: string; title: string; summary: string; category: string; tags: string[]; provider: string; source_id: string
  license_name: string; update_frequency: string; geographic_levels: string[]; source_format: string; export_formats: string[]
  integration_status: string; temporal_start: string | null; temporal_end: string | null; record_count: number; region_count: number
  last_ingested_at: string | null; last_source_update_at: string | null; quality_score: number | null; quality_grade: string | null
}

export interface DatasetDetail extends DatasetSummary {
  description: string; source_url: string; license_url: string | null; attribution: string; citation: string | null
  methodology: string | null; caveats: string[]; schema_fields: { name: string; type: string; description: string }[]
  state_coverage: string[]; first_collected_at: string | null; expected_update_days: number | null
  quality: Quality | null; source: Source; indicators: Indicator[]
}

export interface Version {
  id: number; version_number: number; created_at: string; source_checksum: string | null; records_total: number
  records_inserted: number; records_updated: number; temporal_start: string | null; temporal_end: string | null
  validation: {
    rows_in?: number; rows_valid?: number; rows_rejected?: number; missing_values?: number; missing_pct?: number; duplicates?: number
    unmatched_regions?: number; issues?: Record<string, number>; examples?: Record<string, string[]>
    checks?: { name: string; passed: boolean; detail: string }[]
  }
  notes: string | null; ingestion_job_id: number | null
}

export interface DataRecord {
  indicator_id: string; region_id: string | null; region_name: string | null; station: string | null; period_start: string
  period_end: string; granularity: string; value: number | null; unit: string; quality_flag: string; attributes: Record<string, unknown>
}

export interface Region {
  id: string; name: string; level: RegionLevel; parent_id: string | null; state_id: string | null; iso_code: string | null
  area_km2: number | null; lon: number | null; lat: number | null
}

export interface RegionDetail extends Region {
  census_2011_code: string | null; name_variants: string[]; attributes: Record<string, unknown>; parent: Region | null
  state: Region | null; children_count: number; has_boundary: boolean; station_count: number
}

export interface SeriesPoint { t: string; value: number | null; n?: number | null; flag?: string | null }

export interface RegionIndicator {
  indicator: Indicator; dataset_title: string; latest_value: number | null; latest_period: string | null; granularity: string
  resolved_region_id: string; note: string | null; sparkline: SeriesPoint[]
}

export interface Series { region_id: string; resolved_region_id: string; indicator: Indicator; note: string | null; points: SeriesPoint[] }

export interface LegendBin { min: number; max: number; label: string; color_index: number }
export interface MapValues {
  indicator: Indicator; level: string; period: string | null; periods: string[]; values: Record<string, number>
  counts: Record<string, number>; legend: LegendBin[]; legend_kind: 'sequential' | 'categorical'
  coverage: { with_data: number; total: number }; note: string | null
}

export interface CompareSeries {
  region: Region; resolved_region_id: string | null; note: string | null; points: SeriesPoint[]
  summary: { latest: number | null; mean: number | null; min: number | null; max: number | null; count: number | null }
}
export interface CompareIndicator { indicator: Indicator; comparable: boolean; issues: string[]; series: CompareSeries[] }
export interface CompareResult { regions: Region[]; indicators: CompareIndicator[]; start: string | null; end: string | null; generated_at: string }

export interface Insight {
  id: string; rule: string; title: string; summary: string; kind: 'anomaly' | 'trend' | 'ranking' | 'contrast'
  direction: 'up' | 'down' | null; indicator_id: string; dataset_id: string; region_id: string | null; region_name: string | null
  related_region_ids: string[]; period_start: string; period_end: string; magnitude: number
  evidence: Record<string, any>; method: string; generated_at: string
}

export interface SearchHit { type: 'region' | 'dataset' | 'indicator' | 'insight'; id: string; title: string; subtitle: string | null; href: string; score: number }
export interface SearchResult { query: string; groups: Record<'regions' | 'datasets' | 'indicators' | 'insights', SearchHit[]> }

export interface Job {
  id: number; adapter: string; trigger: string; status: string; params: Record<string, unknown>; created_at: string
  started_at: string | null; finished_at: string | null; attempts: number; stats: Record<string, any>; error: string | null
}
export interface JobDetail extends Job { logs: { created_at: string; level: string; message: string; context: Record<string, unknown> }[] }

export interface Overview {
  datasets_integrated: number; datasets_total: number; sources: number; sources_active: number; regions: Record<string, number>
  records: number; stations: number; categories: { category: string; n: number; recs: number }[]
  coverage: { id: string; name: string; datasets: number }[]
  activity: { day: string; dataset_id: string; versions: number; inserted: number; updated: number }[]
  latest_versions: { dataset_id: string; title: string; category: string; version_number: number; created_at: string; records_inserted: number; records_updated: number }[]
  insights: number; generated_at: string
}

export interface Health { status: string; version: string; database: string; cache: string; last_ingestion: { adapter: string; status: string; finished_at: string } | null; time: string }

export interface StationFeature {
  type: 'Feature'; id: number; geometry: { type: 'Point'; coordinates: [number, number] }
  properties: { id: number; name: string; city: string; operator: string | null; city_region_id: string | null; district_id: string | null
    value: number | null; observed_at: string; flag: string; category: string | null; predominant: string | null }
}
export interface StationCollection { type: 'FeatureCollection'; latest: string | null; features: StationFeature[] }
