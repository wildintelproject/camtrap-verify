import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type Preferences } from '../api'
import DirectoryPicker from '../components/DirectoryPicker'
import { PAGE_CLASS, PageTitle } from '../components/PageBar'
import { TRAIL_ICONS, usePageTrail } from '../components/Trail'
import { LANGUAGES } from '../i18n'

const inputClass = 'w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100 focus:outline-none focus:ring-1 focus:ring-blue-500'
const labelClass = 'block text-sm font-semibold mb-1.5 text-zinc-700 dark:text-zinc-300'
const hintClass = 'text-xs text-zinc-500 dark:text-zinc-400 mt-1'
const btnOutline = 'px-4 py-2 text-sm border border-zinc-300 dark:border-zinc-600 text-zinc-700 dark:text-zinc-300 rounded hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors'
const btnPrimary = 'px-6 py-2.5 text-sm bg-blue-600 text-white rounded-xl hover:bg-blue-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed'

type SectionId = 'general' | 'trapper'

interface Props {
  /** The welcome page was turned on or off here: the app opens accordingly. */
  onWelcomeHiddenChange: (hidden: boolean) => void
}

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  )
}

const SECTIONS: { id: SectionId; icon: ReactNode }[] = [
  { id: 'general', icon: <Icon><path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" /></Icon> },
  { id: 'trapper', icon: <Icon><circle cx="12" cy="12" r="10" /><path d="M2 12h20" /><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" /></Icon> },
]

function Switch({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)} className="flex items-start gap-3 w-full text-left group">
      <span className={`mt-0.5 relative flex-shrink-0 w-10 h-6 rounded-full transition-colors ${checked ? 'bg-blue-600' : 'bg-zinc-600'}`}>
        <span className={`absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform ${checked ? 'translate-x-4' : 'translate-x-0'}`} />
      </span>
      <span>
        <span className="block text-sm font-semibold text-zinc-700 dark:text-zinc-300 group-hover:text-zinc-900 dark:group-hover:text-zinc-100 transition-colors">{label}</span>
        {hint && <span className={hintClass}>{hint}</span>}
      </span>
    </button>
  )
}

