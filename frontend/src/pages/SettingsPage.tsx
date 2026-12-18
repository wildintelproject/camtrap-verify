import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { api, type ConfigInfo, type LogInfo, type Preferences } from '../api'
import DirectoryPicker from '../components/DirectoryPicker'
import { DOCS_URL } from '../components/Navbar'
import OccasionLength from '../components/OccasionLength'
import { TRAIL_ICONS, usePageTrail } from '../components/Trail'

// The look of wildintel-zooniverse's and wildintel-uploader's settings: a side menu, a card for each group of
// settings, one Save for the whole page.

const REPO_URL = 'https://github.com/wildintelproject/camtrap-verify'
const hintClass = 'text-xs text-zinc-500 dark:text-zinc-400'
const btnPrimary = 'px-6 py-2.5 text-sm bg-blue-600 text-white rounded-xl hover:bg-blue-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed'
const outlineBtn = 'inline-flex items-center justify-center px-4 py-2 text-sm rounded-xl bg-zinc-100 dark:bg-zinc-800 text-zinc-800 dark:text-zinc-200 hover:bg-zinc-200 dark:hover:bg-zinc-700 transition-colors disabled:opacity-50'
const boxInput = 'block w-full bg-transparent text-base text-zinc-900 dark:text-zinc-100 placeholder:text-zinc-400 dark:placeholder:text-zinc-500 outline-none py-0.5'

/** The places the images and the data come from. Used: set up (the dot of its tab). */
const SOURCES: { id: SourceId; used: (p: Preferences) => boolean }[] = [
  { id: 'trapper', used: (p) => p.trapper_url !== '' },
  { id: 'local', used: (p) => p.data_dir !== '' },
  { id: 'agouti', used: () => false },
]

/** The limits of the numbers a new session starts from (the backend keeps to the same). */
const RANGES = {
  occasion_days: [1, 365], occasion_hours: [0, 720], gap_seconds: [1, 86400], min_score: [0, 1], review_idle_seconds: [10, 3600],
} as const
/** The numbers that are whole: the server refuses 1.5 seconds, so the page must not let it be saved. */
const WHOLE = new Set<keyof typeof RANGES>(['occasion_days', 'occasion_hours', 'gap_seconds', 'review_idle_seconds'])
const outOfRange = (key: keyof typeof RANGES, v: number) =>
  !Number.isFinite(v) || v < RANGES[key][0] || v > RANGES[key][1] || (WHOLE.has(key) && !Number.isInteger(v))
/** Whether the parameters of the draft can be saved. */
const parametersValid = (p: Preferences) =>
  (Object.keys(RANGES) as (keyof typeof RANGES)[]).every((k) => !outOfRange(k, p[k])) && p.classified_by.trim() !== ''

const LEVELS = ['ERROR', 'WARNING', 'INFO', 'DEBUG'] as const

type SectionId = 'general' | 'sources' | 'defaults' | 'config'
type SourceId = 'trapper' | 'local' | 'agouti'

interface Props {
  version: string | null
  /** The welcome page was turned on or off here: the app opens accordingly. */
  onWelcomeHiddenChange: (hidden: boolean) => void
}

// ── Icons (24×24, stroke — lucide's shapes) ─────────────────────────────

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  )
}

const SlidersIcon = () => <Icon><path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" /></Icon>
const GlobeIcon = () => (
  <Icon>
    <circle cx="12" cy="12" r="10" /><path d="M2 12h20" />
    <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
  </Icon>
)
const ChecklistIcon = () => <Icon><path d="m9 11 3 3L22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" /></Icon>
const FileIcon = () => <Icon><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z" /><polyline points="14 2 14 8 20 8" /></Icon>
const DownloadIcon = () => <Icon><path d="M12 4v12M7 11l5 5 5-5M4 20h16" /></Icon>
const BackIcon = () => <Icon><path d="M19 12H5" /><path d="m12 19-7-7 7-7" /></Icon>

const SECTIONS: { id: SectionId; icon: () => ReactNode }[] = [
  { id: 'general', icon: SlidersIcon },
  { id: 'sources', icon: GlobeIcon },
  { id: 'defaults', icon: ChecklistIcon },
  { id: 'config', icon: FileIcon },
]

/** What only Expert mode shows. */
const EXPERT_ONLY: SectionId[] = ['config']

// ── Pieces ───────────────────────────────────────────────────────────────

/** A card of settings of its own, with its title and what it is for. */
function GroupCard({ title, description, children }: { title: string; description?: ReactNode; children: ReactNode }) {
  return (
    <section aria-label={title} className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 px-6 py-5 space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">{title}</h2>
        {description && <p className={`${hintClass} mt-1 leading-relaxed max-w-prose`}>{description}</p>}
      </div>
      {children}
    </section>
  )
}

/** A filled, rounded field with its label inside, above the value. */
function BoxField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block rounded-xl px-4 py-2 bg-zinc-100 dark:bg-zinc-800 border border-transparent focus-within:border-blue-500 transition-colors">
      <span className="block text-xs text-zinc-500 dark:text-zinc-400">{label}</span>
      {children}
    </label>
  )
}

