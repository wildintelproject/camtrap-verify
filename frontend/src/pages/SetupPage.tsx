import { cleanSpeciesCutoffs } from '../utils/minScore'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PAGE_CLASS, PageTitle } from '../components/PageBar'
import WizardStep from '../components/WizardStep'
import { TRAIL_ICONS, usePageTrail } from '../components/Trail'
import { useTranslation } from 'react-i18next'
import { api, ApiError } from '../api'
import DirectoryPicker from '../components/DirectoryPicker'
import MultiClassifierForm, { type McParams } from '../components/MultiClassifierForm'
import OccasionLength from '../components/OccasionLength'
import { occasionDuration } from '../utils/occasionDuration'
import { wholeNumber } from '../utils/integer'
import CsvImportForm from '../components/CsvImportForm'
import type { WorkflowConfig } from '../types'
import { sessionStart } from '../utils/startingValues'

interface Props { onSetup: () => void }

/** What the Trapper form starts with: the settings fill what is still this. */
const TRAPPER_START = { url: '', user: '', password: '', verifySsl: true, researchProject: '', classificationProject: '' }

const DEFAULT: WorkflowConfig = {
  camtrap_dir: '',
  image_base_dir: '',
  flat_search: false,
  output_dir: '',
  target_species: [],
  study_start: '',
  study_end: '',
  occasion_days: 5,
  occasion_hours: 0,
  total_iterations: 100000,
  gap_seconds: 60,
  min_score: 0.5,
  min_score_by_species: {},
  session_name: '',
  include_burst_context: false,
  classified_by: 'expert_review',
  extended_confirmation: false,
  record_rejection_species: false,
  review_idle_seconds: 120,
  review_order: 'score',
}

const inputClass = 'w-full px-4 py-2.5 text-sm rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100 focus:outline-none focus:ring-1 focus:ring-blue-500 font-mono'
const labelClass = 'block text-sm font-semibold mb-1.5 text-zinc-700 dark:text-zinc-300'
const hintClass  = 'text-xs text-zinc-500 dark:text-zinc-400 mt-1'
const btnOutline = 'px-4 text-sm border border-zinc-300 dark:border-zinc-600 text-zinc-700 dark:text-zinc-300 rounded-xl py-2.5 hover:bg-zinc-100 dark:hover:bg-zinc-700 transition-colors disabled:opacity-50'
const btnPrimary = 'px-6 text-sm bg-blue-600 text-white rounded-xl py-2.5 hover:bg-blue-700 transition-colors'
const btnOutlineSm = 'px-3 py-1 text-xs border border-zinc-300 dark:border-zinc-600 text-zinc-700 dark:text-zinc-300 rounded hover:bg-zinc-100 dark:hover:bg-zinc-700 transition-colors'
const outputBrowseBtn = 'px-5 py-2.5 text-sm font-semibold rounded-xl border border-zinc-300 dark:border-zinc-700 text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800 flex-shrink-0 flex items-center gap-2'
const browseBtn = 'px-3 py-2 text-sm border border-l-0 border-zinc-300 dark:border-zinc-700 text-zinc-700 dark:text-zinc-300 rounded-r hover:bg-zinc-100 dark:hover:bg-zinc-700 transition-colors disabled:opacity-50 flex-shrink-0 flex items-center'

function SmallSpinner() {
  return <div className="w-4 h-4 border border-zinc-500 border-t-zinc-200 rounded-full animate-spin" />
}

