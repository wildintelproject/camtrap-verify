import type {
  CrossSpecies, CrossSpeciesAnswer, DecisionsAnswer, DetectionEvent, DetectionEventAnswer, Frame, FrameAnswer, McClassifier, McJob, McLabels, McRunRequest, OccupancyRow,
  RecentSession, RecentSessionAnswer, RelinkStatus, SavedProgress, SavedProgressAnswer, Scalar, SpeciesStats, WorkflowConfig,
} from './types'

/** Told on window when the API refuses the page because the app did not open it (#156): App says so above everything. */
export const ACCESS_REFUSED = 'camtrap-access-refused'

let accessRefused = false
/** Whether the API has already refused the page: App reads it when it mounts, in case the refusal came first. */
export const wasAccessRefused = () => accessRefused
function tellAccessRefused(): void {
  accessRefused = true
  window.dispatchEvent(new Event(ACCESS_REFUSED))
}

/** The kind of a problem — 'trapper-certificate' —, the last part of its type, or undefined for one of no kind of its own (about:blank). */
export function kindOfProblem(problem: Pick<Problem, 'type'> | undefined): string | undefined {
  const type = problem?.type
  if (typeof type !== 'string') return undefined            // what comes from the network is not always a problem
  const at = type.lastIndexOf('#')
  return at >= 0 ? type.slice(at + 1) : undefined          // about:blank, or an address with no entry, has no kind
}

/** The problem an answer says, or undefined when it is not one (text, a proxy's page, a number). */
function problemOf(text: string): Problem | undefined {
  try {
    const body = JSON.parse(text)
    return body && typeof body === 'object' && !Array.isArray(body) ? (body as Problem) : undefined
  } catch {
    return undefined
  }
}

/** What an error answer says to the person: the detail of its problem, else its title, else the text as it came. */
export function failureMessage(text: string): string {
  const problem = problemOf(text)
  const said = problem?.detail ?? problem?.title
  return typeof said === 'string' ? said : text
}

/** Tells the app when a refusal read by hand (a fetch that does not go through ``req``) says the page was not opened by it. */
export function reportAccessRefused(body: string): void {
  try {
    if (kindOfProblem(JSON.parse(body)) === 'not-opened-by-the-app') tellAccessRefused()
  } catch { /* not JSON */ }
}

/** An error of the API, as a problem detail (RFC 9457, #163): what the backend answers every error with. ``type`` is the kind of the error,
 *  the same for every error of its kind; ``detail`` what happened, for the person; ``errors``, the fields of a request that is not valid. */
export interface Problem {
  type: string
  title: string
  status?: number
  detail?: string
  instance?: string
  errors?: { loc: (string | number)[]; msg: string; type: string }[]
}

/** What the settings page keeps between runs. The Trapper password is never kept. */
export interface Preferences {
  show_welcome: boolean
  expert: boolean
  data_dir: string
  output_dir: string
  trapper_url: string
  trapper_user: string
  trapper_verify_ssl: boolean
  log_level: 'ERROR' | 'WARNING' | 'INFO' | 'DEBUG'
  // the parameters a new session starts from (the names of a session's config)
  occasion_days: number
  occasion_hours: number
  gap_seconds: number
  min_score: number
  review_order: 'score' | 'time'
  include_burst_context: boolean
  review_idle_seconds: number
  classified_by: string
  extended_confirmation: boolean
  record_rejection_species: boolean
}

/** A saved set of all the preferences; the one ``active`` is what the app reads and saves. */
export interface ConfigInfo {
  id: string
  name: string
  path: string
  active: boolean
}

/** What a backup file holds and how much of it is already here (nothing has been written). */
/** What a backup made now would hold of the sessions, and what it would leave out and why. */
export interface BackupPlan {
  sessions: { folder: string; session_name: string | number | null }[]
  left_out: { folder: string; reason: 'unreadable' | 'too_large' | 'too_many' | 'not_restorable' }[]
}

export interface BackupContents {
  manifest: { app: string; app_version: string; created_at: string; version: number }
  settings: { new: number; same: number; different: number; ignored: number; items: { key: string; value: boolean | number | string; state: 'new' | 'same' | 'different' }[] }
  sessions: { folder: string; session_name: string; exists: boolean; blocked: boolean; invalid: boolean }[]
}

/** What putting a backup back did. */
export interface Restoration {
  settings: { added: number; replaced: number; kept: number; ignored: number }
  sessions: { added: number; replaced: number; kept: number; failed: { folder: string; error: string }[] }
}