function TextBox({ label, value, onChange, placeholder, mono, autoComplete = 'off', maxLength }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string; mono?: boolean; autoComplete?: string; maxLength?: number
}) {
  return (
    <BoxField label={label}>
      <input
        type="text" className={`${boxInput} ${mono ? 'font-mono text-sm' : ''}`} value={value} placeholder={placeholder}
        aria-label={label} autoComplete={autoComplete} maxLength={maxLength} onChange={(e) => onChange(e.target.value)}
      />
    </BoxField>
  )
}

/** A number in a filled box, with its label inside: red, and what is allowed, when it is out of its limits. */
function NumberBox({ label, value, limits, step = 1, onChange, hint, whole }: {
  label: string; value: number; limits: readonly [number, number]; step?: number; onChange: (v: number) => void; hint?: string; whole?: boolean
}) {
  const { t } = useTranslation()
  const [text, setText] = useState(String(value))
  useEffect(() => { if (!Number.isNaN(value) && Number(text) !== value) setText(String(value)) }, [value])   // eslint-disable-line react-hooks/exhaustive-deps
  const bad = Number.isNaN(value) || value < limits[0] || value > limits[1] || (!!whole && !Number.isInteger(value))
  return (
    <div>
      <label className={`block rounded-xl px-4 py-2 bg-zinc-100 dark:bg-zinc-800 border transition-colors focus-within:border-blue-500 ${bad ? 'border-red-500' : 'border-transparent'}`}>
        <span className="block text-xs text-zinc-500 dark:text-zinc-400">{label}</span>
        <input type="number" className={boxInput} aria-label={label} aria-invalid={bad} min={limits[0]} max={limits[1]} step={step} value={text}
               onChange={(e) => { setText(e.target.value); onChange(e.target.value.trim() === '' ? NaN : Number(e.target.value)) }} />
      </label>
      {bad && <p role="alert" className="text-xs text-red-600 dark:text-red-400 mt-1 px-1">{t(whole ? 'settings.defaults_whole' : 'settings.defaults_range', { min: limits[0], max: limits[1] })}</p>}
      {hint && !bad && <p className={`${hintClass} mt-1 px-1`}>{hint}</p>}
    </div>
  )
}

function CheckOptionWithHint({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div>
      <CheckOption label={label} checked={checked} onChange={onChange} />
      <p className={`${hintClass} ml-8`}>{hint}</p>
    </div>
  )
}

function CheckOption({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-3 cursor-pointer py-1">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="w-5 h-5 rounded-md accent-blue-600 cursor-pointer" />
      <span className="text-base text-zinc-800 dark:text-zinc-200">{label}</span>
    </label>
  )
}

/** The options of a choice, as cards: the one chosen has the blue border. */
function RadioCards<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: { value: T; label: string; hint: string }[]; onChange: (v: T) => void
}) {
  return (
    <div role="radiogroup" aria-label={label} className="grid grid-cols-1 sm:grid-cols-2 gap-3"
         onKeyDown={(e) => {
           // one stop of the Tab in the group, and the arrows move the choice, as radios do
           const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
           if (!step) return
           e.preventDefault()
           const next = (options.findIndex((o) => o.value === value) + step + options.length) % options.length
           onChange(options[next].value)
           e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]')[next]?.focus()
         }}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} tabIndex={value === o.value ? 0 : -1} onClick={() => onChange(o.value)}
                className={`text-left rounded-xl px-4 py-3 border transition-colors ${value === o.value ? 'border-blue-500 bg-blue-50 dark:bg-blue-950/40' : 'border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800'}`}>
          <span className="block text-sm font-semibold text-zinc-900 dark:text-zinc-100">{o.label}</span>
          <span className={`block ${hintClass}`}>{o.hint}</span>
        </button>
      ))}
    </div>
  )
}

function RefreshIcon({ spinning = false }: { spinning?: boolean }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className={`h-4 w-4 fill-none stroke-current ${spinning ? 'animate-spin' : ''}`} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 12a9 9 0 0 0-15.5-6.2L3 8" /><path d="M3 3v5h5" /><path d="M3 12a9 9 0 0 0 15.5 6.2L21 16" /><path d="M16 16h5v5" />
    </svg>
  )
}

type Update = { kind: 'idle' } | { kind: 'checking' } | { kind: 'error'; message: string }
  | { kind: 'result'; current: string; latest: string | null; available: boolean; url: string | null }

/** One button that walks through the update check: "Check for updates", then (if a newer release exists) "Tap to
 * download vX", or "Tap to retry" when it could not tell (offline: the app works the same). */
