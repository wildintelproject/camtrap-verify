import type { Preferences } from '../api'
import type { WorkflowConfig } from '../types'

/** The parameters the settings give a new session its starting values for. */
export const START_KEYS = ['occasion_days', 'occasion_hours', 'gap_seconds', 'min_score', 'review_order', 'include_burst_context',
  'review_idle_seconds', 'classified_by', 'extended_confirmation', 'record_rejection_species'] as const

/** What the sampling step does not show in normal mode: it comes from the settings, never from the session left, which would be inherited unseen. */
const HIDDEN_IN_NORMAL = ['gap_seconds', 'review_order', 'include_burst_context', 'review_idle_seconds', 'classified_by',
  'extended_confirmation', 'record_rejection_species'] as const

/**
 * Where a new session starts from: the session left, if there is one (to repeat an analysis, with a name of its own), and
 * else the parameters of the settings. The session wins: the settings are what a first session starts from — but not, in normal mode, for what the
 * wizard does not show.
 */
export function sessionStart(left: WorkflowConfig | null | undefined, prefs: Partial<Preferences> | null): Partial<WorkflowConfig> {
  if (left) {
    const start: Partial<WorkflowConfig> = { ...left, session_name: '' }      // a new session must not inherit the old name
    // a session imported by an earlier version says its own camtrap_dp_verified: the next one must not be made inside it
    if (/[\\/]camtrap_dp_verified[\\/]?$/.test(start.output_dir ?? '')) start.output_dir = ''
    if (prefs?.expert !== false) return start
    for (const key of HIDDEN_IN_NORMAL) delete start[key]
    const settings = startingValues(prefs)
    return {
      ...start, ...Object.fromEntries(HIDDEN_IN_NORMAL.filter((k) => settings[k] !== undefined).map((k) => [k, settings[k]])),
      min_score_by_species: {}, output_dir: '',
    }
  }
  return prefs ? startingValues(prefs) : {}
}

/** What the settings say, for the form of the setup: only the parameters, and only the ones that came. */
export function startingValues(p: Partial<Preferences>): Partial<WorkflowConfig> {
  return Object.fromEntries(START_KEYS.filter((k) => p[k] !== undefined).map((k) => [k, p[k]]))
}
