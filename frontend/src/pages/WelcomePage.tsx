import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../api'
import { APP_NAME } from '../appName'
import DirectoryPicker from '../components/DirectoryPicker'
import RelinkDialog from '../components/RelinkDialog'
import SessionNameEditor from '../components/SessionNameEditor'
import ToolOfWildintel from '../components/ToolOfWildintel'
import type { RecentSession, RelinkStatus } from '../types'

interface Props {
  /** A session is now the active one: the app knows it is ready. */
  onSetup: () => void
  /** Whether this page is not shown when the app starts. */
  hidden: boolean
  /** The tick was changed (already saved). */
  onHiddenChange: (hidden: boolean) => void
  ready: boolean
}

function SmallSpinner() {
  return <span className="inline-block w-4 h-4 border-2 border-white/40 border-t-white rounded-full animate-spin" />
}

/** What the application does, in four points. */
const POINTS = ['feat_dir', 'feat_species', 'feat_period', 'feat_params'] as const

export default function WelcomePage({ onSetup, hidden, onHiddenChange, ready }: Props) {
  const navigate = useNavigate()
  const { t, i18n } = useTranslation()
  const [sessionPickerOpen, setSessionPickerOpen] = useState(false)
  const [loadingSession, setLoadingSession] = useState(false)
  const [sessionError, setSessionError] = useState<string | null>(null)
  const [sessionSummary, setSessionSummary] = useState<{
    speciesCount: number; resolved: number; total: number; pct: number
  } | null>(null)
  const [importPickerOpen, setImportPickerOpen] = useState(false)
  const [pendingRelink, setPendingRelink] = useState<RelinkStatus | null>(null)
  const [recentSessions, setRecentSessions] = useState<RecentSession[]>([])
  const [renamingDir, setRenamingDir] = useState<string | null>(null)
  const [hideError, setHideError] = useState<string | null>(null)

  useEffect(() => {
    api.getRecentSessions().then(setRecentSessions).catch(() => setRecentSessions([]))
  }, [])

  useEffect(() => {
    if (!ready) return
    api.getSpecies().then((sp) => {
      const total    = sp.reduce((s, x) => s + x.n_total_combos, 0)
      const resolved = sp.reduce((s, x) => s + x.n_resolved, 0)
      const pct      = total > 0 ? Math.round(resolved / total * 100) : 0
      setSessionSummary({ speciesCount: sp.length, resolved, total, pct })
    }).catch(() => {})
  }, [ready])

  async function hideNextTime(next: boolean) {
    setHideError(null)
    try {
      await api.setShowWelcome(!next)
      onHiddenChange(next)
    } catch (e) {
      setHideError(e instanceof Error ? e.message : t('welcome.hide_error'))
    }
  }

  async function handleLoadSession(path: string) {
    setSessionPickerOpen(false)
    setLoadingSession(true)
    setSessionError(null)
    try {
      const r = await api.loadSession(path)
      onSetup()
      if (r.relink?.needs_relink) setPendingRelink(r.relink)
      else navigate('/species')
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoadingSession(false)
    }
  }

  // A session exported on another computer ("Export session" on the species index).
  // Its folders usually need pointing at this computer's.
  async function handleImportSession(path: string) {
    setImportPickerOpen(false)
    setLoadingSession(true)
    setSessionError(null)
    try {
      const r = await api.importSession(path)
      onSetup()
      if (r.relink.needs_relink) setPendingRelink(r.relink)
      else navigate('/species')
    } catch (e) {
      setSessionError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoadingSession(false)
    }
  }

  return (
    <>
      <div className="mx-auto max-w-[1100px] px-4 py-10 flex flex-col items-center" style={{ minHeight: 'calc(100vh - 56px)' }}>
        <img src="/logo.svg" alt="" aria-hidden="true" width={64} height={64} className="mb-3 h-16 w-16 rounded-2xl" />
        <h1 className="text-2xl font-bold mb-2 text-center">{APP_NAME}</h1>
        <ToolOfWildintel className="mb-5" />
        <p className="mb-8 max-w-[760px] text-center text-base leading-relaxed text-zinc-500 dark:text-zinc-400">{t('welcome.subtitle')}</p>
        <ul className="grid w-full list-none grid-cols-1 gap-x-8 gap-y-5 p-0 m-0 text-left sm:grid-cols-2 lg:grid-cols-4">
          {POINTS.map((key) => (
            <li key={key} className="flex items-start gap-3 text-sm text-zinc-500 dark:text-zinc-400">
              <svg aria-hidden="true" viewBox="0 0 24 24" className="mt-0.5 h-5 w-5 shrink-0 fill-none stroke-emerald-500" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5L20 7" /></svg>
              <span><strong className="block font-semibold text-zinc-900 dark:text-zinc-100">{t(`welcome.${key}`)}</strong>{t(`welcome.${key}_desc`)}</span>
            </li>
          ))}
        </ul>

        <div className="mt-8 flex flex-wrap justify-center gap-3">
          {ready && (
            <button
              className="px-6 py-2.5 bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 transition-colors text-base flex items-center gap-2"
              onClick={() => navigate('/species')}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <path d="M12 8v4l3 3m6-3a9 9 0 1 1-18 0 9 9 0 0 1 18 0z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
              {t('welcome.continue_session')}
            </button>
          )}
          <button
            className="px-6 py-2.5 border border-zinc-300 dark:border-zinc-600 text-zinc-700 dark:text-zinc-300 rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-700 transition-colors text-base flex items-center gap-2 disabled:opacity-50"
            onClick={() => setSessionPickerOpen(true)}
            disabled={loadingSession}
          >
            {loadingSession ? (
              <><SmallSpinner />{t('welcome.open_session_loading')}</>
            ) : (
              <>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                  <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                </svg>
                {t('welcome.open_session')}
              </>
            )}
          </button>
          <button
            className="px-6 py-2.5 border border-zinc-300 dark:border-zinc-600 text-zinc-700 dark:text-zinc-300 rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-700 transition-colors text-base disabled:opacity-50"
            onClick={() => setImportPickerOpen(true)}
            disabled={loadingSession}
          >
            {t('transfer.import')}
          </button>
          <button
            className="px-6 py-2.5 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors text-base flex items-center gap-2"
            onClick={() => navigate('/setup')}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
              <path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            {ready ? t('welcome.new_session') : t('welcome.start')}
          </button>
        </div>
        {sessionError && (
          <p className="text-red-500 dark:text-red-400 text-sm mt-3 w-full text-center">{sessionError}</p>
        )}
        {ready && sessionSummary && (
          <p className="text-zinc-500 dark:text-zinc-400 text-sm mt-3 w-full text-center">
            {t('welcome.session_summary', {
              speciesCount: sessionSummary.speciesCount,
              resolved: sessionSummary.resolved,
              total: sessionSummary.total,
              pct: sessionSummary.pct,
            })}
          </p>
        )}

        {/* a tick, to open the next times on what comes after this page */}
        <label className="mt-6 flex cursor-pointer items-center gap-2 text-sm text-zinc-600 dark:text-zinc-400">
          <input type="checkbox" checked={hidden} onChange={(e) => void hideNextTime(e.target.checked)} className="h-4 w-4 rounded border-zinc-400" />
          {t('welcome.hide')}
        </label>
        {hideError && <p role="alert" className="mt-1 text-xs text-red-600 dark:text-red-400">{hideError}</p>}

    {recentSessions.length > 0 && (
      <div className="mt-10 w-full text-left mx-auto" style={{ maxWidth: 560 }}>
        <p className="text-xs font-semibold uppercase tracking-wide text-zinc-400 dark:text-zinc-500 mb-2">
          {t('welcome.recent_sessions')}
        </p>
        <ul className="list-none p-0 m-0 space-y-1.5">
          {recentSessions.map((s) => (
            <li key={s.session_dir}>
              {renamingDir === s.session_dir ? (
                <div className="px-3 py-2 rounded border border-blue-400 dark:border-blue-600">
                  <SessionNameEditor
                    startEditing
                    sessionDir={s.session_dir}
                    name={s.session_name ?? ''}
                    fallback=""
                    className="w-full"
                    onRenamed={() => api.getRecentSessions().then(setRecentSessions).catch(() => {})}
                    onDone={() => setRenamingDir(null)}
                  />
                  <div className="text-xs text-zinc-500 dark:text-zinc-400 truncate font-mono mt-1">{s.session_dir}</div>
                </div>
              ) : (
                <div className="flex items-stretch gap-1">
                  <button
                    className="flex-1 min-w-0 text-left px-3 py-2 rounded border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors disabled:opacity-50"
                    onClick={() => handleLoadSession(s.session_dir)}
                    disabled={loadingSession}
                    aria-label={t('session_name.open', { name: s.session_name || s.target_species.join(', ') || s.session_dir })}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-zinc-900 dark:text-zinc-100 truncate">
                        {s.session_name || s.target_species.join(', ') || t('welcome.recent_untitled')}
                      </span>
                      <span className="text-xs text-zinc-400 dark:text-zinc-500 flex-shrink-0">
                        {new Date(s.last_opened).toLocaleDateString(i18n.language, { day: 'numeric', month: 'short' })}
                      </span>
                    </div>
                    {s.session_name && s.target_species.length > 0 && (
                      <div className="text-xs text-zinc-500 dark:text-zinc-400 truncate mt-0.5">{s.target_species.join(', ')}</div>
                    )}
                    <div className="text-xs text-zinc-500 dark:text-zinc-400 truncate font-mono mt-0.5">
                      {s.session_dir}
                    </div>
                  </button>
                  <button
                    type="button"
                    className="flex-shrink-0 px-2 rounded border border-zinc-200 dark:border-zinc-700 text-zinc-500 hover:text-blue-600 dark:hover:text-blue-300 hover:bg-zinc-100 dark:hover:bg-zinc-800"
                    title={t('session_name.rename_one', { name: s.session_name || s.target_species.join(', ') || s.session_dir })}
                    aria-label={t('session_name.rename_one', { name: s.session_name || s.target_species.join(', ') || s.session_dir })}
                    onClick={() => setRenamingDir(s.session_dir)}
                  >
                    ✎
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    )}

      </div>

    {sessionPickerOpen && (
      <DirectoryPicker
        onSelect={handleLoadSession}
        onClose={() => { setSessionPickerOpen(false); setSessionError(null) }}
      />
    )}
    {importPickerOpen && (
      <DirectoryPicker
        showFiles
        fileExt=".zip"
        title={t('transfer.import_title')}
        onSelect={handleImportSession}
        onClose={() => { setImportPickerOpen(false); setSessionError(null) }}
      />
    )}
    {pendingRelink && (
      <RelinkDialog
        status={pendingRelink}
        onClose={() => { setPendingRelink(null); navigate('/species') }}
        onDone={() => { setPendingRelink(null); navigate('/species') }}
      />
    )}
    </>
  )
}