function UpdateCheckButton() {
  const { t } = useTranslation()
  const [state, setState] = useState<Update>({ kind: 'idle' })

  async function check() {
    setState({ kind: 'checking' })
    try {
      const v = await api.checkVersion()
      if (v.latest === null && v.current !== 'dev') {      // the server answers 200 with no release when it could not look: that is "could not tell", not "up to date"
        setState({ kind: 'error', message: t('settings.update_error') })
        return
      }
      setState({ kind: 'result', current: v.current, latest: v.latest, available: v.update_available, url: v.release_url })
    } catch (e) {
      setState({ kind: 'error', message: e instanceof Error ? e.message : t('settings.update_error') })
    }
  }

  const result = state.kind === 'result' ? state : null
  return (
    <>
      {result?.available ? (
        <a href={result.url ?? `${REPO_URL}/releases`} target="_blank" rel="noreferrer" className={`${outlineBtn} gap-2 no-underline`}>
          <RefreshIcon />{t('settings.update_download', { version: result.latest })}
        </a>
      ) : (
        <button type="button" className={`${outlineBtn} gap-2`} disabled={state.kind === 'checking'} onClick={() => void check()}>
          <RefreshIcon spinning={state.kind === 'checking'} />
          {state.kind === 'checking' ? t('settings.update_checking') : state.kind === 'error' ? t('settings.update_retry') : t('settings.update_check')}
        </button>
      )}
      {state.kind === 'error' && <p className="text-xs text-red-600 dark:text-red-400 px-1" role="alert">{state.message}</p>}
      {result && !result.available && (
        <p className="text-xs text-emerald-700 dark:text-emerald-400 px-1" role="status">
          {result.current === 'dev' ? t('settings.update_dev') : t('settings.update_current', { version: result.current })}
        </p>
      )}
      {result?.available && <p className={`${hintClass} px-1`} role="status">{t('settings.update_available', { latest: result.latest, current: result.current })}</p>}
    </>
  )
}

const LINK_ICONS: Record<string, ReactNode> = {
  bug: <><path d="m8 2 1.9 1.9" /><path d="M14.1 3.9 16 2" /><path d="M9 7.1V6a3 3 0 0 1 6 0v1.1" /><path d="M12 20a6 6 0 0 1-6-6v-3a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v3a6 6 0 0 1-6 6Z" /><path d="M12 20v-9" /><path d="M6.5 13H2" /><path d="M17.5 13H22" /><path d="M3 21c0-2.1 1.7-3.9 3.8-4" /><path d="M20.2 17c2.1.1 3.8 1.9 3.8 4" /></>,
  book: <><path d="M12 7v14" /><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z" /></>,
  code: <><path d="m16 18 6-6-6-6" /><path d="m8 6-6 6 6 6" /></>,
  notes: <><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z" /><polyline points="14 2 14 8 20 8" /><line x1="16" x2="8" y1="13" y2="13" /><line x1="16" x2="8" y1="17" y2="17" /></>,
}

