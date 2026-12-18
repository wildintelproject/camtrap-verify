import type { Preferences } from '../api'
import type { WorkflowConfig } from '../types'

/** The parameters the settings give a new session its starting values for. */
export const START_KEYS = ['occasion_days', 'occasion_hours', 'gap_seconds', 'min_score', 'review_order', 'include_burst_context',
  'review_idle_seconds', 'classified_by', 'extended_confirmation', 'record_rejection_species'] as const

/** What the settings say, for the form of the setup: only the parameters, and only the ones that came. */
export function startingValues(p: Partial<Preferences>): Partial<WorkflowConfig> {
  return Object.fromEntries(START_KEYS.filter((k) => p[k] !== undefined).map((k) => [k, p[k]]))
}