/** Where the activity log is kept; ``level_override`` is the level the environment forces, if it does. */
export interface LogInfo {
  file: string
  exists: boolean
  level_override?: string | null
}

/** An error answered by the backend: ``status`` is its HTTP status, ``message`` the detail of its problem — what the page shows — and
 *  ``problem`` the problem itself, so that a page can tell one kind of error from another (``kind``: 'trapper-certificate', the
 *  certificate of a Trapper server cannot be verified). */
export class ApiError extends Error {
  status: number
  problem?: Problem
  constructor(message: string, status: number, problem?: Problem) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.problem = problem
  }

  /** The kind of the error, or undefined for one of no kind of its own (about:blank). */
  get kind(): string | undefined {
    return kindOfProblem(this.problem)
  }
}

/** An id or a date the backend read from a CSV, as text: it comes as a number when it looks like one, and the page compares ids as text. */
const text = (value: Scalar | undefined): string => (value == null ? '' : String(value))

function frame({ burstRepObsId, ...rest }: FrameAnswer): Frame {
  return { ...rest, obsId: text(rest.obsId), ts: text(rest.ts), ...(burstRepObsId == null ? {} : { burstRepObsId: String(burstRepObsId) }) }
}

function detectionEvent(event: DetectionEventAnswer): DetectionEvent {
  return { ...event, repObsId: text(event.repObsId), frames: event.frames.map(frame) }
}

function savedProgress(progress: SavedProgressAnswer): SavedProgress {
  return { ...progress, saved_at: text(progress.saved_at) }
}

function crossSpecies({ mediaID, observationID, source, ...rest }: CrossSpeciesAnswer): CrossSpecies {
  return {
    ...rest,
    ...(mediaID == null ? {} : { mediaID: String(mediaID) }),
    ...(observationID == null ? {} : { observationID: String(observationID) }),
    ...(source == null ? {} : { source: String(source) }),
  }
}

function recentSession({ session_name, study_start, study_end, ...rest }: RecentSessionAnswer): RecentSession {
  return {
    ...rest,
    ...(session_name == null ? {} : { session_name: String(session_name) }),
    study_start: study_start == null ? null : String(study_start),
    study_end: study_end == null ? null : String(study_end),
  }
}

async function req<T>(url: string, options?: RequestInit): Promise<T> {
  const r = await fetch(url, options)
  if (!r.ok) {
    const text = await r.text().catch(() => r.statusText)
    const problem = problemOf(text)
    if (kindOfProblem(problem) === 'not-opened-by-the-app') tellAccessRefused()
    throw new ApiError(failureMessage(text), r.status, problem)
  }
  return r.json() as Promise<T>
}

