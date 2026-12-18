import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type BackupContents, type BackupPlan, type Restoration } from '../api'
import DirectoryPicker from './DirectoryPicker'
import { btnPrimary, CheckOption, GroupCard, hintClass, outlineBtn, RadioCards } from './SettingsParts'

type Mode = 'make' | 'restore'

/** Makes a backup of the settings (and, if asked, of the review of the recent sessions) and puts one back. The look is the one of
 *  the other apps' Backup: first the choice between the two, as cards. ``disabled``: the page has changes that are not saved, which
 *  a restore would drop. ``onBusy``: while a restore runs the page edits and switches nothing, so the settings it reloads afterwards
 *  are not over something typed meanwhile. */
export default function BackupPanel({ disabled, onRestored, onBusy }: { disabled: boolean; onRestored: () => Promise<void>; onBusy: (busy: boolean) => void }) {
  const { t } = useTranslation()
  const [mode, setMode] = useState<Mode>('make')
  const [withSessions, setWithSessions] = useState(false)
  const [picking, setPicking] = useState(false)
  const [path, setPath] = useState('')
  const [contents, setContents] = useState<BackupContents | null>(null)
  const [replace, setReplace] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<Restoration | null>(null)
  const [plan, setPlan] = useState<BackupPlan | null>(null)    // what the backup would leave out of the sessions, said before it is downloaded
  const attempt = useRef(0)       // a file chosen while another is being read: only the last one is shown
  const submitting = useRef(false)    // a second click before the page has drawn that it is busy

  useEffect(() => {
    setPlan(null)
    if (mode !== 'make' || !withSessions) return
    let current = true
    api.backupPlan(true).then((p) => { if (current) setPlan(p) }).catch(() => { if (current) setPlan(null) })
    return () => { current = false }
  }, [mode, withSessions])

  function changeMode(next: Mode) {
    attempt.current += 1
    setMode(next)
    setPath(''); setContents(null); setReplace(false); setError(null); setDone(null); setBusy(false)
  }

  async function choose(chosen: string) {
    const mine = ++attempt.current
    setPicking(false)
    setPath(chosen); setContents(null); setReplace(false); setError(null); setDone(null); setBusy(true)
    try {
      const read = await api.readBackup(chosen)
      if (mine === attempt.current) setContents(read)
    } catch (e) {
      if (mine === attempt.current) setError(e instanceof Error ? e.message : t('backup.failed_read'))
    } finally {
      if (mine === attempt.current) setBusy(false)
    }
  }

  async function restore() {
    if (!contents || busy || disabled || submitting.current) return
    const here = contents.sessions.filter((s) => s.exists).length
    if (replace && !window.confirm(t('backup.confirm_replace', { settings: contents.settings.different, sessions: here }))) return
    submitting.current = true
    const mine = ++attempt.current
    setBusy(true); setError(null); onBusy(true)
    try {
      const answer = await api.restoreBackup(path, replace)
      await onRestored()                      // what was restored is on the page, whatever the user did meanwhile
      if (mine === attempt.current) { setDone(answer); setContents(null) }
    } catch (e) {
      if (mine === attempt.current) setError(e instanceof Error ? e.message : t('backup.failed_restore'))
    } finally {
      submitting.current = false
      onBusy(false)
      if (mine === attempt.current) setBusy(false)
    }
  }

  // the date of the manifest as a date, or nothing: it comes from the file
  const made = contents && contents.manifest.created_at ? new Date(contents.manifest.created_at) : null
  const holds = contents?.sessions.length ?? 0
  const invalid = contents?.sessions.some((s) => s.invalid) ?? false
  return (
    <div className="space-y-5 pt-5">
      <p className="text-sm text-zinc-500 dark:text-zinc-400">{t('backup.intro')}</p>
      <RadioCards<Mode> label={t('backup.what')} value={mode} onChange={changeMode}
                        options={[{ value: 'make', label: t('backup.make'), hint: t('backup.make_hint') },
                                  { value: 'restore', label: t('backup.restore'), hint: t('backup.restore_hint') }]} />

      {mode === 'make' && (
        <GroupCard title={t('backup.make')} description={t('backup.never')}>
          <CheckOption label={t('backup.with_sessions')} checked={withSessions} onChange={setWithSessions} />
          <p className={`${hintClass} -mt-2 px-8`}>{t('backup.with_sessions_hint')}</p>
          <div>
            <p className="text-sm font-semibold text-zinc-800 dark:text-zinc-200 mb-1">{t('backup.will_hold')}</p>
            <ul className="list-disc pl-5 text-sm text-zinc-700 dark:text-zinc-300 space-y-0.5">
              <li>{t('backup.holds_settings')}</li>
              {withSessions && <li>{t('backup.holds_sessions')}</li>}
            </ul>
          </div>
          {plan && plan.left_out.length > 0 && (
            <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 dark:border-amber-700 dark:bg-amber-950/40 p-3 text-sm text-amber-900 dark:text-amber-200">
              <p className="font-semibold">{t('backup.left_out_title', { count: plan.left_out.length })}</p>
              <ul aria-label={t('backup.left_out_list')} className="list-disc pl-5 mt-1 space-y-0.5">
                {plan.left_out.map((x) => (
                  <li key={x.folder}><span className="font-mono">{x.folder}</span>: {t(`backup.reason_${x.reason}`)}</li>
                ))}
              </ul>
              <p className={`${hintClass} mt-1`}>{t('backup.left_out_hint')}</p>
            </div>
          )}
          {disabled && <p role="status" className="text-xs text-amber-700 dark:text-amber-400">{t('backup.unsaved_make')}</p>}
          <div>
            <a className={`${btnPrimary} inline-block`} href={api.backupUrl(withSessions)} download>{t('backup.download')}</a>
          </div>
        </GroupCard>
      )}

      {mode === 'restore' && (
        <GroupCard title={t('backup.restore')} description={t('backup.restore_desc')}>
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className={outlineBtn} disabled={busy} onClick={() => setPicking(true)}>{t('backup.choose')}</button>
            {path && <span className="font-mono text-sm break-all text-zinc-600 dark:text-zinc-300">{path}</span>}
          </div>
          {busy && !contents && <p role="status" className={hintClass}>{t('backup.reading')}</p>}
          {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}

          {contents && (
            <div className="space-y-4">
              <div>
                <p className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                  {made && !Number.isNaN(made.getTime()) && t('backup.made_on', { date: made.toLocaleString() })}
                  {contents.manifest.app_version && `${made && !Number.isNaN(made.getTime()) ? ' · ' : ''}${t('backup.by_version', { version: contents.manifest.app_version })}`}
                </p>
                <p className={`${hintClass} mt-0.5`}>{t('backup.holds')}</p>
                <ul className="list-disc pl-5 mt-1 text-sm text-zinc-700 dark:text-zinc-300 space-y-0.5">
                  <li>
                    {t('backup.settings_line', contents.settings)}
                    {contents.settings.ignored > 0 && <span className={hintClass}> · {t('backup.settings_ignored', { count: contents.settings.ignored })}</span>}
                    {contents.settings.items.length > 0 && (
                      <ul aria-label={t('backup.settings_list')} className="list-[circle] pl-5 mt-0.5 font-mono text-xs">
                        {contents.settings.items.map((i) => (
                          <li key={i.key}>{i.key}: {String(i.value)} <span className={hintClass}>({t(`backup.state_${i.state}`)})</span></li>
                        ))}
                      </ul>
                    )}
                  </li>
                  {holds > 0 && (
                    <li>{t('backup.sessions_line', { count: holds })}
                      <ul className="list-[circle] pl-5 mt-0.5">
                        {contents.sessions.map((s) => (
                          <li key={s.folder}>
                            <span className="font-mono text-xs">{s.folder}</span>{s.session_name && ` — ${s.session_name}`}{' '}
                            <span className={hintClass}>({s.invalid ? t('backup.invalid') : s.blocked ? t('backup.blocked') : s.exists ? t('backup.exists') : t('backup.new')})</span>
                          </li>
                        ))}
                      </ul>
                    </li>
                  )}
                </ul>
              </div>
              <CheckOption label={t('backup.replace')} checked={replace} onChange={setReplace} />
              <p className={`${hintClass} -mt-2 px-8`}>{t('backup.replace_hint')}</p>
              {invalid && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{t('backup.invalid_alert')}</p>}
              {disabled && <p role="alert" className="text-sm text-amber-700 dark:text-amber-400">{t('backup.unsaved')}</p>}
              <div>
                <button type="button" className={btnPrimary} disabled={busy || disabled || invalid} onClick={() => void restore()}>
                  {busy ? t('backup.restoring') : t('backup.restore_button')}
                </button>
              </div>
            </div>
          )}

          {done && (
            <div role="status" className="rounded-xl border border-emerald-300 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/40 p-4 text-sm text-emerald-900 dark:text-emerald-200 space-y-1">
              <p className="font-semibold">{t('backup.done')}</p>
              <p>{t('backup.done_settings', done.settings)}{done.settings.ignored > 0 && ` · ${t('backup.done_ignored', { count: done.settings.ignored })}`}</p>
              {(done.sessions.added + done.sessions.replaced + done.sessions.kept + done.sessions.failed.length) > 0 && <p>{t('backup.done_sessions', done.sessions)}</p>}
              {done.sessions.failed.map((f) => (
                <p key={f.folder} role="alert" className="text-red-700 dark:text-red-300">{t('backup.done_failed', { folder: f.folder, error: f.error })}</p>
              ))}
            </div>
          )}
        </GroupCard>
      )}

      {picking && (
        <DirectoryPicker showFiles fileExt=".zip" title={t('backup.picker_title')} onSelect={(chosen) => void choose(chosen)} onClose={() => setPicking(false)} />
      )}
    </div>
  )
}
