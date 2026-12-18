import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { APP_NAME } from '../appName'
import LanguageButton from './LanguageButton'
import { useCurrentTrail } from './Trail'
import { WildintelIcon } from './WildintelMark'

interface Props {
  version: string | null
  /** Back to the welcome page: what clicking the app's logo does. */
  onHome: () => void
  /** Opens the settings page. */
  onOpenSettings: () => void
  settingsOpen: boolean
}

/** The published documentation (docs/, see mkdocs.yml's site_url). */
export const DOCS_URL = 'https://wildintelproject.github.io/camtrap-verify/'

const btnOutline = 'px-3 py-1.5 text-sm border border-zinc-300 dark:border-zinc-600 rounded hover:bg-zinc-100 dark:hover:bg-zinc-800 text-zinc-700 dark:text-zinc-300 transition-colors'

export default function Navbar({ version, onHome, onOpenSettings, settingsOpen }: Props) {
  const { t } = useTranslation()
  const trail = useCurrentTrail()
  const [dark, setDark] = useState(true)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
  }, [dark])

  return (
    <header className="border-b border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 print:hidden">
      <div className="max-w-screen-2xl mx-auto px-4 py-2 flex flex-wrap items-center gap-3">
        <WildintelIcon size={48} />
        <button type="button" aria-label={t('navbar.home')} title={t('navbar.home')} onClick={onHome}
                className="flex h-12 w-12 shrink-0 overflow-hidden rounded-xl hover:opacity-80 transition-opacity">
          <img src="/logo.svg" alt="" width={48} height={48} className="h-full w-full" />
        </button>
        <div className="min-w-0 flex-1 flex flex-col justify-center gap-0.5">
          <div className="flex items-center gap-2">
            <span className="font-bold text-zinc-900 dark:text-zinc-100 text-lg leading-tight">{APP_NAME}</span>
            {version && (
              <span className="rounded-full bg-cyan-100 dark:bg-cyan-950 px-2 py-0.5 text-xs font-mono text-cyan-700 dark:text-cyan-300">v{version}</span>
            )}
          </div>
          {trail && (
            <nav aria-label={t('navbar.youAreHere')} className="flex min-w-0 items-center gap-1.5 text-sm text-zinc-500 dark:text-zinc-400">
              {trail.steps.map((step, i) => {
                const last = i === trail.steps.length - 1
                return (
                  <span key={`${i}-${step.label}`} className="flex shrink-0 items-center gap-1.5">
                    {i > 0 && <span aria-hidden="true">›</span>}
                    {last
                      ? (
                        <span aria-current="page" className="inline-flex items-center gap-2 rounded-full border border-emerald-600/60 dark:border-emerald-500/50 bg-emerald-100 dark:bg-emerald-950/60 px-3 py-1 font-medium text-zinc-900 dark:text-zinc-100">
                          {step.icon && (
                            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4 fill-none stroke-current text-emerald-600 dark:text-emerald-400" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{step.icon}</svg>
                          )}
                          {step.label}
                        </span>
                      )
                      : step.onClick
                        ? <button type="button" className="underline underline-offset-2 hover:text-zinc-900 dark:hover:text-zinc-100" onClick={step.onClick}>{step.label}</button>
                        : <span>{step.label}</span>}
                  </span>
                )
              })}
            </nav>
          )}
        </div>

        <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
          <a
            className={`${btnOutline} no-underline`}
            href={DOCS_URL} target="_blank" rel="noopener noreferrer"
            title={t('navbar.helpTitle')}
          >
            ? {t('navbar.help')}
          </a>
          <LanguageButton />
          <button
            className={`${btnOutline} ${settingsOpen ? 'bg-zinc-100 dark:bg-zinc-800' : ''}`}
            title={t('navbar.settings')} aria-label={t('navbar.settings')} aria-pressed={settingsOpen}
            onClick={onOpenSettings}
          >
            ⚙️
          </button>
          <button
            className={btnOutline}
            title={dark ? t('navbar.toLight') : t('navbar.toDark')} aria-label={dark ? t('navbar.toLight') : t('navbar.toDark')}
            onClick={() => setDark(d => !d)}
          >
            {dark ? '☀️' : '🌙'}
          </button>
        </div>
      </div>
    </header>
  )
}