function post<T>(url: string, body: unknown): Promise<T> {
  return req<T>(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

function put<T>(url: string, body: unknown): Promise<T> {
  return req<T>(url, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export const api = {
  getState: () =>
    req<{ ready: boolean; config?: WorkflowConfig; default_output_dir?: string; session_dir?: string; relink?: RelinkStatus }>('/api/state'),

  setup: (config: WorkflowConfig) =>
    post<{ ok: boolean; n_candidates: number; n_combos: number }>('/api/setup', config),

  getSpecies: () =>
    req<SpeciesStats[]>('/api/species'),

  getEvents: (species: string, iteration: number) =>
    req<DetectionEventAnswer[]>(`/api/species/${species}/events?iteration=${iteration}`).then((events) => events.map(detectionEvent)),

  getReview: (species: string) =>
    req<DetectionEventAnswer[]>(`/api/species/${species}/review`).then((events) => events.map(detectionEvent)),

  updateDecisions: (species: string, confirmedKeys: string[]) =>
    put<{ success: boolean; confirmed: number }>(
      `/api/species/${species}/decisions`,
      { confirmed_keys: confirmedKeys },
    ),

  getTaxa: () => req<{ taxa: string[]; extra: string[] }>('/api/taxa'),

  getDecisions: (species: string, iteration: number) =>
    req<DecisionsAnswer>(`/api/decisions?species=${species}&iteration=${iteration}`).then((saved) => ({
      ...saved, confirmed: saved.confirmed.map(text), unsure: (saved.unsure ?? []).map(text),
    })),

  saveDecisions: (species: string, iteration: number, confirmed: string[], unsure: string[] = [], corrections: Record<string, string> = {}, decisionTimes: Record<string, number> = {}) =>
    post<{ success: boolean; done: boolean; next_iteration: number | null; remaining: number }>(
      '/api/decisions',
      { species, iteration, confirmed, unsure, corrections, decision_times: decisionTimes },
    ),

  getCross: (siteId: string, occasion: number) =>
    req<{ species: CrossSpeciesAnswer[] }>(
      `/api/cross?site_id=${encodeURIComponent(siteId)}&occasion=${occasion}`,
    ).then((cross) => ({ ...cross, species: cross.species.map(crossSpecies) })),

  addCross: (body: { species: string; site_id: string; occasion: number; media_id: string; observation_id: string; source_species: string }) =>
    post<{ success: boolean; key: string; added?: boolean }>('/api/cross', body),

  removeCross: (species: string, siteId: string, occasion: number) =>
    req<{ success: boolean; removed: number }>(
      `/api/cross?species=${encodeURIComponent(species)}&site_id=${encodeURIComponent(siteId)}&occasion=${occasion}`,
      { method: 'DELETE' },
    ),

  getPending: (species: string) =>
    req<DetectionEventAnswer[]>(`/api/species/${species}/pending`).then((events) => events.map(detectionEvent)),

  settlePending: (species: string, confirmed: string[], rejectedKeys: string[]) =>
    post<{ success: boolean; confirmed: number; rejected: number; pending?: number }>(
      `/api/species/${species}/pending`, { confirmed, rejected_keys: rejectedKeys },
    ),

  getProgress: (species: string, mode: 'rounds' | 'pending', iteration: number) =>
    req<{ progress: SavedProgressAnswer | null }>(`/api/species/${species}/progress?mode=${mode}&iteration=${iteration}`)
      .then((saved) => ({ ...saved, progress: saved.progress && savedProgress(saved.progress) })),

  saveProgress: (species: string, body: Omit<SavedProgress, 'saved_at'>, keepalive = false) =>
    req<{ success: boolean; saved_at: string | null; n: number }>(`/api/species/${species}/progress`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      keepalive,
    }),

  reopenRound: (species: string) =>
    post<{ success: boolean; iteration: number; restored: number }>(`/api/species/${species}/reopen`, {}),

  rejectBurst: (mediaId: string) =>
    post<{ success: boolean; removed: string[] }>('/api/reject', { mediaId }),

  unreject: (media: string[]) =>
    post<{ success: boolean }>('/api/unreject', { media }),

  getRejected: () =>
    req<{ rejected: string[] }>('/api/rejected'),

  inspectDir: (path: string) =>
    req<{
      species: string[]
      study_start: string | null
      study_end: string | null
      datapackage_errors: string[] | null
      vernacular_names: Record<string, Record<string, string>>
    }>(`/api/fs/inspect?path=${encodeURIComponent(path)}`),

  checkImages: (camtrapDir: string, imageBaseDir: string, flatSearch = false) =>
    req<{
      total: number
      missing: number
      permission_denied: number
      examples: string[]
      ambiguous: { mediaID: string; fileName: string; deploymentID: string; candidates: string[] }[]
    }>(
      `/api/fs/check-images?camtrap_dir=${encodeURIComponent(camtrapDir)}&image_base_dir=${encodeURIComponent(imageBaseDir)}&flat_search=${flatSearch}`,
    ),

  getResults: () =>
    req<{
      session_dir: string
      output_dir: string
      total: number
      confirmed: number
      rejected: number
      unverified: number
      pending?: number
      by_species: { species: string; confirmed: number; rejected: number; pending?: number; unverified: number }[]
      datapackage_generated: boolean
      datapackage_fabricated_fields: string[]
    }>('/api/results'),

  getOccupancy: () =>
    req<OccupancyRow[]>('/api/results/occupancy'),

  loadSession: (session_dir: string) =>
    post<{ ok: boolean; session_dir: string; config: unknown; relink: RelinkStatus }>('/api/session/load', { session_dir }),

  importSession: (zipPath: string) =>
    post<{ ok: boolean; session_dir: string; relink: RelinkStatus }>('/api/session/import', { zip_path: zipPath }),

  relinkSession: (camtrapDir: string, imageBaseDir: string, flatSearch: boolean) =>
    post<{ ok: boolean; relink: RelinkStatus }>('/api/session/relink', {
      camtrap_dir: camtrapDir, image_base_dir: imageBaseDir, flat_search: flatSearch,
    }),

  setClassifiedBy: (classified_by: string) =>
    put<{ classified_by: string }>('/api/session/classified-by', { classified_by }),

  renameSession: (session_dir: string, name: string) =>
    put<{ session_dir: string; session_name: string }>('/api/session/name', { session_dir, name }),


  mcLabels: (body: { classifiers: McClassifier[]; date_start?: string | null; date_end?: string | null }) =>
    post<McLabels>('/api/multiclassifier/labels', body),

  mcGroups: (species: string[], labels: string[]) =>
    post<{ groups: Record<string, string[]>; aliases?: Record<string, string> }>(
      '/api/multiclassifier/groups', { species, labels }),

  mcRun: (body: McRunRequest) =>
    post<{ job_id: string; out_dir: string }>('/api/multiclassifier/run', body),

  mcJob: (jobId: string) =>
    req<McJob>(`/api/multiclassifier/jobs/${jobId}`),

  mcDefaults: () =>
    req<{ output_dir: string }>('/api/multiclassifier/defaults'),

  getRecentSessions: () =>
    req<RecentSessionAnswer[]>('/api/session/recent').then((sessions) => sessions.map(recentSession)),

  getPreferences: () =>
    req<Preferences>('/api/preferences'),

  configs: () => req<ConfigInfo[]>('/api/preferences/configs'),

  addConfig: (name: string) => post<ConfigInfo[]>('/api/preferences/configs', { name }),

  activateConfig: (id: string) => post<ConfigInfo[]>(`/api/preferences/configs/${encodeURIComponent(id)}/activate`, {}),

  getLogInfo: () => req<LogInfo>('/api/log/info'),

  backupUrl: (withSessions: boolean) => `/api/backup?sessions=${withSessions}`,

  backupPlan: (withSessions: boolean) => req<BackupPlan>(`/api/backup/plan?sessions=${withSessions}`),
  readBackup: (zipPath: string) => post<BackupContents>('/api/backup/read', { zip_path: zipPath }),

  restoreBackup: (zipPath: string, replace: boolean) => post<Restoration>('/api/backup/restore', { zip_path: zipPath, replace }),

  clearLog: () => req<{ deleted: number }>('/api/log', { method: 'DELETE' }),

  savePreferences: (changes: Partial<Preferences>) =>
    post<Preferences>('/api/preferences', changes),

  setShowWelcome: (show: boolean) =>
    post<Preferences>('/api/preferences/show-welcome', { show_welcome: show }),

  trapperLogin: (url: string, username: string, password: string, verifySsl = true) =>
    post<{ ok: boolean; base_url: string; research_projects_count: number }>(
      '/api/trapper/login', { url, username, password, verify_ssl: verifySsl },
    ),

  trapperResearchProjects: () =>
    req<{ results: { pk: number; name: string; acronym: string }[] }>(
      '/api/trapper/research-projects',
    ),

  trapperClassificationProjects: (researchProjectPk: number) =>
    req<{ results: { pk: number; name: string; is_active: boolean }[] }>(
      `/api/trapper/classification-projects/${researchProjectPk}`,
    ),

  trapperGenerate: (classificationProjectPk: number) =>
    post<{ task_id: string }>('/api/trapper/generate', { classification_project_pk: classificationProjectPk, output_dir: '' }),

  trapperGenerateStatus: (taskId: string) =>
    req<{ status: 'running' | 'done' | 'error'; path: string | null; error: string | null }>(
      `/api/trapper/generate/${taskId}`,
    ),

  convertDeepfaune: (csvPath: string, minScore: number) =>
    post<{ camtrap_dir: string; label_col: string; score_col: string }>(
      '/api/convert/deepfaune',
      { csv_path: csvPath, min_score: minScore },
    ),

  csvHeaders: (path: string) =>
    req<{ columns: string[] }>(`/api/fs/csv-headers?path=${encodeURIComponent(path)}`),

  csvLabels: (path: string, col: string) =>
    req<{ labels: string[]; prefilled: Record<string, string> }>(
      `/api/fs/csv-labels?path=${encodeURIComponent(path)}&col=${encodeURIComponent(col)}`,
    ),

  convertCsv: (body: {
    csv_path: string
    col_filename: string
    col_datetime: string
    col_label: string
    col_score?: string | null
    col_site?: string | null
    species_map: Record<string, string>
  }) => post<{ camtrap_dir: string }>('/api/convert/csv', body),

  openFolder: () =>
    req<{ ok: boolean; path: string }>('/api/open-folder', { method: 'POST' }),

  checkVersion: () =>
    req<{ current: string; latest: string | null; update_available: boolean; release_url: string | null; error?: string | null }>('/api/version'),

  checkHealth: async (): Promise<boolean> => {
    try {
      const r = await fetch('/api/health')
      return r.ok
    } catch {
      return false
    }
  },
}