/** The app, its version and the places to go for help: the update check on the left, the links on the right. */
function AboutBlock({ version }: { version: string | null }) {
  const { t } = useTranslation()
  const issue = `${REPO_URL}/issues/new?body=${encodeURIComponent(
    `**Version:** ${version ?? 'unknown'}\n**Browser:** ${navigator.userAgent}\n\n**What happened?**\n\n**What did you expect?**\n\n**How to reproduce it**\n1. \n\n_Attach the log file (Settings › General › Activity log) if you can._\n`,
  )}`
  const links = [
    { icon: 'bug', title: t('settings.about_report'), subtitle: t('settings.about_report_sub'), href: issue },
    { icon: 'book', title: t('settings.about_docs'), subtitle: t('settings.about_docs_sub'), href: DOCS_URL },
    { icon: 'code', title: t('settings.about_github'), subtitle: t('settings.about_github_sub'), href: REPO_URL },
    { icon: 'notes', title: t('settings.about_news'), subtitle: t('settings.about_news_sub'), href: `${REPO_URL}/releases` },
  ]
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6 rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 p-6" aria-label={t('settings.about')} role="group">
      <div>
        <div className="flex items-center gap-3">
          <img src="/logo.svg" alt="" width={56} height={56} className="h-14 w-14 rounded-2xl" />
          <div>
            <h2 className="text-2xl font-semibold leading-tight">CamTrap Verify</h2>
            {version !== null && (
              <p className="text-sm text-zinc-500 dark:text-zinc-400" aria-label={t('settings.version')}>
                {version === 'dev' ? t('settings.version_dev') : t('settings.version_n', { version })}
              </p>
            )}
          </div>
        </div>
        <div className="mt-5 space-y-2"><UpdateCheckButton /></div>
      </div>
      <ul className="grid grid-cols-2 gap-3">
        {links.map((l) => (
          <li key={l.icon}>
            <a href={l.href} target="_blank" rel="noreferrer"
               className="flex h-full items-start gap-3 rounded-xl border border-zinc-200 dark:border-zinc-700 px-4 py-3 no-underline text-zinc-800 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800/70 transition-colors">
              <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5 shrink-0 fill-none stroke-current text-zinc-600 dark:text-zinc-300" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{LINK_ICONS[l.icon]}</svg>
              <span>
                <span className="block text-sm font-semibold leading-tight">{l.title}</span>
                <span className="block text-xs text-zinc-500 dark:text-zinc-400">{l.subtitle}</span>
              </span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  )
}

type ClearLog = { kind: 'idle' | 'confirming' | 'clearing' | 'cleared' | 'error'; message?: string }

/** The log file: where it is, to download it for a bug report, and to clear it. */
function LogFile({ info, onCleared }: { info: LogInfo; onCleared: () => void }) {
  const { t } = useTranslation()
  const [clear, setClear] = useState<ClearLog>({ kind: 'idle' })

  async function handleClear() {
    setClear({ kind: 'clearing' })
    try {
      await api.clearLog()
      setClear({ kind: 'cleared' })
      onCleared()
    } catch (e) {
      setClear({ kind: 'error', message: e instanceof Error ? e.message : t('settings.log_clear_error') })
    }
  }

  return (
    <div className="pt-4 border-t border-zinc-200 dark:border-zinc-800 space-y-3">
      <div>
        <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{t('settings.log_file')}</h3>
        <p className={hintClass}>{t('settings.log_file_hint')}</p>
      </div>
      <BoxField label={t('settings.log_location')}>
        <span className="block font-mono text-sm text-zinc-900 dark:text-zinc-100 break-all py-0.5">{info.file}</span>
      </BoxField>
      <div className="flex flex-wrap gap-2">
        {info.exists
          ? <a href="/api/log" download className={`${outlineBtn} no-underline`}>{t('settings.log_download')}</a>
          : <span className={`${hintClass} self-center`}>{t('settings.log_none')}</span>}
        {clear.kind !== 'confirming' && (
          <button type="button" disabled={clear.kind === 'clearing' || !info.exists} onClick={() => setClear({ kind: 'confirming' })}
                  className="inline-flex items-center px-4 py-2 text-sm rounded-xl bg-zinc-100 dark:bg-zinc-800 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/40 transition-colors disabled:opacity-50">
            {clear.kind === 'clearing' ? t('settings.log_clearing') : t('settings.log_clear')}
          </button>
        )}
      </div>
      {clear.kind === 'confirming' && (
        <div className="rounded-xl border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/40 p-3 text-sm text-zinc-700 dark:text-zinc-300">
          <p>{t('settings.log_clear_confirm')}</p>
          <div className="flex gap-2 mt-2">
            <button type="button" onClick={() => void handleClear()} className="px-4 py-1.5 rounded-xl bg-red-600 text-white hover:bg-red-700 transition-colors">{t('settings.log_clear_yes')}</button>
            <button type="button" onClick={() => setClear({ kind: 'idle' })} className="px-4 py-1.5 rounded-xl bg-zinc-100 dark:bg-zinc-800 hover:bg-zinc-200 dark:hover:bg-zinc-700 transition-colors">{t('settings.log_clear_cancel')}</button>
          </div>
        </div>
      )}
      {clear.kind === 'cleared' && <p className="text-xs text-emerald-700 dark:text-emerald-400 px-1" role="status">{t('settings.log_cleared')}</p>}
      {clear.kind === 'error' && <p className="text-xs text-red-600 dark:text-red-400 px-1" role="alert">{clear.message}</p>}
    </div>
  )
}

const iconBtn = 'w-10 h-10 shrink-0 flex items-center justify-center rounded-xl bg-zinc-100 dark:bg-zinc-800 text-zinc-700 dark:text-zinc-300 hover:bg-zinc-200 dark:hover:bg-zinc-700 transition-colors'

/** The configs: the active one is what the app reads and saves; "New config" makes another from the default values. */
function ConfigsEditor({ onSwitched, onBusy, onError }: { onSwitched: () => Promise<void>; onBusy: (busy: boolean) => void; onError: (message: string) => void }) {
  const { t } = useTranslation()
  const opener = useRef<HTMLElement | null>(null)
  const closeDialog = () => { setAdding(null); opener.current?.focus() }
  const [configs, setConfigs] = useState<ConfigInfo[] | null>(null)
  const [adding, setAdding] = useState<{ name: string; error?: string } | null>(null)
  const fail = (e: unknown, fallback: string) => onError(e instanceof Error ? e.message : fallback)

  useEffect(() => {
    api.configs().then(setConfigs).catch((e) => onError(e instanceof Error ? e.message : t('settings.config_load_error')))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const creating = useRef(false)      // Enter and the button must not send the same name twice: the second would answer "already there"
  async function create() {
    if (!adding?.name.trim() || creating.current) return
    creating.current = true
    try {
      setConfigs(await api.addConfig(adding.name))
      closeDialog()
    } catch (e) {
      setAdding({ ...adding, error: e instanceof Error ? e.message : t('settings.config_create_error') })
    } finally {
      creating.current = false
    }
  }

  async function activate(id: string) {
    onBusy(true)                       // nothing is edited, saved or switched until the other config is on the page
    try {
      setConfigs(await api.activateConfig(id))
      await onSwitched()
    } catch (e) {
      fail(e, t('settings.config_switch_error'))
    } finally {
      onBusy(false)
    }
  }

  return (
    <div className="space-y-5 pt-3">
      <p className={`${hintClass} leading-relaxed max-w-prose`}>{t('settings.config_intro')}</p>
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
          {t('settings.config_yours')} <span className="ml-1 text-sm font-normal text-zinc-500 dark:text-zinc-400">{configs?.length ?? 0}</span>
        </h2>
        <button type="button" className={`${btnPrimary} inline-flex items-center gap-2`} onClick={(e) => { opener.current = e.currentTarget; setAdding({ name: '' }) }}>
          <span aria-hidden="true" className="text-lg leading-none">+</span> {t('settings.config_new')}
        </button>
      </div>
      <ul className="space-y-3 list-none p-0 m-0">
        {configs?.map((c, i) => (
          <li key={c.id} className={`flex items-center gap-4 px-5 py-4 rounded-2xl border ${c.active ? 'border-blue-500 bg-blue-50 dark:bg-blue-950/30' : 'border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60'}`}>
            <span className={`w-10 h-10 flex items-center justify-center rounded-full text-sm font-semibold shrink-0 ${c.active ? 'bg-blue-600 text-white' : 'bg-zinc-200 dark:bg-zinc-700'}`} aria-hidden="true">#{i + 1}</span>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <p className="text-base font-semibold truncate">{c.name}</p>
                {c.active && <span className="text-xs px-2 py-0.5 rounded-md font-medium bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300">{t('settings.config_in_use')}</span>}
              </div>
              <p className={`${hintClass} font-mono break-all`}>{c.path}</p>
            </div>
            {!c.active && (
              <button type="button" className={outlineBtn} aria-label={t('settings.config_use_named', { name: c.name })} onClick={() => void activate(c.id)}>{t('settings.config_use')}</button>
            )}
            <a href={`/api/preferences/configs/${encodeURIComponent(c.id)}/download`} download className={`${iconBtn} no-underline`}
               aria-label={t('settings.config_download_named', { name: c.name })} title={t('settings.config_download')}>
              <DownloadIcon />
            </a>
          </li>
        ))}
      </ul>
      <p className={hintClass}>{t('settings.config_hint')}</p>
      {adding && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={closeDialog}>
          <div role="dialog" aria-modal="true" aria-label={t('settings.config_new')}
               onKeyDown={(e) => {
                 if (e.key === 'Escape') { closeDialog(); return }
                 if (e.key !== 'Tab') return
                 // the focus stays in the dialog: Tab from the last control goes to the first, and Shift+Tab the other way
                 const inside = [...e.currentTarget.querySelectorAll<HTMLElement>('input, button:not([disabled])')]
                 const first = inside[0], last = inside[inside.length - 1]
                 if (!first || !last) return
                 if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus() }
                 else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus() }
               }}
               className="w-full max-w-md rounded-2xl bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-700 p-6 space-y-4"
               onClick={(e) => e.stopPropagation()}>
            <h2 className="text-lg font-semibold">{t('settings.config_new')}</h2>
            <div>
              <BoxField label={t('settings.config_name')}>
                <input className={boxInput} aria-label={t('settings.config_name')} autoFocus value={adding.name}
                       onChange={(e) => setAdding({ name: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter') void create() }} />
              </BoxField>
              {adding.error && <p role="alert" className="text-xs text-red-600 dark:text-red-400 mt-1 px-1">{adding.error}</p>}
            </div>
            <p className={hintClass}>{t('settings.config_name_hint')}</p>
            <div className="flex items-center justify-end gap-2 pt-3 border-t border-zinc-200 dark:border-zinc-800">
              <button type="button" className={outlineBtn} onClick={closeDialog}>{t('settings.config_cancel')}</button>
              <button type="button" className={btnPrimary} disabled={!adding.name.trim()} onClick={() => void create()}>{t('settings.config_create')}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ── The page ─────────────────────────────────────────────────────────────

export default function SettingsPage({ version, onWelcomeHiddenChange }: Props) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  usePageTrail({ title: t('navbar.settings'), icon: TRAIL_ICONS.settings })
  const [section, setSection] = useState<SectionId>('general')
  const [saved, setSaved] = useState<Preferences | null>(null)    // what the backend has
  const [draft, setDraft] = useState<Preferences | null>(null)    // what the form says
  const [logInfo, setLogInfo] = useState<LogInfo | null>(null)
  const [status, setStatus] = useState<{ kind: 'idle' | 'saving' | 'saved' | 'error'; message?: string }>({ kind: 'idle' })
  const [source, setSource] = useState<SourceId>('trapper')
  const [picking, setPicking] = useState<'output_dir' | 'data_dir' | null>(null)

  /** Arrows, Home and End move among the tabs of the sources, as the tabs pattern says. */
  function onSourceKey(e: React.KeyboardEvent) {
    const ids = SOURCES.map((x) => x.id)
    const at = ids.indexOf(source)
    const next = e.key === 'ArrowRight' ? ids[(at + 1) % ids.length] : e.key === 'ArrowLeft' ? ids[(at - 1 + ids.length) % ids.length]
      : e.key === 'Home' ? ids[0] : e.key === 'End' ? ids[ids.length - 1] : null
    if (next === null) return
    e.preventDefault()
    setSource(next)
    document.getElementById(`source-tab-${next}`)?.focus()
  }

  const loadLog = () => api.getLogInfo().then(setLogInfo).catch(() => {})

  // Also after switching config, which discards whatever was not saved.
  function reload(): Promise<void> {
    void loadLog()
    return api.getPreferences()
      .then((p) => { setSaved(p); setDraft(p); setStatus({ kind: 'idle' }); onWelcomeHiddenChange(p.show_welcome === false) })
      .catch((e) => {
        setSaved(null)      // when it fails after a switch, the form on the page is of the config left: it must not be saved into the new one
        setDraft(null)
        setStatus({ kind: 'error', message: e instanceof Error ? e.message : String(e) })
      })
  }

  useEffect(() => { void reload() }, [])

  // The focus was on Save, which the save disabled: it goes to the message of the answer, which is read, and Tab goes on from there.
  const note = useRef<HTMLParagraphElement>(null)
  const wasSaving = useRef(false)
  useEffect(() => {
    if (wasSaving.current && status.kind !== 'saving') note.current?.focus()
    wasSaving.current = status.kind === 'saving'
  }, [status.kind])

  const set = <K extends keyof Preferences>(key: K, value: Preferences[K]) => {
    setDraft((d) => (d ? { ...d, [key]: value } : d))
    setStatus({ kind: 'idle' })
  }
  const dirty = !!draft && !!saved && (Object.keys(draft) as (keyof Preferences)[]).some((k) => draft[k] !== saved[k])

  async function handleSave() {
    if (!draft || !saved) return
    setStatus({ kind: 'saving' })
    try {
      const changes = Object.fromEntries((Object.keys(draft) as (keyof Preferences)[]).filter((k) => draft[k] !== saved[k]).map((k) => [k, draft[k]]))
      const answer = await api.savePreferences(changes)
      setSaved(answer)
      setDraft(answer)
      onWelcomeHiddenChange(answer.show_welcome === false)
      setStatus({ kind: 'saved' })
      void loadLog()
    } catch (e) {
      setStatus({ kind: 'error', message: e instanceof Error ? e.message : String(e) })
    }
  }

  // A save in flight: nothing is edited and no section or config is switched until it is answered, so what the answer says
  // and what the form holds cannot disagree, and a save cannot land in a config switched to meanwhile.
  const [switching, setSwitching] = useState(false)
  const saving = status.kind === 'saving' || switching
  // What the saved mode shows (it applies once saved); a config in Normal mode has no Config section to stay on.
  const shown = SECTIONS.filter((s) => !EXPERT_ONLY.includes(s.id) || saved?.expert)
  const current: SectionId = shown.some((s) => s.id === section) ? section : 'general'
  // the length of an occasion is one box: in hours when there are hours, else in days
  const occasionInHours = !!draft && draft.occasion_hours > 0
  const occasionLimits = occasionInHours ? ([1, RANGES.occasion_hours[1]] as const) : RANGES.occasion_days
  const occasionBad = !!draft && (occasionInHours ? outOfRange('occasion_hours', draft.occasion_hours) : outOfRange('occasion_days', draft.occasion_days))
  const levels = LEVELS.map((value) => ({ value, label: t(`settings.level_${value}`), hint: t(`settings.level_${value}_hint`) }))

  return (
    <div className="mx-auto px-4 py-6 flex flex-col md:flex-row gap-6" style={{ maxWidth: 1000 }}>
      {/* Sidebar */}
      <nav className="md:w-56 shrink-0 md:border-r border-zinc-200 dark:border-zinc-800 md:pr-5" aria-label={t('settings.sections')}>
        <button type="button" onClick={() => navigate(-1)} disabled={saving}
                className="flex items-center gap-2 px-3 py-2 mb-3 text-sm text-zinc-500 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-100 transition-colors">
          <BackIcon />{t('settings.back')}
        </button>
        <ul className="flex md:flex-col gap-2 overflow-x-auto">
          {shown.map(({ id, icon: SectionIcon }) => (
            <li key={id} className="shrink-0">
              <button type="button" onClick={() => setSection(id)} disabled={saving} aria-current={current === id ? 'page' : undefined}
                      className={['w-full flex items-center gap-3 px-4 py-3 rounded-xl text-base transition-colors',
                        current === id ? 'bg-blue-600 text-white' : 'text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800'].join(' ')}>
                <SectionIcon /><span>{t(`settings.section_${id}`)}</span>
              </button>
            </li>
          ))}
        </ul>
      </nav>

      {/* Section */}
      <div className="flex-1 min-w-0">
        <h1 className="text-2xl font-semibold mb-2">{t(`settings.section_${current}`)}</h1>
        <fieldset disabled={saving} className="m-0 min-w-0 border-0 p-0">

        {!draft && status.kind !== 'error' && <p className="text-sm text-zinc-500 dark:text-zinc-400 py-5">{t('settings.loading')}</p>}
        {!draft && status.kind === 'error' && <p role="alert" className="text-sm text-red-600 dark:text-red-400 py-5">{status.message}</p>}

        {draft && saved && current === 'general' && (
          <div className="space-y-5 pt-5">
            <AboutBlock version={version} />
            <GroupCard title={t('settings.mode_title')} description={t('settings.mode_desc')}>
              <RadioCards label={t('settings.mode_title')} value={draft.expert ? 'expert' : 'normal'}
                          options={[{ value: 'normal', label: t('settings.mode_normal'), hint: t('settings.mode_normal_hint') },
                                    { value: 'expert', label: t('settings.mode_expert'), hint: t('settings.mode_expert_hint') }]}
                          onChange={(v) => set('expert', v === 'expert')} />
            </GroupCard>
            <GroupCard title={t('settings.output_dir')} description={t('settings.output_dir_hint')}>
              <div className="flex gap-2 items-stretch">
                <div className="flex-1 min-w-0">
                  <TextBox label={t('settings.output_dir')} value={draft.output_dir} mono placeholder={t('setup.placeholder_output_dir')}
                           onChange={(v) => set('output_dir', v)} />
                </div>
                <button type="button" className={outlineBtn} onClick={() => setPicking('output_dir')}>{t('setup.browse')}</button>
              </div>
            </GroupCard>
            <GroupCard title={t('settings.welcome_title')} description={t('settings.welcome_desc')}>
              <CheckOption label={t('settings.show_welcome')} checked={draft.show_welcome} onChange={(v) => set('show_welcome', v)} />
            </GroupCard>
            {saved.expert && <GroupCard title={t('settings.log_title')} description={t('settings.log_desc')}>
              <RadioCards label={t('settings.log_level')} value={draft.log_level} options={levels} onChange={(v) => set('log_level', v)} />
              {logInfo?.level_override && (
                <p className="text-xs text-amber-700 dark:text-amber-400">
                  {t('settings.log_override_pre')} <span className="font-mono">CAMTRAP_LOG_LEVEL</span> {t('settings.log_override_mid')} <strong>{logInfo.level_override}</strong> {t('settings.log_override_post')}
                </p>
              )}
              {logInfo && <LogFile info={logInfo} onCleared={() => void loadLog()} />}
            </GroupCard>}
          </div>
        )}

        {draft && saved && current === 'defaults' && (
          <div className="space-y-5 pt-5">
            <p className="text-sm text-zinc-500 dark:text-zinc-400">{t('settings.defaults_intro')}</p>
            <GroupCard title={t('settings.defaults_sampling')} description={t('settings.defaults_sampling_desc')}>
              <div>
                {/* the box shows the length in the unit chosen: days, or hours when there are hours */}
                <label htmlFor="defaults-occ" className="block text-sm font-semibold mb-1.5 text-zinc-700 dark:text-zinc-300">{t('setup.label_occasion_length')}</label>
                <OccasionLength id="defaults-occ" days={draft.occasion_days} hours={draft.occasion_hours} inputClass={`rounded-xl px-4 py-2 bg-zinc-100 dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100 border outline-none focus:border-blue-500 ${occasionBad ? 'border-red-500' : 'border-transparent'}`}
                                onChange={(d, h) => { setDraft((x) => (x ? { ...x, occasion_days: d, occasion_hours: h } : x)); setStatus({ kind: 'idle' }) }} />
                {occasionBad
                  ? <p role="alert" className="text-xs text-red-600 dark:text-red-400 mt-1">{t('settings.defaults_whole', { min: occasionLimits[0], max: occasionLimits[1] })}</p>
                  : <p className={`${hintClass} mt-1`}>{draft.occasion_hours > 0 ? t('setup.hint_occasion_hours') : t('setup.hint_occasion_days')}</p>}
              </div>
              <NumberBox label={t('setup.label_gap')} value={draft.gap_seconds} limits={RANGES.gap_seconds} whole hint={t('setup.hint_gap')} onChange={(v) => set('gap_seconds', v)} />
            </GroupCard>
            <GroupCard title={t('settings.defaults_review')} description={t('settings.defaults_review_desc')}>
              <NumberBox label={t('setup.label_min_score')} value={draft.min_score} limits={RANGES.min_score} step={0.05} hint={t('setup.hint_min_score')} onChange={(v) => set('min_score', v)} />
              <RadioCards label={t('setup.label_review_order')} value={draft.review_order} onChange={(v) => set('review_order', v)}
                          options={[{ value: 'score', label: t('settings.order_score'), hint: t('settings.order_score_hint') },
                                    { value: 'time', label: t('settings.order_time'), hint: t('settings.order_time_hint') }]} />
              <CheckOptionWithHint label={t('setup.label_burst_context')} hint={t('setup.hint_burst_context')} checked={draft.include_burst_context} onChange={(v) => set('include_burst_context', v)} />
              <NumberBox label={t('setup.label_review_idle_seconds')} value={draft.review_idle_seconds} limits={RANGES.review_idle_seconds} whole hint={t('setup.hint_review_idle_seconds')} onChange={(v) => set('review_idle_seconds', v)} />
            </GroupCard>
            <GroupCard title={t('settings.defaults_confirmation')} description={t('settings.defaults_confirmation_desc')}>
              <TextBox label={t('setup.label_classified_by')} value={draft.classified_by} mono maxLength={120} onChange={(v) => set('classified_by', v)} />
              <p className={`${hintClass} -mt-2 px-1`}>{t('setup.hint_classified_by')}</p>
              <CheckOptionWithHint label={t('setup.label_extended_confirmation')} hint={t('setup.hint_extended_confirmation')} checked={draft.extended_confirmation} onChange={(v) => set('extended_confirmation', v)} />
              <CheckOptionWithHint label={t('setup.label_record_rejection_species')} hint={t('setup.hint_record_rejection_species')} checked={draft.record_rejection_species} onChange={(v) => set('record_rejection_species', v)} />
            </GroupCard>
          </div>
        )}

        {draft && saved && current === 'sources' && (
          <div className="space-y-5 pt-5">
            <p className="text-sm text-zinc-500 dark:text-zinc-400">{t('settings.sources_intro')}</p>
            <div role="tablist" aria-label={t('settings.section_sources')} className="flex flex-wrap gap-2" onKeyDown={onSourceKey}>
              {SOURCES.map(({ id, used }) => {
                const on = used(draft)
                return (
                  <button key={id} id={`source-tab-${id}`} type="button" role="tab" aria-selected={source === id} aria-controls="source-panel"
                          tabIndex={source === id ? 0 : -1} onClick={() => setSource(id)}
                          className={`inline-flex h-10 items-center gap-2 rounded-lg border px-4 text-sm font-medium transition-colors ${
                            source === id
                              ? 'border-blue-500 bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300'
                              : 'border-zinc-200 dark:border-zinc-700 text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800'}`}>
                    {t(`settings.source_${id}`)}
                    {id === 'agouti'
                      ? <span className="rounded-full bg-zinc-200 dark:bg-zinc-700 px-2 py-0.5 text-[11px] font-normal text-zinc-600 dark:text-zinc-300">{t('settings.soon')}</span>
                      : <>
                          <span aria-hidden="true" title={on ? t('settings.used') : t('settings.not_used')} className={`h-2 w-2 rounded-full ${on ? 'bg-emerald-500' : 'bg-zinc-400'}`} />
                          {' '}
                          <span className="sr-only">{on ? t('settings.used') : t('settings.not_used')}</span>
                        </>}
                  </button>
                )
              })}
            </div>

            <div role="tabpanel" id="source-panel" aria-labelledby={`source-tab-${source}`} className="space-y-5">
            {source === 'trapper' && (
              <>
                <GroupCard title={t('settings.trapper_server')} description={t('settings.trapper_password_hint')}>
                  <TextBox label={t('setup.trapper_url')} value={draft.trapper_url} mono placeholder="https://trapper.example.com"
                           autoComplete="url" onChange={(v) => set('trapper_url', v)} />
                  <TextBox label={t('setup.trapper_user')} value={draft.trapper_user} mono placeholder={t('setup.trapper_user_placeholder')}
                           autoComplete="username" onChange={(v) => set('trapper_user', v)} />
                </GroupCard>
                <GroupCard title={t('settings.trapper_certificate')} description={t('setup.trapper_self_signed_hint')}>
                  <CheckOption label={t('setup.trapper_self_signed')} checked={!draft.trapper_verify_ssl} onChange={(v) => set('trapper_verify_ssl', !v)} />
                </GroupCard>
              </>
            )}

            {source === 'local' && (
              <GroupCard title={t('settings.local_title')} description={t('settings.local_desc')}>
                <div className="flex gap-2 items-stretch">
                  <div className="flex-1 min-w-0">
                    <TextBox label={t('settings.data_dir')} value={draft.data_dir} mono placeholder={t('settings.data_dir_placeholder')}
                             onChange={(v) => set('data_dir', v)} />
                  </div>
                  <button type="button" className={outlineBtn} onClick={() => setPicking('data_dir')}>{t('setup.browse')}</button>
                </div>
              </GroupCard>
            )}

            {source === 'agouti' && (
              <GroupCard title={t('settings.source_agouti')} description={t('settings.agouti_desc')}>
                <p className="text-sm text-amber-700 dark:text-amber-400" role="status">{t('settings.agouti_soon')}</p>
              </GroupCard>
            )}
            </div>
          </div>
        )}

        {current === 'config' && (
          <ConfigsEditor onSwitched={reload} onBusy={setSwitching} onError={(message) => setStatus({ kind: 'error', message })} />
        )}
        {current === 'config' && status.kind === 'error' && <p role="alert" className="text-sm text-red-600 dark:text-red-400 pt-3">{status.message}</p>}

        {draft && current !== 'config' && (
          <div className="flex items-center justify-end gap-4 pt-5 mt-2 border-t border-zinc-200 dark:border-zinc-800">
            {status.kind === 'error' && <p ref={note} tabIndex={-1} role="alert" className="text-sm text-red-600 dark:text-red-400 mr-auto outline-none">{status.message}</p>}
            {!parametersValid(draft) && <p className="text-sm text-red-600 dark:text-red-400 mr-auto">{t('settings.defaults_fix')}</p>}
            {status.kind === 'saved' && <p ref={note} tabIndex={-1} role="status" className="text-sm text-emerald-700 dark:text-emerald-400 mr-auto outline-none">{t('settings.saved')}</p>}
            <button type="button" className={btnPrimary} disabled={!dirty || !parametersValid(draft) || status.kind === 'saving'} onClick={() => void handleSave()}>
              {status.kind === 'saving' ? t('settings.saving') : t('settings.save')}
            </button>
          </div>
        )}
        </fieldset>
      </div>

      {picking && (
        <DirectoryPicker title={t(picking === 'data_dir' ? 'settings.data_dir_picker_title' : 'setup.output_dir_picker_title')} initialPath={draft?.[picking] || undefined} onSelect={(path) => { set(picking, path); setPicking(null) }} onClose={() => setPicking(null)} />
      )}
    </div>
  )
}