// Where the data can come from, with the icon and the colour of each
const SOURCES = [
  { value: 'local', title: 'setup.source_local', desc: 'setup.source_local_desc',
    tone: 'border-amber-300 bg-amber-50 text-amber-600 dark:border-amber-700/60 dark:bg-amber-950/40 dark:text-amber-400',
    icon: <path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V7z" /> },
  { value: 'trapper', title: 'setup.source_trapper', desc: 'setup.source_trapper_desc',
    tone: 'border-sky-300 bg-sky-50 text-sky-600 dark:border-sky-700/60 dark:bg-sky-950/40 dark:text-sky-400',
    icon: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9s1.3-6.5 3.8-9z" /></> },
] as const

// The formats of the data of this computer
const FORMATS = [
  { value: 'camtrapdp', emoji: '📁', title: 'setup.local_format_camtrapdp', desc: 'setup.local_format_camtrapdp_desc' },
  { value: 'deepfaune', emoji: '🤖', title: 'setup.local_format_deepfaune', desc: 'setup.local_format_deepfaune_desc' },
  { value: 'csv', emoji: '📊', title: 'setup.local_format_csv', desc: 'setup.local_format_csv_desc' },
  { value: 'multiclassifier', emoji: '🧩', title: 'setup.local_format_mc', desc: 'setup.local_format_mc_desc' },
] as const

const sectionClass = 'text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 mb-2'
const choiceClass = (chosen: boolean) => `rounded-xl border text-left transition-colors ${chosen
  ? 'border-blue-500 bg-blue-50 dark:bg-blue-950/40'
  : 'border-zinc-300 dark:border-zinc-700 hover:border-blue-500 dark:hover:border-blue-500'}`

// The key each language of the application has in the vernacularNames of a package
const NAME_LANGUAGES: Record<string, string> = { es: 'spa', en: 'eng', de: 'deu', pl: 'pol' }

const REVIEW = 4          // the last step: what is going to be done, before it is done

export default function SetupPage({ onSetup }: Props) {
  const navigate = useNavigate()
  const { t, i18n } = useTranslation()
  usePageTrail({ title: t('navbar.setup'), icon: TRAIL_ICONS.setup })

  function formatDate(iso: string): string {
    const [y, m, d] = iso.split('-').map(Number)
    return new Date(y, m - 1, d).toLocaleDateString(i18n.language, {
      day: 'numeric', month: 'long', year: 'numeric',
    })
  }

  const STEP_LABELS: string[] = t('setup.steps', { returnObjects: true }) as string[]

  const [step, setStep] = useState(0)
  const [form, setForm] = useState<WorkflowConfig>(DEFAULT)
  const hoursMode = (form.occasion_hours ?? 0) > 0     // occasions in hours instead of days
  const cutoffs = form.min_score_by_species ?? {}      // per-species minimum detection confidence
  const [availableSpecies, setAvailableSpecies] = useState<string[]>([])
  const [selectedSpecies, setSelectedSpecies] = useState<Set<string>>(new Set())
  const [dataRange, setDataRange] = useState<{ min: string; max: string } | null>(null)
  const inspected = useRef('')    // the dataset the species, their names and the period on show come from
  const [sourceType, setSourceType] = useState<'local' | 'trapper' | null>(null)
  const [trapperForm, setTrapperForm] = useState(TRAPPER_START)
  const trapperAttempt = useRef(0)
  const [trapperConn, setTrapperConn] = useState<{ status: 'idle' | 'testing' | 'ok' | 'error'; message: string }>({ status: 'idle', message: '' })
  const [trapperResearchProjects, setTrapperResearchProjects] = useState<{ pk: number; name: string; acronym: string }[]>([])
  const [trapperClassificationProjects, setTrapperClassificationProjects] = useState<{ pk: number; name: string; is_active: boolean }[]>([])
  const [loadingClassProjects, setLoadingClassProjects] = useState(false)
  const [generating, setGenerating] = useState(false)
  const generation = useRef(0)    // the generation being waited for; an older one is given up
  const [generated, setGenerated] = useState<{ path: string; project: string } | null>(null)   // the last package made from Trapper
  const [genError, setGenError] = useState<string | null>(null)
  const [localFormat, setLocalFormat] = useState<'camtrapdp' | 'deepfaune' | 'csv' | 'multiclassifier' | null>(null)
  // Dataset made by "Classifiers and reference": period, occasions, gap and minimum confidence
  // were fixed when it was scored and cannot change here.
  const [mcLocked, setMcLocked] = useState(false)
  const [commonNames, setCommonNames] = useState<Record<string, Record<string, string>>>({})   // as the data says them
  const [simple, setSimple] = useState(false)          // normal mode: the sampling step asks for the essential only
  const [mcFilter, setMcFilter] = useState<string | null>(null)
  const [deepfauneForm, setDeepfauneForm] = useState({ csvPath: '' })
  const [converting, setConverting] = useState(false)
  const [convertError, setConvertError] = useState<string | null>(null)
  const [deepfauneColumnsInfo, setDeepfauneColumnsInfo] = useState<{ label_col: string; score_col: string } | null>(null)
  const [datapackageErrors, setDatapackageErrors] = useState<string[] | null>(null)
  const [defaultOutputDir, setDefaultOutputDir] = useState('')    // where a session goes when the box is empty (the settings may say)
  const [dataDir, setDataDir] = useState('')    // where the pickers of local data open (the settings)
  const [picker, setPicker] = useState<'camtrap_dir' | 'img_base_dir' | 'df_csv' | 'output_dir' | null>(null)
  const [inspecting, setInspecting] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [stepError, setStepError] = useState<string | null>(null)
  const [imageCheck, setImageCheck] = useState<{ total: number; missing: number; permission_denied: number; ambiguous: { fileName: string }[] } | null>(null)
  const [checkingImages, setCheckingImages] = useState(false)

  // The Trapper form comes filled in with what the settings keep (never the password), and a new session starts from
  // the session left, if there is one (to repeat an analysis), else from the parameters of the settings. One read of each.
  useEffect(() => {
    void Promise.allSettled([api.getState(), api.getPreferences()]).then(([state, preferences]) => {
      const prefs = preferences.status === 'fulfilled' ? preferences.value : null
      // What comes late fills what the user has not touched (still the starting value) and nothing else.
      if (prefs) {
        setDataDir(prefs.data_dir)
        setSimple(prefs.expert === false)
        setTrapperForm((f) => ({
          ...f, url: f.url || prefs.trapper_url, user: f.user || prefs.trapper_user,
          verifySsl: f.verifySsl === TRAPPER_START.verifySsl ? prefs.trapper_verify_ssl : f.verifySsl,
        }))
      }
      if (state.status === 'fulfilled' && state.value?.default_output_dir) setDefaultOutputDir(state.value.default_output_dir)
      const config = state.status === 'fulfilled' ? state.value?.config : null
      const start = sessionStart(config, prefs)
      setForm((f) => ({
        ...f,
        // only what is of the form: a config.json holds more (where the session is, figures of its dataset)
        ...Object.fromEntries(Object.entries(start).filter(([k]) => k in DEFAULT && f[k as keyof typeof f] === DEFAULT[k as keyof typeof DEFAULT])),
      }))
      if (config) {
        setSelectedSpecies((s) => (s.size > 0 ? s : new Set(config.target_species)))
        setAvailableSpecies((a) => (a.length > 0 ? a : config.target_species))
      }
    })
  }, [])

  useEffect(() => {
    if (!(step === 0 && sourceType === 'local' && localFormat === 'camtrapdp' && form.camtrap_dir.trim())) {
      setImageCheck(null)
      setCheckingImages(false)
      return
    }
    let cancelled = false
    setCheckingImages(true)
    const handle = setTimeout(() => {
      api.checkImages(form.camtrap_dir, form.image_base_dir, form.flat_search)
        .then((r) => { if (!cancelled) setImageCheck(r) })
        .catch(() => { if (!cancelled) setImageCheck(null) })
        .finally(() => { if (!cancelled) setCheckingImages(false) })
    }, 500)
    return () => { cancelled = true; clearTimeout(handle) }
  }, [step, sourceType, localFormat, form.camtrap_dir, form.image_base_dir, form.flat_search])

  // The server goes on with the package, but the wizard stops waiting for it and takes nothing from it
  function abandonGeneration() {
    generation.current++
    setGenerating(false)
    setGenError(null)
  }

  useEffect(() => () => { generation.current++ }, [])    // also when the page is left

  function set<K extends keyof WorkflowConfig>(key: K, value: WorkflowConfig[K]) {
    setForm((f) => ({ ...f, [key]: value }))
  }

  // Read a dataset and show what it says. Nothing of a dataset read before is left, also when this one cannot be read.
  // Returns the period of its data.
  async function inspect(path: string): Promise<{ min: string; max: string } | null> {
    setInspecting(true)
    let info: Awaited<ReturnType<typeof api.inspectDir>> | null = null
    try {
      info = await api.inspectDir(path)
    } catch { /* the user can go on by hand */ }
    finally { setInspecting(false) }
    const replaces = inspected.current !== '' && inspected.current !== path
    inspected.current = info ? path : ''
    setAvailableSpecies(info?.species ?? [])
    setSelectedSpecies(new Set(info?.species))
    setDatapackageErrors(info?.datapackage_errors ?? null)
    setCommonNames(info?.vernacular_names ?? {})
    const range = info?.study_start && info.study_end ? { min: info.study_start, max: info.study_end } : null
    setDataRange(range)
    if (range || replaces) {
      set('study_start', range?.min ?? '')
      set('study_end', range?.max ?? '')
    }
    return range
  }

  async function handleDirSelected(path: string) {
    if (picker === 'camtrap_dir') {
      set('camtrap_dir', path)
      setPicker(null)
      await inspect(path)
    } else if (picker === 'img_base_dir') {
      set('image_base_dir', path)
      setPicker(null)
    } else if (picker === 'df_csv') {
      setDeepfauneForm(f => ({ ...f, csvPath: path }))
      setPicker(null)
    } else if (picker === 'output_dir') {
      set('output_dir', path)
      setPicker(null)
    }
  }

  // Both DeepFaune and Custom CSV write filePath unresolved (see
  // deepfaune_to_camtrapdp / generic_csv_to_camtrapdp) -- conversion just
  // produces a plain CamtrapDP directory, so after it the wizard drops into
  // the same "CamtrapDP directory" panel as Option A instead of jumping to
  // Species: camtrap_dir is pre-filled, image_base_dir is left for the user
  // to fill in explicitly (not pre-filled), and resolve_media_path takes it
  // from there exactly like a CamtrapDP directory picked directly.
  async function afterConversion(camtrap_dir: string) {
    set('camtrap_dir', camtrap_dir)
    await inspect(camtrap_dir)
    setStepError(null)
    setLocalFormat('camtrapdp')
  }

  async function handleDeepfauneConvert() {
    setConverting(true)
    setConvertError(null)
    try {
      const { camtrap_dir, label_col, score_col } = await api.convertDeepfaune(
        deepfauneForm.csvPath,
        form.min_score,
      )
      setDeepfauneColumnsInfo({ label_col, score_col })
      await afterConversion(camtrap_dir)
    } catch (e) {
      setConvertError(e instanceof Error ? e.message : t('setup.err_unknown'))
    } finally {
      setConverting(false)
    }
  }

  function validate(currentDataRange: { min: string; max: string } | null): string | null {
    if (step === 0 && !form.camtrap_dir.trim()) return t('setup.err_no_dir')
    if (step === 0 && imageCheck && imageCheck.ambiguous.length > 0)
      return t('setup.err_ambiguous_images', { count: imageCheck.ambiguous.length })
    if (step === 1 && selectedSpecies.size === 0) return t('setup.err_no_species')
    if (step === 2) {
      if (!form.study_start) return t('setup.err_no_start')
      if (!form.study_end)   return t('setup.err_no_end')
      if (form.study_start > form.study_end) return t('setup.err_dates_order')
      if (currentDataRange) {
        if (form.study_start < currentDataRange.min)
          return t('setup.err_start_too_early', { date: form.study_start, min: currentDataRange.min })
        if (form.study_end > currentDataRange.max)
          return t('setup.err_end_too_late', { date: form.study_end, max: currentDataRange.max })
      }
    }
    if (step === 3) {
      // one outside 0 to 1 would not be sent: said here instead of dropped
      const usable = cleanSpeciesCutoffs(form.min_score_by_species, selectedSpecies)
      const wrong = [...selectedSpecies].find((sp) => form.min_score_by_species?.[sp] !== undefined && usable[sp] === undefined)
      if (wrong) return t('setup.err_species_cutoff', { species: wrong })
    }
    return null
  }

  // The combined dataset was scored with its own study period, occasion length and event gap:
  // the session must use the same ones, and its probabilities are already filtered, so no
  // minimum confidence is applied.
  async function afterMcConversion(camtrap_dir: string, p: McParams) {
    await afterConversion(camtrap_dir)
    setForm((f) => ({
      ...f,
      study_start: p.study_start,
      study_end: p.study_end,
      occasion_days: p.occasion_days,
      occasion_hours: p.occasion_hours ?? 0,
      gap_seconds: p.gap_seconds,
      min_score: 0,
      min_score_by_species: {},
      image_base_dir: p.images_dir || f.image_base_dir,
    }))
    setDataRange({ min: p.study_start, max: p.study_end })
    setSelectedSpecies(new Set(p.species))
    setMcLocked(true)
    setMcFilter(p.filter_mode ?? null)
  }

  async function goNext() {
    let currentDataRange = dataRange
    if (step === 0 && form.camtrap_dir.trim() && form.camtrap_dir !== inspected.current) {
      currentDataRange = await inspect(form.camtrap_dir)
    }
    const err = validate(currentDataRange)
    if (err) { setStepError(err); return }
    abandonGeneration()
    setStepError(null)
    // The study period of a combined dataset was set when combining the classifiers: skip that step.
    setStep((s) => (mcLocked && s + 1 === 2 ? 3 : s + 1))
  }

  const stepStatus = (i: number) => (step === i ? 'open' : i < step ? 'done' : 'locked')

  function goTo(i: number) {
    setStepError(null)
    setStep(i)
  }

  // A combination of classifiers ends up as a CamtrapDP directory: the card that stays chosen is the one that was picked
  const chosenFormat = mcLocked ? 'multiclassifier' : localFormat

  function chooseSource(value: 'local' | 'trapper') {
    if (value === sourceType) return
    abandonGeneration()
    setStepError(null)
    setConvertError(null)
    setSourceType(value)
    setLocalFormat(null)
    setMcLocked(false)
  }

  function chooseFormat(value: (typeof FORMATS)[number]['value']) {
    if (value === chosenFormat) return
    setStepError(null)
    setConvertError(null)
    setLocalFormat(value)
    setMcLocked(false)
  }

  function goBack() {
    setStepError(null)
    if (step === 0 && sourceType === 'local' && localFormat !== null) {
      setLocalFormat(null)
      setConvertError(null)
      setMcLocked(false)
    } else if (step === 0 && sourceType !== null) {
      abandonGeneration()
      setSourceType(null)
      setLocalFormat(null)
      setMcLocked(false)
    } else if (step === 0) {
      navigate('/welcome')
    } else {
      setStep((s) => (mcLocked && s - 1 === 2 ? 1 : s - 1))
    }
  }

  async function handleSubmit() {
    setSubmitting(true)
    setStepError(null)
    try {
      await api.setup({
        ...form,
        target_species: [...selectedSpecies],
        min_score_by_species: cleanSpeciesCutoffs(form.min_score_by_species, selectedSpecies),
      })
      onSetup()
      navigate('/species')
    } catch (e) {
      setStepError(e instanceof Error ? e.message : t('setup.err_unknown'))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleResearchProjectChange(pk: string) {
    abandonGeneration()
    setTrapperForm(f => ({ ...f, researchProject: pk, classificationProject: '' }))
    setTrapperClassificationProjects([])
    if (!pk) return
    setLoadingClassProjects(true)
    try {
      const { results } = await api.trapperClassificationProjects(Number(pk))
      setTrapperClassificationProjects(results)
    } catch {
      setTrapperClassificationProjects([])
    } finally {
      setLoadingClassProjects(false)
    }
  }

  async function handleGenerate() {
    const cpk = Number(trapperForm.classificationProject)
    const run = ++generation.current
    setGenerating(true)
    setGenError(null)
    try {
      const { task_id } = await api.trapperGenerate(cpk)

      // Poll until the background task finishes
      while (true) {
        await new Promise<void>(r => setTimeout(r, 2000))
        if (run !== generation.current) return
        const taskStatus = await api.trapperGenerateStatus(task_id)
        if (run !== generation.current) return
        if (taskStatus.status === 'done' && taskStatus.path) {
          const extractedPath = taskStatus.path
          set('camtrap_dir', extractedPath)
          setGenerated({ path: extractedPath, project: String(cpk) })

          // Inspect the extracted CamtrapDP to pre-fill species and dates
          await inspect(extractedPath)
          if (run !== generation.current) return

          setStepError(null)
          setStep(1)
          break
        }
        if (taskStatus.status === 'error') {
          throw new Error(taskStatus.error ?? t('setup.err_unknown'))
        }
      }
    } catch (e) {
      if (run === generation.current) setGenError(e instanceof Error ? e.message : String(e))
    } finally {
      if (run === generation.current) setGenerating(false)
    }
  }

  async function handleTestConn() {
    const { url, user, password, verifySsl } = trapperForm
    abandonGeneration()
    const attempt = ++trapperAttempt.current            // a change of the form meanwhile makes this answer stale
    setTrapperConn({ status: 'testing', message: '' })
    setTrapperResearchProjects([])
    setTrapperForm(f => ({ ...f, researchProject: '', classificationProject: '' }))
    try {
      const res = await api.trapperLogin(url, user, password, verifySsl)
      const { results } = await api.trapperResearchProjects()
      if (attempt !== trapperAttempt.current) return
      setTrapperResearchProjects(results)
      setTrapperConn({
        status: 'ok',
        message: t('setup.trapper_conn_ok_detail', { count: res.research_projects_count }),
      })
    } catch (e) {
      if (attempt !== trapperAttempt.current) return
      setTrapperConn({
        status: 'error',
        message: e instanceof ApiError && e.kind === 'trapper-certificate'
          ? t('setup.trapper_ssl_error')
          : e instanceof Error ? e.message : t('setup.trapper_conn_error_generic'),
      })
    }
  }

  function toggleSpecies(sp: string) {
    setSelectedSpecies((prev) => {
      const next = new Set(prev)
      if (next.has(sp)) next.delete(sp)
      else next.add(sp)
      return next
    })
  }

  // ── Wizard ────────────────────────────────────────────────────────────────
  const notices = (<>
      {stepError && (
        <div className="px-4 py-2 rounded bg-red-50 dark:bg-red-950 border border-red-200 dark:border-red-800 text-red-700 dark:text-red-300 text-sm mb-4">
          {stepError}
        </div>
      )}

      {deepfauneColumnsInfo && (
        <div className="px-4 py-2 rounded bg-blue-50 dark:bg-blue-950 border border-blue-200 dark:border-blue-800 text-blue-700 dark:text-blue-300 text-sm mb-4">
          {t('setup.deepfaune_columns_detected', {
            label: deepfauneColumnsInfo.label_col,
            score: deepfauneColumnsInfo.score_col,
          })}
        </div>
      )}

      {datapackageErrors && datapackageErrors.length > 0 && (
        <div className="px-4 py-2 rounded bg-amber-50 dark:bg-amber-950 border border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300 text-sm mb-4">
          <p className="font-medium">{t('setup.datapackage_invalid', { count: datapackageErrors.length })}</p>
          <ul className="list-disc list-inside mt-1">
            {datapackageErrors.slice(0, 5).map((e, i) => <li key={i}>{e}</li>)}
          </ul>
        </div>
      )}
  </>)

  // The package of the classification project that is chosen is already there: go on without making it again
  const packageReady = sourceType === 'trapper' && generated !== null && generated.path === form.camtrap_dir
    && generated.project === trapperForm.classificationProject

  const ownButtons = step === 0 && sourceType === 'local' && (localFormat === 'deepfaune' || localFormat === 'csv' || localFormat === 'multiclassifier')

  const navigation = !ownButtons && (
    <>
      <div className="flex justify-between mt-6 pt-5 border-t border-zinc-200 dark:border-zinc-700">
        <button type="button" className={btnOutline} onClick={goBack}>
          {step === 0 && sourceType === null ? t('setup.back_welcome') : t('setup.back')}
        </button>
        {(step === 0 && sourceType === null) || (step === 0 && sourceType === 'local' && localFormat === null) || (step === 0 && sourceType === 'trapper' && !packageReady) ? (
          <div />
        ) : (
          <button type="button" className={btnPrimary} onClick={goNext} disabled={inspecting}>
            {t('setup.next')}
          </button>
        )}
      </div>
    </>
  )

  // What each step says once it is done, and what the last one reviews
  // In the language of the application, else in English, else none
  const commonName = (sp: string) => commonNames[sp]?.[NAME_LANGUAGES[i18n.language.slice(0, 2)]] ?? commonNames[sp]?.eng
  const speciesCount = t(selectedSpecies.size === 1 ? 'setup.species_count_one' : 'setup.species_count_other', { count: selectedSpecies.size })
  const sourceName = sourceType === 'trapper' ? 'Trapper' : t(mcLocked ? 'setup.local_format_mc' : 'setup.local_format_camtrapdp')
  const sourceSummary = [sourceName, form.camtrap_dir].filter(Boolean).join(' · ')
  const speciesSummary = `${speciesCount}: ${[...selectedSpecies].sort().join(', ')}`
  const periodSummary = form.study_start && form.study_end ? `${formatDate(form.study_start)} – ${formatDate(form.study_end)}` : ''
  const occasion = occasionDuration(t, form.occasion_days, form.occasion_hours)
  const minScore = mcLocked ? t('setup.mc_locked_score') : form.min_score.toFixed(2)
  const paramsSummary = [form.session_name, occasion, minScore].filter(Boolean).join(' · ')
  const onOff = (v: boolean | undefined) => t(v ? 'setup.review_yes' : 'setup.review_no')
  const speciesCutoffs = Object.entries(cleanSpeciesCutoffs(form.min_score_by_species, selectedSpecies))
  const reviewRows: [string, string][] = [
    [t('session_name.label'), form.session_name || t('setup.review_no_name')],
    [t('setup.label_data_dir'), form.camtrap_dir],
    ...(form.image_base_dir ? [[t('setup.label_image_base_dir'), form.image_base_dir] as [string, string]] : []),
    [STEP_LABELS[1], speciesSummary],
    [STEP_LABELS[2], periodSummary],
    [t('setup.label_occasion_length'), occasion],
    [t('setup.label_min_score'), minScore],
    [t('setup.label_output_dir'), form.output_dir || defaultOutputDir || t('setup.review_default_folder')],
    ...(simple ? [] : [
      [t('setup.label_gap'), String(form.gap_seconds)],
      ...(speciesCutoffs.length ? [[t('setup.label_min_score_by_species'), speciesCutoffs.map(([sp, v]) => `${sp}: ${v}`).join(', ')]] : []),
      [t('setup.label_review_order'), t(form.review_order === 'time' ? 'setup.review_order_time' : 'setup.review_order_score')],
      [t('setup.label_classified_by'), form.classified_by],
      [t('setup.label_review_idle_seconds'), String(form.review_idle_seconds)],
      [t('setup.label_extended_confirmation'), onOff(form.extended_confirmation)],
      [t('setup.label_record_rejection_species'), onOff(form.record_rejection_species)],
      [t('setup.label_burst_context'), onOff(form.include_burst_context)],
    ] as [string, string][]),
  ]

  return (
    <div className={PAGE_CLASS}>
    <PageTitle title={t('navbar.setup')} description={t('setup.page_description')} />

      <WizardStep n={1} title={STEP_LABELS[0]} description={t('setup.step0_source_desc')} status={stepStatus(0)}
        canEdit={!submitting} onEdit={() => goTo(0)} summary={sourceSummary}>
        {step === 0 && (<>
          {notices}
          {/* ── Step 0a: the source and, for this computer, the format; what is chosen stays on show ── */}
          {step === 0 && (
            <div className="mb-6">
              <p className={sectionClass}>{t('setup.section_source')}</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {SOURCES.map((o) => (
                  <button key={o.value} type="button" aria-pressed={sourceType === o.value} onClick={() => chooseSource(o.value)}
                    className={`flex items-center gap-4 p-4 ${choiceClass(sourceType === o.value)}`}>
                    <span className={`w-11 h-11 flex items-center justify-center rounded-lg border shrink-0 ${o.tone}`}>
                      <svg aria-hidden="true" className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round">{o.icon}</svg>
                    </span>
                    <span className="min-w-0">
                      <strong className="block text-zinc-900 dark:text-zinc-100">{t(o.title)}</strong>
                      <span className="block text-zinc-500 dark:text-zinc-400 text-sm">{t(o.desc)}</span>
                    </span>
                  </button>
                ))}
              </div>

              {sourceType === 'local' && (<>
                <p className={`${sectionClass} mt-5`}>{t('setup.section_format')}</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {FORMATS.map((o) => (
                    <button key={o.value} type="button" title={t(o.desc)} aria-pressed={chosenFormat === o.value} onClick={() => chooseFormat(o.value)}
                      className={`flex flex-col items-start gap-2 p-4 ${choiceClass(chosenFormat === o.value)}`}>
                      <span aria-hidden="true" className="text-2xl">{o.emoji}</span>
                      <strong className="text-sm text-zinc-900 dark:text-zinc-100">{t(o.title)}</strong>
                    </button>
                  ))}
                </div>
              </>)}
            </div>
          )}

          {/* ── Step 0b: Trapper form ── */}
          {step === 0 && sourceType === 'trapper' && (() => {
            const tf = trapperForm
            const setTF = (k: keyof typeof tf, v: string | boolean) => {
              abandonGeneration()
              const changesServer = k === 'url' || k === 'user' || k === 'password' || k === 'verifySsl'
              // another server or account: the projects chosen belong to the one before
              setTrapperForm(f => ({ ...f, [k]: v, ...(changesServer ? { researchProject: '', classificationProject: '' } : {}) }))
              if (changesServer) {
                trapperAttempt.current++                    // a test in progress no longer counts
                setTrapperConn({ status: 'idle', message: '' })
                setTrapperResearchProjects([])
                setTrapperClassificationProjects([])
              }
            }
            const hasProject = tf.researchProject !== ''
            const canTest = tf.url !== '' && tf.user !== '' && tf.password !== ''
            const isTesting = trapperConn.status === 'testing'
            const canGenerate = trapperConn.status === 'ok' && tf.classificationProject !== ''
            return (
              <div>
                {/* Connection */}
                <h4 className="text-base font-semibold mb-4 text-zinc-700 dark:text-zinc-300 flex items-center gap-2">
                  <span className="w-5 h-5 rounded-full bg-zinc-200 dark:bg-zinc-700 text-xs flex items-center justify-center font-bold">1</span>
                  {t('setup.trapper_conn_title')}
                </h4>

                <div className="mb-4">
                  <label className={labelClass}>{t('setup.trapper_url')}</label>
                  <input
                    className={inputClass}
                    placeholder="https://trapper.example.com"
                    value={tf.url}
                    onChange={e => setTF('url', e.target.value)}
                    autoComplete="url"
                  />
                </div>

                <div className="grid grid-cols-2 gap-4 mb-4">
                  <div>
                    <label className={labelClass}>{t('setup.trapper_user')}</label>
                    <input
                      className={inputClass}
                      placeholder={t('setup.trapper_user_placeholder')}
                      value={tf.user}
                      onChange={e => setTF('user', e.target.value)}
                      autoComplete="username"
                    />
                  </div>
                  <div>
                    <label className={labelClass}>{t('setup.trapper_password')}</label>
                    <input
                      type="password"
                      className={inputClass}
                      placeholder="••••••••"
                      value={tf.password}
                      onChange={e => setTF('password', e.target.value)}
                      autoComplete="current-password"
                    />
                  </div>
                </div>

                <div className="mb-4">
                  <button
                    type="button"
                    role="switch"
                    aria-checked={!tf.verifySsl}
                    onClick={() => setTF('verifySsl', !tf.verifySsl)}
                    className="flex items-start gap-3 w-full text-left group"
                  >
                    <span
                      className={`mt-0.5 relative flex-shrink-0 w-10 h-6 rounded-full transition-colors ${
                        !tf.verifySsl ? 'bg-blue-600' : 'bg-zinc-600'
                      }`}
                    >
                      <span
                        className={`absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform ${
                          !tf.verifySsl ? 'translate-x-4' : 'translate-x-0'
                        }`}
                      />
                    </span>
                    <span>
                      <span className="block text-sm font-semibold text-zinc-700 dark:text-zinc-300 group-hover:text-zinc-900 dark:group-hover:text-zinc-100 transition-colors">
                        {t('setup.trapper_self_signed')}
                      </span>
                      <span className={hintClass}>{t('setup.trapper_self_signed_hint')}</span>
                    </span>
                  </button>
                </div>

                <div className="mb-6">
                  <div className="flex justify-end">
                    <button
                      type="button"
                      disabled={!canTest || isTesting}
                      onClick={handleTestConn}
                      className={[
                        'px-4 py-2 text-sm rounded border flex items-center gap-2 transition-colors',
                        canTest && !isTesting
                          ? 'border-zinc-400 dark:border-zinc-500 text-zinc-700 dark:text-zinc-200 hover:border-blue-500 hover:text-blue-600 dark:hover:text-blue-400 cursor-pointer'
                          : 'border-zinc-300 dark:border-zinc-700 text-zinc-400 dark:text-zinc-600 cursor-not-allowed',
                      ].join(' ')}
                    >
                      {isTesting && <SmallSpinner />}
                      {t(isTesting ? 'setup.trapper_testing' : 'setup.trapper_test')}
                    </button>
                  </div>

                  {trapperConn.status === 'ok' && (
                    <div className="flex items-center gap-1.5 mt-2 text-sm text-emerald-600 dark:text-emerald-400 justify-end">
                      <svg className="w-4 h-4 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                      </svg>
                      {trapperConn.message}
                    </div>
                  )}
                  {trapperConn.status === 'error' && (
                    <div className="mt-2 text-sm text-red-600 dark:text-red-400 text-right">
                      {trapperConn.message}
                    </div>
                  )}
                </div>

                {/* Divider */}
                <div className="border-t border-zinc-200 dark:border-zinc-700 mb-6" />

                {/* Project selection */}
                <h4 className="text-base font-semibold mb-4 text-zinc-700 dark:text-zinc-300 flex items-center gap-2">
                  <span className="w-5 h-5 rounded-full bg-zinc-200 dark:bg-zinc-700 text-xs flex items-center justify-center font-bold">2</span>
                  {t('setup.trapper_projects_title')}
                </h4>

                <div className="mb-4">
                  <label className={labelClass}>{t('setup.trapper_research_project')}</label>
                  <select
                    disabled={trapperConn.status !== 'ok' || trapperResearchProjects.length === 0}
                    className={[
                      inputClass,
                      trapperConn.status !== 'ok' ? 'cursor-not-allowed opacity-50' : '',
                    ].join(' ')}
                    value={tf.researchProject}
                    onChange={e => handleResearchProjectChange(e.target.value)}
                  >
                    <option value="">
                      {trapperConn.status !== 'ok'
                        ? t('setup.trapper_research_hint')
                        : t('setup.trapper_research_placeholder')}
                    </option>
                    {trapperResearchProjects.map(p => (
                      <option key={p.pk} value={String(p.pk)}>
                        {p.acronym ? `${p.acronym} — ${p.name}` : p.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="mb-6">
                  <label className={labelClass}>{t('setup.trapper_classification')}</label>
                  <select
                    disabled={!hasProject || loadingClassProjects}
                    className={[
                      inputClass,
                      !hasProject || loadingClassProjects ? 'cursor-not-allowed opacity-50' : '',
                    ].join(' ')}
                    value={tf.classificationProject}
                    onChange={e => setTF('classificationProject', e.target.value)}
                  >
                    <option value="">
                      {loadingClassProjects
                        ? t('setup.trapper_classification_loading')
                        : !hasProject
                          ? t('setup.trapper_classification_wait')
                          : t('setup.trapper_classification_placeholder')}
                    </option>
                    {trapperClassificationProjects.map(p => (
                      <option key={p.pk} value={String(p.pk)}>
                        {p.name}{p.is_active ? '' : ` (${t('setup.trapper_inactive')})`}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-col items-end gap-2">
                  <div className="flex gap-2">
                    {generating && (
                      <button type="button" onClick={abandonGeneration}
                        className="px-4 py-2 text-sm rounded border border-zinc-400 dark:border-zinc-500 text-zinc-700 dark:text-zinc-200 hover:border-blue-500 hover:text-blue-600 dark:hover:text-blue-400 transition-colors">
                        {t('setup.trapper_cancel')}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={!canGenerate || generating}
                      onClick={handleGenerate}
                      className={[
                        'px-5 py-2 text-sm rounded bg-emerald-600 text-white flex items-center gap-2 transition-opacity',
                        !canGenerate || generating
                          ? 'opacity-40 cursor-not-allowed'
                          : 'hover:bg-emerald-700 cursor-pointer',
                      ].join(' ')}
                    >
                      {generating && <SmallSpinner />}
                      {t(generating ? 'setup.trapper_generating' : 'setup.trapper_generate')}
                    </button>
                  </div>
                  {genError && (
                    <p className="text-sm text-red-600 dark:text-red-400 text-right">{genError}</p>
                  )}
                </div>
              </div>
            )
          })()}

          {/* ── Step 0d: CamtrapDP directory ── */}
          {step === 0 && sourceType === 'local' && localFormat === 'camtrapdp' && (
            <div>
              <h4 className="text-lg font-semibold mb-1">{t(mcLocked ? 'setup.mc_dataset_title' : 'setup.step0_title')}</h4>
              <p className="text-zinc-500 dark:text-zinc-400 mb-6 text-sm">{t(mcLocked ? 'setup.mc_dataset_desc' : 'setup.step0_desc')}</p>

              {mcLocked && (
                <div className="mb-6">
                  <label className={labelClass}>{t('setup.label_data_dir')}</label>
                  <p className="font-mono text-sm break-all text-zinc-800 dark:text-zinc-200" data-testid="mc-dataset-path">{form.camtrap_dir}</p>
                </div>
              )}
              {!mcLocked && (
              <div className="mb-6">
                <label className={labelClass}>{t('setup.label_data_dir')}</label>
                <div className="flex">
                  <input
                    className={`${inputClass} rounded-r-none`}
                    placeholder={t('setup.placeholder_data_dir')}
                    value={form.camtrap_dir}
                    onChange={(e) => set('camtrap_dir', e.target.value)}
                    disabled={inspecting}
                  />
                  <button type="button" className={browseBtn}
                    onClick={() => setPicker('camtrap_dir')} disabled={inspecting}>
                    {inspecting ? <SmallSpinner /> : t('setup.browse')}
                  </button>
                </div>
              </div>
              )}

              <div className="mb-6">
                <label className={labelClass}>
                  {t('setup.label_image_base_dir')}{' '}
                  <span className="text-zinc-400 font-normal">{t('setup.label_output_optional')}</span>
                </label>
                <div className="flex">
                  <input
                    className={`${inputClass} rounded-r-none`}
                    placeholder={t('setup.placeholder_image_base_dir')}
                    value={form.image_base_dir}
                    onChange={(e) => set('image_base_dir', e.target.value)}
                  />
                  <button type="button" className={browseBtn}
                    onClick={() => setPicker('img_base_dir')}>
                    {t('setup.browse')}
                  </button>
                </div>
                <p className={hintClass}>{t('setup.hint_image_base_dir')}</p>
                {form.image_base_dir.trim() && (
                  <div className="mt-3">
                    <button
                      type="button"
                      role="switch"
                      aria-checked={form.flat_search}
                      onClick={() => set('flat_search', !form.flat_search)}
                      className="flex items-start gap-3 w-full text-left group"
                    >
                      <span
                        className={`mt-0.5 relative flex-shrink-0 w-10 h-6 rounded-full transition-colors ${
                          form.flat_search ? 'bg-blue-600' : 'bg-zinc-600'
                        }`}
                      >
                        <span
                          className={`absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform ${
                            form.flat_search ? 'translate-x-4' : 'translate-x-0'
                          }`}
                        />
                      </span>
                      <span>
                        <span className="block text-sm font-semibold text-zinc-700 dark:text-zinc-300 group-hover:text-zinc-900 dark:group-hover:text-zinc-100 transition-colors">
                          {t('setup.label_flat_search')}
                        </span>
                        <span className={hintClass}>{t('setup.hint_flat_search')}</span>
                      </span>
                    </button>
                  </div>
                )}
                {checkingImages && (
                  <p className={hintClass}>{t('setup.checking_images')}</p>
                )}
                {!checkingImages && imageCheck && imageCheck.ambiguous.length > 0 && (
                  <div className="flex items-start gap-2 px-3 py-2 mt-2 rounded-lg border border-red-300 dark:border-red-800 bg-red-50 dark:bg-red-950/50 text-red-700 dark:text-red-300 text-sm">
                    <svg className="flex-shrink-0 mt-0.5" width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                      <path d="M7.5 1C3.91 1 1 3.91 1 7.5S3.91 14 7.5 14 14 11.09 14 7.5 11.09 1 7.5 1zm.75 10.5h-1.5V7h1.5v4.5zm0-6h-1.5V4h1.5v1.5z" fill="currentColor"/>
                    </svg>
                    <span>
                      {t('setup.err_ambiguous_images', { count: imageCheck.ambiguous.length })}{' '}
                      {imageCheck.ambiguous.slice(0, 5).map((a) => a.fileName).join(', ')}
                    </span>
                  </div>
                )}
                {!checkingImages && imageCheck && imageCheck.ambiguous.length === 0 && imageCheck.missing > 0 && (
                  <div className="flex items-start gap-2 px-3 py-2 mt-2 rounded-lg border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/50 text-amber-700 dark:text-amber-300 text-sm">
                    <svg className="flex-shrink-0 mt-0.5" width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                      <path d="M7.5 1C3.91 1 1 3.91 1 7.5S3.91 14 7.5 14 14 11.09 14 7.5 11.09 1 7.5 1zm.75 10.5h-1.5V7h1.5v4.5zm0-6h-1.5V4h1.5v1.5z" fill="currentColor"/>
                    </svg>
                    <span>{t('setup.images_missing_warning', { missing: imageCheck.missing, total: imageCheck.total })}</span>
                  </div>
                )}
                {!checkingImages && imageCheck && imageCheck.permission_denied > 0 && (
                  <div className="flex items-start gap-2 px-3 py-2 mt-2 rounded-lg border border-red-300 dark:border-red-800 bg-red-50 dark:bg-red-950/50 text-red-700 dark:text-red-300 text-sm">
                    <svg className="flex-shrink-0 mt-0.5" width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                      <path d="M7.5 1C3.91 1 1 3.91 1 7.5S3.91 14 7.5 14 14 11.09 14 7.5 11.09 1 7.5 1zm.75 10.5h-1.5V7h1.5v4.5zm0-6h-1.5V4h1.5v1.5z" fill="currentColor"/>
                    </svg>
                    <span>{t('setup.images_permission_denied_warning', { count: imageCheck.permission_denied, total: imageCheck.total })}</span>
                  </div>
                )}
              </div>

            </div>
          )}

          {/* ── Step 0e: DeepFaune CSV ── */}
          {step === 0 && sourceType === 'local' && localFormat === 'deepfaune' && (
            <div>
              <h4 className="text-lg font-semibold mb-1">{t('setup.deepfaune_title')}</h4>
              <p className="text-zinc-500 dark:text-zinc-400 mb-6 text-sm">{t('setup.deepfaune_desc')}</p>

              <div className="mb-6">
                <label className={labelClass}>{t('setup.deepfaune_csv_label')}</label>
                <div className="flex">
                  <input
                    className={`${inputClass} rounded-r-none`}
                    placeholder={t('setup.deepfaune_csv_placeholder')}
                    value={deepfauneForm.csvPath}
                    onChange={(e) => setDeepfauneForm(f => ({ ...f, csvPath: e.target.value }))}
                  />
                  <button type="button" className={browseBtn}
                    onClick={() => setPicker('df_csv')}>
                    {t('setup.browse')}
                  </button>
                </div>
                <p className={hintClass}>{t('setup.deepfaune_csv_hint')}</p>
              </div>

              <div className="flex items-center justify-between gap-2">
                <button type="button" className={btnOutline} onClick={goBack}>
                  {t('setup.back')}
                </button>
                <div className="flex flex-col items-end gap-2">
                  <button
                    type="button"
                    disabled={!deepfauneForm.csvPath || converting}
                    onClick={handleDeepfauneConvert}
                    className={[
                      'px-5 py-2 text-sm rounded bg-emerald-600 text-white flex items-center gap-2 transition-opacity',
                      !deepfauneForm.csvPath || converting
                        ? 'opacity-40 cursor-not-allowed'
                        : 'hover:bg-emerald-700 cursor-pointer',
                    ].join(' ')}
                  >
                    {converting && <SmallSpinner />}
                    {t(converting ? 'setup.deepfaune_converting' : 'setup.deepfaune_convert')}
                  </button>
                  {convertError && (
                    <p className="text-sm text-red-600 dark:text-red-400 text-right">{convertError}</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* ── Step 0f: CSV personalizado ── */}
          {step === 0 && sourceType === 'local' && localFormat === 'csv' && (
            <CsvImportForm onConverted={afterConversion} onBack={goBack} />
          )}

          {/* ── Step 0g: combine several classifiers ── */}
          {step === 0 && sourceType === 'local' && localFormat === 'multiclassifier' && (
            <MultiClassifierForm onConverted={afterMcConversion} onBack={goBack} />
          )}
          {navigation}
        </>)}
      </WizardStep>

      <WizardStep n={2} title={STEP_LABELS[1]} description={t('setup.step1_desc')} status={stepStatus(1)}
        canEdit={!submitting} onEdit={() => goTo(1)} summary={speciesSummary}>
        {step === 1 && (<>
          {notices}
              <div className="flex flex-wrap items-center gap-2 mb-4">
            {availableSpecies.length > 0 && (<>
              <button type="button" className={btnOutlineSm}
                onClick={() => setSelectedSpecies(new Set(availableSpecies))}>
                {t('setup.select_all')}
              </button>
              <button type="button" className={btnOutlineSm}
                onClick={() => setSelectedSpecies(new Set())}>
                {t('setup.deselect_all')}
              </button>
            </>)}
            <span className="ml-auto inline-flex items-center gap-2 px-3 py-1 rounded-full border border-emerald-300 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-400 text-sm">
              <span aria-hidden="true" className="w-2 h-2 rounded-full bg-current" />
              {speciesCount}
            </span>
          </div>

          {availableSpecies.length === 0 && (
            <p className="text-zinc-500 dark:text-zinc-400 mb-0 text-sm">{t('setup.no_species')}</p>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 overflow-y-auto" style={{ maxHeight: 420 }}>
            {availableSpecies.map((sp) => (
              <label key={sp} className={`flex items-center gap-3 p-4 cursor-pointer ${choiceClass(selectedSpecies.has(sp))}`}>
                <input
                  type="checkbox"
                  className="w-5 h-5 shrink-0 rounded border-zinc-400 accent-blue-600"
                  id={`sp-${sp}`}
                  checked={selectedSpecies.has(sp)}
                  onChange={() => toggleSpecies(sp)}
                />
                <span className="min-w-0">
                  <span className="block font-mono italic text-sm font-semibold text-zinc-900 dark:text-zinc-100">{sp}</span>
                  {commonName(sp) && <span className="block text-sm text-zinc-500 dark:text-zinc-400">{commonName(sp)}</span>}
                </span>
              </label>
            ))}
          </div>
          {navigation}
        </>)}
      </WizardStep>

      <WizardStep n={3} title={STEP_LABELS[2]} description={t('setup.step2_desc')} status={stepStatus(2)}
        canEdit={!submitting && !mcLocked} onEdit={() => goTo(2)} summary={periodSummary}>
        {step === 2 && (<>
          {notices}
              {dataRange && (
                <div className="flex items-start gap-2.5 px-3.5 py-2.5 rounded-lg border border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950/50 text-blue-700 dark:text-blue-300 text-sm mb-6">
                  <svg className="flex-shrink-0 mt-0.5" width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                    <path d="M7.5 1C3.91 1 1 3.91 1 7.5S3.91 14 7.5 14 14 11.09 14 7.5 11.09 1 7.5 1zm.75 10.5h-1.5V7h1.5v4.5zm0-6h-1.5V4h1.5v1.5z" fill="currentColor"/>
                  </svg>
                  <span>{t('setup.data_range', { min: formatDate(dataRange.min), max: formatDate(dataRange.max) })}</span>
                </div>
              )}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className={labelClass}>{t('setup.label_start')}</label>
                  <input type="date" className={inputClass} value={form.study_start} disabled={mcLocked}
                    min={dataRange?.min} max={dataRange?.max}
                    onChange={(e) => set('study_start', e.target.value)} />
                </div>
                <div>
                  <label className={labelClass}>{t('setup.label_end')}</label>
                  <input type="date" className={inputClass} value={form.study_end} disabled={mcLocked}
                    min={dataRange?.min} max={dataRange?.max}
                    onChange={(e) => set('study_end', e.target.value)} />
                </div>
              </div>
          {navigation}
        </>)}
      </WizardStep>

      <WizardStep n={4} title={STEP_LABELS[3]} description={t('setup.step3_title')} status={stepStatus(3)}
        canEdit={!submitting} onEdit={() => goTo(3)} summary={paramsSummary}>
        {step === 3 && (<>
          {notices}
              <div className="mb-6">
                <label className={labelClass} title={t('session_name.hint')}>{t('session_name.label')}</label>
                <input
                  type="text" className={inputClass} maxLength={120}
                  placeholder={t('session_name.placeholder')}
                  value={form.session_name ?? ''}
                  onChange={(e) => set('session_name', e.target.value)}
                />
              </div>

              {!simple && (<>
              {/* ── Output location ── */}
              <div className="mb-6">
                <label className={labelClass} title={t('setup.hint_output_dir')}>
                  {t('setup.label_output_dir')}{' '}
                  <span className="text-zinc-400 font-normal">{t('setup.label_output_optional')}</span>
                </label>
                <div className="flex gap-2.5">
                  <input
                    className={`${inputClass} placeholder:text-zinc-700 dark:placeholder:text-zinc-300`}
                    placeholder={defaultOutputDir || t('setup.placeholder_output_dir')}
                    value={form.output_dir}
                    onChange={(e) => set('output_dir', e.target.value)}
                  />
                  <button type="button" className={outputBrowseBtn}
                    onClick={() => setPicker('output_dir')}>
                    {t('setup.browse')}
                  </button>
                </div>
              </div>

              <div className="border-t border-zinc-200 dark:border-zinc-700 mt-2 mb-5" />
              </>)}

              {mcLocked && (
                <div className="mb-6 px-3.5 py-2.5 rounded-lg border border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-950/50 text-blue-700 dark:text-blue-300 text-sm" data-testid="mc-sampling-summary">
                  {t('setup.mc_sampling_summary', {
                    start: formatDate(form.study_start), end: formatDate(form.study_end),
                    duration: occasionDuration(t, form.occasion_days, form.occasion_hours),
                    gap: form.gap_seconds,
                  })}
                </div>
              )}

              {!mcLocked && (
              <div className={`mb-6 grid gap-5 ${simple ? '' : 'sm:grid-cols-2'}`}>
                <div>
                  <label htmlFor="setup-occ" className={labelClass} title={hoursMode ? t('setup.hint_occasion_hours') : t('setup.hint_occasion_days')}>{t('setup.label_occasion_length')}</label>
                  <OccasionLength id="setup-occ" days={form.occasion_days} hours={form.occasion_hours} inputClass={inputClass} narrowNumber
                    onChange={(d, h) => setForm((f) => ({ ...f, occasion_days: d, occasion_hours: h }))} />
                  {hoursMode && (
                    <p className="mt-2 text-xs rounded border border-amber-300 bg-amber-50 px-3 py-2 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200" role="note">
                      {t('setup.warn_occasion_hours')}
                    </p>
                  )}
                </div>
                {!simple && (
                <div>
                  <label className={labelClass} title={t('setup.hint_gap')}>{t('setup.label_gap')}</label>
                  <input type="number" className={inputClass} min={1} value={form.gap_seconds}
                    onChange={(e) => set('gap_seconds', wholeNumber(e.target.value, 1, 60))} />
                </div>
                )}
              </div>
              )}

              {mcLocked && (
                <div className="mb-6">
                  <label className={labelClass}>{t('setup.label_min_score')}</label>
                  <p className="text-sm text-zinc-700 dark:text-zinc-300">{t('setup.mc_locked_score')}</p>
                </div>
              )}

              {!mcLocked && (
              <div className="mb-6">
                <div className="flex items-center justify-between gap-3">
                  <label htmlFor="setup-score" className={labelClass} title={t('setup.hint_min_score')}>{t('setup.label_min_score')}</label>
                  <span className="px-3 py-0.5 rounded-lg border border-zinc-300 dark:border-zinc-700 text-sm font-mono font-semibold text-blue-600 dark:text-blue-400">
                    {form.min_score.toFixed(2)}
                  </span>
                </div>
                <input id="setup-score" type="range" className="w-full mt-2 accent-blue-600"
                  min={0} max={1} step={0.05} value={form.min_score}
                  onChange={(e) => set('min_score', Number(e.target.value))} />
                {!simple && selectedSpecies.size > 0 && (
                  <details className="group mt-3 rounded-xl border border-zinc-300 dark:border-zinc-700 overflow-hidden">
                    <summary title={t('setup.hint_min_score_by_species')} className="flex items-center gap-2 px-5 py-3 cursor-pointer list-none text-sm font-semibold text-zinc-700 dark:text-zinc-200 select-none group-open:border-b group-open:border-zinc-300 dark:group-open:border-zinc-700">
                      {t('setup.label_min_score_by_species')}
                      {Object.keys(cleanSpeciesCutoffs(form.min_score_by_species, selectedSpecies)).length > 0 && (
                        <span className="px-1.5 py-0.5 text-xs rounded-full bg-blue-600 text-white">
                          {Object.keys(cleanSpeciesCutoffs(form.min_score_by_species, selectedSpecies)).length}
                        </span>
                      )}
                      <svg aria-hidden="true" className="ml-auto w-4 h-4 transition-transform group-open:rotate-180" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M6 9l6 6 6-6" /></svg>
                    </summary>
                    <div className="px-5 py-2 flex flex-col gap-2">
                      {[...selectedSpecies].sort().map((sp) => (
                        <label key={sp} className="flex items-center justify-between gap-3 text-sm">
                          <span className="font-mono italic text-zinc-700 dark:text-zinc-300">{sp}</span>
                          <input
                            type="number" min={0} max={1} step={0.05} className={`${inputClass} !w-28 !py-1.5 text-center`}
                            aria-label={`${t('setup.label_min_score')} — ${sp}`}
                            placeholder={form.min_score.toLocaleString(i18n.language, { minimumFractionDigits: 2 })}
                            value={cutoffs[sp] ?? ''}
                            onChange={(e) => {
                              const next = { ...cutoffs }
                              if (e.target.value === '') delete next[sp]
                              else next[sp] = Number(e.target.value)
                              set('min_score_by_species', next)
                            }}
                          />
                        </label>
                      ))}
                    </div>
                    {Object.keys(form.min_score_by_species ?? {}).length > 0 && (
                      <button type="button" className="mx-5 mb-3 text-xs text-blue-600 dark:text-blue-400 hover:underline"
                        onClick={() => set('min_score_by_species', {})}>
                        {t('setup.reset_min_score_by_species')}
                      </button>
                    )}
                  </details>
                )}
              </div>
              )}

              {!simple && (<>
              <div className="mb-6">
                <label className={labelClass} title={t('setup.hint_review_order')}>{t('setup.label_review_order')}</label>
                <select className={inputClass} value={form.review_order ?? 'score'}
                  onChange={(e) => set('review_order', e.target.value as 'score' | 'time')}>
                  <option value="score">{t('setup.review_order_score')}</option>
                  <option value="time">{t('setup.review_order_time')}</option>
                </select>
                {form.review_order === 'time' && mcLocked && mcFilter === 'cells' && (
                  <p className="text-xs mt-1 text-amber-600 dark:text-amber-400">{t('setup.review_order_mc_warning')}</p>
                )}
                {form.review_order === 'time' && (form.min_score > 0 || Object.values(form.min_score_by_species ?? {}).some((v) => v > 0)) && (
                  <p className="text-xs text-amber-600 dark:text-amber-400 mt-1">{t('setup.hint_review_order_cutoff')}</p>
                )}
              </div>

              {/* ── Confirmation parameters ── */}
              <div className="border-t border-zinc-200 dark:border-zinc-700 mt-2 mb-5" />
              <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 mb-4">
                <span aria-hidden="true" className="w-2 h-2 rounded-full bg-emerald-500" />
                {t('setup.section_confirmation')}
              </p>

              <div className="mb-6 grid gap-5 sm:grid-cols-2">
                <div>
                  <label className={labelClass} title={t('setup.hint_classified_by')}>{t('setup.label_classified_by')}</label>
                  <input
                    type="text"
                    className={inputClass}
                    placeholder="expert_review"
                    value={form.classified_by}
                    onChange={(e) => set('classified_by', e.target.value)}
                  />
                </div>

                <div>
                  <label className={labelClass} title={t('setup.hint_review_idle_seconds')}>{t('setup.label_review_idle_seconds')}</label>
                  <input
                    type="number"
                    min={10}
                    step={10}
                    className={inputClass}
                    value={form.review_idle_seconds}
                    onChange={(e) => set('review_idle_seconds', wholeNumber(e.target.value, 10, 120))}
                  />
                </div>
              </div>

              <div className="mb-4">
                <button
                  type="button"
                  role="switch"
                  aria-checked={form.extended_confirmation}
                  onClick={() => set('extended_confirmation', !form.extended_confirmation)}
                  className="flex items-start gap-3 w-full text-left group"
                >
                  <span
                    className={`mt-0.5 relative flex-shrink-0 w-10 h-6 rounded-full transition-colors ${
                      form.extended_confirmation ? 'bg-blue-600' : 'bg-zinc-600'
                    }`}
                  >
                    <span
                      className={`absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform ${
                        form.extended_confirmation ? 'translate-x-4' : 'translate-x-0'
                      }`}
                    />
                  </span>
                  <span>
                    <span className="block text-sm font-semibold text-zinc-700 dark:text-zinc-300 group-hover:text-zinc-900 dark:group-hover:text-zinc-100 transition-colors">
                      {t('setup.label_extended_confirmation')}
                    </span>
                    <span className={hintClass}>{t('setup.hint_extended_confirmation')}</span>
                  </span>
                </button>
              </div>

              <div className="mb-4">
                <button
                  type="button"
                  role="switch"
                  aria-checked={form.record_rejection_species}
                  onClick={() => set('record_rejection_species', !form.record_rejection_species)}
                  className="flex items-start gap-3 w-full text-left group"
                >
                  <span
                    className={`mt-0.5 relative flex-shrink-0 w-10 h-6 rounded-full transition-colors ${
                      form.record_rejection_species ? 'bg-blue-600' : 'bg-zinc-600'
                    }`}
                  >
                    <span
                      className={`absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform ${
                        form.record_rejection_species ? 'translate-x-4' : 'translate-x-0'
                      }`}
                    />
                  </span>
                  <span>
                    <span className="block text-sm font-semibold text-zinc-700 dark:text-zinc-300 group-hover:text-zinc-900 dark:group-hover:text-zinc-100 transition-colors">
                      {t('setup.label_record_rejection_species')}
                    </span>
                    <span className={hintClass}>{t('setup.hint_record_rejection_species')}</span>
                  </span>
                </button>
              </div>

              <div className="mb-2">
                <button
                  type="button"
                  role="switch"
                  aria-checked={form.include_burst_context}
                  onClick={() => set('include_burst_context', !form.include_burst_context)}
                  className="flex items-start gap-3 w-full text-left group"
                >
                  <span
                    className={`mt-0.5 relative flex-shrink-0 w-10 h-6 rounded-full transition-colors ${
                      form.include_burst_context ? 'bg-blue-600' : 'bg-zinc-600'
                    }`}
                  >
                    <span
                      className={`absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform ${
                        form.include_burst_context ? 'translate-x-4' : 'translate-x-0'
                      }`}
                    />
                  </span>
                  <span>
                    <span className="block text-sm font-semibold text-zinc-700 dark:text-zinc-300 group-hover:text-zinc-900 dark:group-hover:text-zinc-100 transition-colors">
                      {t('setup.label_burst_context')}
                    </span>
                    <span className={hintClass}>{t('setup.hint_burst_context')}</span>
                  </span>
                </button>
              </div>
              </>)}

              {simple && <p className={hintClass}>{t('setup.hint_normal_mode')}</p>}
          {navigation}
        </>)}
      </WizardStep>

      <WizardStep n={5} title={t('setup.review_title')} description={t('setup.review_desc')} status={stepStatus(REVIEW)}
        canEdit={false} onEdit={() => goTo(REVIEW)}>
        {step === REVIEW && (<>
          {notices}
          <section aria-label={t('setup.review_table')} className="mb-4 rounded-2xl border border-zinc-200 dark:border-zinc-700 bg-zinc-50/60 dark:bg-zinc-800/30 p-5">
            <h6 className="mb-1 flex items-center gap-2 border-b border-zinc-200 dark:border-zinc-700 pb-3 text-sm font-bold uppercase tracking-wide text-zinc-800 dark:text-zinc-100">
              <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5 fill-none stroke-emerald-400" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" /><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" /></svg>
              {t('setup.review_table')}
            </h6>
            <dl className="divide-y divide-zinc-200 dark:divide-zinc-700 text-sm">
              {reviewRows.map(([label, value]) => (
                <div key={label} className="grid gap-1 py-3 sm:grid-cols-[14rem_1fr] sm:gap-4">
                  <dt className="text-zinc-500 dark:text-zinc-400">{label}</dt>
                  <dd className="break-all text-zinc-900 dark:text-zinc-100">{value}</dd>
                </div>
              ))}
            </dl>
          </section>
          <div role="note" className="mb-4 flex items-start gap-4 rounded-2xl border border-amber-300 dark:border-amber-900/60 bg-amber-50 dark:bg-amber-950/30 px-6 py-5 text-amber-900 dark:text-amber-200">
            <svg aria-hidden="true" viewBox="0 0 24 24" className="mt-0.5 h-6 w-6 shrink-0 fill-none stroke-amber-500" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
            <div>
              <p className="text-lg font-semibold">{t('setup.review_note_title')}</p>
              <p className="text-base leading-relaxed">{t('setup.review_question')}</p>
              <p className="text-base leading-relaxed">{t('setup.review_note')}</p>
            </div>
          </div>
          <div className="flex items-center justify-between gap-3">
            <button type="button" className={`${btnOutline} flex items-center gap-2 !h-14 !px-6 !text-lg`} disabled={submitting} onClick={goBack}>
              {t('setup.back')}
            </button>
            <button type="button" className={`${btnPrimary} flex items-center gap-2 !h-14 !px-6 !text-lg disabled:opacity-50`} disabled={submitting} onClick={handleSubmit}>
              {submitting && <SmallSpinner />}
              {submitting ? t('setup.submitting') : t('setup.submit')}
            </button>
          </div>
        </>)}
      </WizardStep>

      {picker && (
        <DirectoryPicker
          initialPath={
            picker === 'camtrap_dir' ? form.camtrap_dir || dataDir || undefined
            : picker === 'img_base_dir' ? form.image_base_dir || dataDir || undefined
            : picker === 'df_csv' ? deepfauneForm.csvPath || dataDir || undefined
            : picker === 'output_dir' ? form.output_dir || undefined
            : undefined
          }
          showFiles={picker === 'df_csv'}
          fileExt={picker === 'df_csv' ? '.csv' : ''}
          title={
            picker === 'img_base_dir' ? t('setup.img_base_dir_picker_title')
            : picker === 'df_csv' ? t('setup.deepfaune_csv_picker_title')
            : picker === 'output_dir' ? t('setup.output_dir_picker_title')
            : undefined
          }
          onSelect={handleDirSelected}
          onClose={() => setPicker(null)}
        />
      )}
    </div>
  )
}