export default function SettingsPage({ onWelcomeHiddenChange }: Props) {
  const { t, i18n } = useTranslation()
  usePageTrail({ title: t('navbar.settings'), icon: TRAIL_ICONS.settings })
  const [section, setSection] = useState<SectionId>('general')
  const [saved, setSaved] = useState<Preferences | null>(null)    // what the backend has
  const [draft, setDraft] = useState<Preferences | null>(null)    // what the form says
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [status, setStatus] = useState<{ kind: 'ok' | 'error'; message: string } | null>(null)
  const [picking, setPicking] = useState(false)

  useEffect(() => {
    api.getPreferences()
      .then((p) => { setSaved(p); setDraft(p) })
      .catch((e) => setLoadError(e instanceof Error ? e.message : String(e)))
  }, [])

  const code = LANGUAGES.find((l) => l.code === i18n.resolvedLanguage)?.code ?? LANGUAGES[0].code

  if (loadError) return <div className={PAGE_CLASS}><p role="alert" className="text-red-600 dark:text-red-400">{loadError}</p></div>
  if (!saved || !draft) return (
    <div className="flex justify-center py-16"><div className="w-8 h-8 border-2 border-zinc-600 border-t-blue-500 rounded-full animate-spin" /></div>
  )

  const set = <K extends keyof Preferences>(key: K, value: Preferences[K]) => {
    setStatus(null)
    setDraft((d) => (d ? { ...d, [key]: value } : d))
  }
  const dirty = (Object.keys(draft) as (keyof Preferences)[]).some((k) => draft[k] !== saved[k])

  async function save() {
    if (!draft || !saved) return
    setSaving(true)
    setStatus(null)
    try {
      const changes = Object.fromEntries((Object.keys(draft) as (keyof Preferences)[]).filter((k) => draft[k] !== saved[k]).map((k) => [k, draft[k]]))
      const answer = await api.savePreferences(changes)
      setSaved(answer)
      setDraft(answer)
      onWelcomeHiddenChange(answer.show_welcome === false)
      setStatus({ kind: 'ok', message: t('settings.saved') })
    } catch (e) {
      setStatus({ kind: 'error', message: e instanceof Error ? e.message : String(e) })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className={PAGE_CLASS}>
      <PageTitle title={t('settings.title')} description={t('settings.description')} />
      <div className="flex flex-col gap-6 md:flex-row">
        <nav aria-label={t('settings.sections')} className="md:w-52 shrink-0">
          <ul className="flex md:flex-col gap-1 list-none m-0 p-0">
            {SECTIONS.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  aria-current={section === s.id ? 'page' : undefined}
                  onClick={() => setSection(s.id)}
                  className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-left transition-colors ${
                    section === s.id
                      ? 'bg-zinc-200 dark:bg-zinc-800 font-semibold text-zinc-900 dark:text-zinc-100'
                      : 'text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900'
                  }`}
                >
                  {s.icon}{t(`settings.section_${s.id}`)}
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="min-w-0 flex-1 max-w-2xl">
          {section === 'general' && (
            <section aria-labelledby="settings-general" className="space-y-6">
              <h2 id="settings-general" className="text-lg font-semibold">{t('settings.section_general')}</h2>
              <div>
                <label htmlFor="settings-language" className={labelClass}>{t('settings.language')}</label>
                <select id="settings-language" className={inputClass} value={code} onChange={(e) => void i18n.changeLanguage(e.target.value)}>
                  {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
                </select>
                <p className={hintClass}>{t('settings.language_hint')}</p>
              </div>
              <div>
                <label htmlFor="settings-output" className={labelClass}>{t('settings.output_dir')}</label>
                <div className="flex gap-2">
                  <input id="settings-output" className={`${inputClass} font-mono`} value={draft.output_dir}
                         placeholder={t('setup.placeholder_output_dir')} onChange={(e) => set('output_dir', e.target.value)} />
                  <button type="button" className={btnOutline} onClick={() => setPicking(true)}>{t('setup.browse')}</button>
                </div>
                <p className={hintClass}>{t('settings.output_dir_hint')}</p>
              </div>
              <Switch checked={draft.show_welcome} onChange={(v) => set('show_welcome', v)}
                      label={t('settings.show_welcome')} hint={t('settings.show_welcome_hint')} />
            </section>
          )}

          {section === 'trapper' && (
            <section aria-labelledby="settings-trapper" className="space-y-6">
              <h2 id="settings-trapper" className="text-lg font-semibold">{t('settings.section_trapper')}</h2>
              <p className={hintClass}>{t('settings.trapper_intro')}</p>
              <div>
                <label htmlFor="settings-trapper-url" className={labelClass}>{t('setup.trapper_url')}</label>
                <input id="settings-trapper-url" className={`${inputClass} font-mono`} value={draft.trapper_url}
                       placeholder="https://trapper.example.com" autoComplete="url" onChange={(e) => set('trapper_url', e.target.value)} />
              </div>
              <div>
                <label htmlFor="settings-trapper-user" className={labelClass}>{t('setup.trapper_user')}</label>
                <input id="settings-trapper-user" className={`${inputClass} font-mono`} value={draft.trapper_user}
                       placeholder={t('setup.trapper_user_placeholder')} autoComplete="username" onChange={(e) => set('trapper_user', e.target.value)} />
                <p className={hintClass}>{t('settings.trapper_password_hint')}</p>
              </div>
              <Switch checked={!draft.trapper_verify_ssl} onChange={(v) => set('trapper_verify_ssl', !v)}
                      label={t('setup.trapper_self_signed')} hint={t('setup.trapper_self_signed_hint')} />
            </section>
          )}

          <div className="mt-8 flex flex-wrap items-center gap-3">
            <button type="button" className={btnPrimary} disabled={!dirty || saving} onClick={() => void save()}>
              {saving ? t('settings.saving') : t('settings.save')}
            </button>
            {dirty && !saving && (
              <button type="button" className={btnOutline} onClick={() => { setDraft(saved); setStatus(null) }}>{t('settings.discard')}</button>
            )}
            {status && (
              <span role={status.kind === 'error' ? 'alert' : 'status'}
                    className={`text-sm ${status.kind === 'error' ? 'text-red-600 dark:text-red-400' : 'text-emerald-600 dark:text-emerald-400'}`}>
                {status.message}
              </span>
            )}
          </div>
        </div>
      </div>

      {picking && (
        <DirectoryPicker
          title={t('setup.output_dir_picker_title')}
          onSelect={(path) => { set('output_dir', path); setPicking(false) }}
          onClose={() => setPicking(false)}
        />
      )}
    </div>
  )
}
