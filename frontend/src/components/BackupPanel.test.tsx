import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18n from '../i18n'

const api = vi.hoisted(() => ({
  backupPlan: vi.fn(), readBackup: vi.fn(), restoreBackup: vi.fn(), backupUrl: (withSessions: boolean) => `/api/backup?sessions=${withSessions}`,
}))
vi.mock('../api', () => ({ api }))
vi.mock('./DirectoryPicker', () => ({
  default: ({ onSelect, title }: { onSelect: (p: string) => void; title?: string }) => (
    <div data-title={title}>
      <button type="button" onClick={() => onSelect('/a.zip')}>pick /a.zip</button>
      <button type="button" onClick={() => onSelect('/b.zip')}>pick /b.zip</button>
    </div>
  ),
}))

import BackupPanel from './BackupPanel'

const contents = {
  manifest: { app: 'camtrap-verify', app_version: '1.4.0', created_at: '2026-12-18T10:00:00', version: 1 },
  settings: { new: 2, same: 1, different: 3, ignored: 1, items: [
    { key: 'trapper_url', value: 'https://trapper.example.org', state: 'new' }, { key: 'trapper_verify_ssl', value: false, state: 'new' },
    { key: 'gap_seconds', value: 90, state: 'same' }, { key: 'min_score', value: 0.7, state: 'different' },
  ] },
  sessions: [{ folder: '2026-12-01_090000', session_name: 'Foxes', exists: true, blocked: false, invalid: false },
             { folder: '2026-12-02_090000', session_name: '', exists: false, blocked: false, invalid: false },
             { folder: '2026-12-03_090000', session_name: '', exists: false, blocked: true, invalid: false }],
}
const restored = { settings: { added: 2, replaced: 0, kept: 4, ignored: 1 }, sessions: { added: 1, replaced: 0, kept: 1, failed: [] } }

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  api.readBackup.mockResolvedValue(contents)
  api.restoreBackup.mockResolvedValue(restored)
  api.backupPlan.mockResolvedValue({ sessions: [{ folder: 'a', session_name: 'A' }], left_out: [] })
})

function renderPanel(disabled = false, onRestored = vi.fn().mockResolvedValue(undefined), onBusy = vi.fn()) {
  render(<BackupPanel disabled={disabled} onRestored={onRestored} onBusy={onBusy} />)
  return onRestored
}

async function choose(file = '/a.zip') {
  await userEvent.click(screen.getByRole('radio', { name: /Restore a backup/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Choose the backup…' }))
  await userEvent.click(screen.getByRole('button', { name: `pick ${file}` }))
}

describe('making a backup', () => {
  it('downloads the settings, and the review of the sessions only when asked', async () => {
    renderPanel()
    expect(screen.getByRole('radio', { name: /Make a backup/ })).toHaveAttribute('aria-checked', 'true')
    const link = screen.getByRole('link', { name: 'Download backup' })
    expect(link).toHaveAttribute('href', '/api/backup?sessions=false')
    expect(link).toHaveAttribute('download')
    expect(screen.queryByText('The review of the recent sessions')).toBeNull()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Include the review of the recent sessions' }))
    expect(screen.getByRole('link', { name: 'Download backup' })).toHaveAttribute('href', '/api/backup?sessions=true')
    expect(screen.getByText('The review of the recent sessions')).toBeInTheDocument()
  })

  it('says that what is not saved is not in the backup', () => {
    renderPanel(true)
    expect(screen.getByRole('status')).toHaveTextContent(/not saved are not in the backup/)
  })
})

describe('restoring a backup', () => {
  it('shows what the file holds and how much of it is already here before anything is changed', async () => {
    renderPanel()
    await choose()
    expect(await screen.findByText(/Made on/)).toHaveTextContent('by version 1.4.0')
    expect(api.readBackup).toHaveBeenCalledWith('/a.zip')
    expect(screen.getByText(/Settings: 2 new, 1 the same as yours, 3 different/)).toBeInTheDocument()
    expect(screen.getByText(/Ignored, because they cannot be used: 1/)).toBeInTheDocument()
    expect(screen.getByText(/Sessions \(3\)/)).toBeInTheDocument()
    expect(screen.getByText(/Foxes/).closest('li')).toHaveTextContent('already here')
    expect(screen.getByText('2026-12-02_090000').closest('li')).toHaveTextContent('not here')
    expect(api.restoreBackup).not.toHaveBeenCalled()
  })

  it('shows each setting with its value, so a Trapper server or a turned-off check is not a surprise', async () => {
    renderPanel()
    await choose()
    const list = await screen.findByRole('list', { name: 'The settings it holds' })
    expect(list).toHaveTextContent('trapper_url: https://trapper.example.org (new)')
    expect(list).toHaveTextContent('trapper_verify_ssl: false (new)')
    expect(list).toHaveTextContent('gap_seconds: 90 (the same)')
    expect(list).toHaveTextContent('min_score: 0.7 (different)')
  })

  it('says a folder that is in the way instead of saying the session is not here', async () => {
    renderPanel()
    await choose()
    expect((await screen.findByText('2026-12-03_090000')).closest('li')).toHaveTextContent('a folder that is not a session is in the way')
  })

  it('shows no date when the file says something that is not one', async () => {
    api.readBackup.mockResolvedValue({ ...contents, manifest: { ...contents.manifest, created_at: '' } })
    renderPanel()
    await choose()
    expect(await screen.findByText(/by version 1.4.0/)).not.toHaveTextContent(/Invalid Date|Made on/)
  })

  it('adds what is missing without asking, and tells the settings page to reload', async () => {
    const onRestored = renderPanel()
    await choose()
    await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
    await waitFor(() => expect(api.restoreBackup).toHaveBeenCalledWith('/a.zip', false))
    expect(await screen.findByText('Restored')).toBeInTheDocument()
    expect(screen.getByText('Settings: 2 added, 0 replaced, 4 left as they were · Ignored, because they cannot be used: 1')).toBeInTheDocument()
    expect(screen.getByText('Sessions: 1 added, 0 replaced, 1 left as they were')).toBeInTheDocument()
    expect(onRestored).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('button', { name: 'Restore' })).toBeNull()                 // done: nothing to restore twice by accident
  })

  it('replaces what is here only after asking, and only if the user says yes', async () => {
    renderPanel()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    await choose()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Replace what is already here too' }))
    await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(confirm.mock.calls[0][0]).toMatch(/Settings that differ: 3\.\nSessions already here: 1 \(the one that is open/)      // what is lost is said, with its size
    expect(api.restoreBackup).not.toHaveBeenCalled()
    confirm.mockReturnValue(true)
    await userEvent.click(screen.getByRole('button', { name: 'Restore' }))
    await waitFor(() => expect(api.restoreBackup).toHaveBeenCalledWith('/a.zip', true))
    confirm.mockRestore()
  })

  it('says a file that cannot be read and offers nothing to restore', async () => {
    api.readBackup.mockRejectedValue(new Error('El archivo no es una copia de CamTrap Verify.'))
    renderPanel()
    await choose()
    expect(await screen.findByRole('alert')).toHaveTextContent('El archivo no es una copia de CamTrap Verify.')
    expect(screen.queryByRole('button', { name: 'Restore' })).toBeNull()
  })

  it('says the sessions that could not be written', async () => {
    api.restoreBackup.mockResolvedValue({ ...restored, sessions: { added: 0, replaced: 0, kept: 0, failed: [{ folder: 'one', error: 'disk full' }] } })
    renderPanel()
    await choose()
    await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
    expect(await screen.findByText('one could not be restored: disk full')).toBeInTheDocument()
  })

  it('says a restore that fails and keeps the file so it can be tried again', async () => {
    api.restoreBackup.mockRejectedValueOnce(new Error('La sesión «x» de la copia no es válida'))
    renderPanel()
    await choose()
    await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('La sesión «x» de la copia no es válida')
    expect(screen.getByRole('button', { name: 'Restore' })).toBeEnabled()
  })

  it('does not restore while the settings page has changes that are not saved', async () => {
    renderPanel(true)
    await choose()
    expect(await screen.findByRole('alert')).toHaveTextContent(/Save them first/)
    expect(screen.getByRole('button', { name: 'Restore' })).toBeDisabled()
  })

  it('ignores the answer of a file that came back after the user went elsewhere', async () => {
    let late!: (v: typeof contents) => void
    api.readBackup.mockReturnValueOnce(new Promise((resolve) => { late = resolve }))
    renderPanel()
    await choose('/a.zip')                                                              // slow: still being read
    await userEvent.click(screen.getByRole('radio', { name: /Make a backup/ }))
    await userEvent.click(screen.getByRole('radio', { name: /Restore a backup/ }))
    late(contents)                                                                      // it answers when nobody is waiting for it
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(screen.queryByText(/Made on/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Restore' })).toBeNull()
  })

  it('cannot choose another file while one is being read', async () => {
    api.readBackup.mockReturnValueOnce(new Promise(() => {}))
    renderPanel()
    await choose('/a.zip')
    expect(screen.getByRole('button', { name: 'Choose the backup…' })).toBeDisabled()
    expect(screen.getByRole('status')).toHaveTextContent('Reading…')
  })

  it('sends one restore when the button is clicked twice before the page draws that it is busy', async () => {
    api.restoreBackup.mockImplementation(() => new Promise((resolve) => setTimeout(() => resolve(restored), 30)))
    renderPanel()
    await choose()
    await userEvent.dblClick(await screen.findByRole('button', { name: 'Restore' }))
    await screen.findByText('Restored')
    expect(api.restoreBackup).toHaveBeenCalledTimes(1)
  })

  it('says a session of the backup that cannot be restored and offers no restore', async () => {
    api.readBackup.mockResolvedValue({ ...contents, sessions: [{ folder: 'fox', session_name: '', exists: false, blocked: false, invalid: true }] })
    renderPanel()
    await choose()
    expect((await screen.findByText('fox')).closest('li')).toHaveTextContent('a session of the backup cannot be restored')
    expect(screen.getByRole('alert')).toHaveTextContent(/cannot be restored/)
    expect(screen.getByRole('button', { name: 'Restore' })).toBeDisabled()
  })

  it('tells the page it is busy while it restores, and reloads the settings even if the user changed mode meanwhile', async () => {
    let finish!: (v: typeof restored) => void
    api.restoreBackup.mockReturnValueOnce(new Promise((resolve) => { finish = resolve }))
    const onBusy = vi.fn()
    const onRestored = renderPanel(false, vi.fn().mockResolvedValue(undefined), onBusy)
    await choose()
    await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
    expect(onBusy).toHaveBeenLastCalledWith(true)
    await userEvent.click(screen.getByRole('radio', { name: /Make a backup/ }))          // the panel alone lets it; the page does not
    finish(restored)
    await waitFor(() => expect(onRestored).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(onBusy).toHaveBeenLastCalledWith(false))
  })

  it('forgets the file when the user goes back to making a backup', async () => {
    renderPanel()
    await choose()
    await screen.findByText(/Made on/)
    await userEvent.click(screen.getByRole('radio', { name: /Make a backup/ }))
    await userEvent.click(screen.getByRole('radio', { name: /Restore a backup/ }))
    expect(screen.queryByText(/Made on/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Restore' })).toBeNull()
  })

  it('says which sessions a backup would leave out, and why, before it is downloaded', async () => {
    api.backupPlan.mockResolvedValue({ sessions: [], left_out: [
      { folder: '2026-12-01_090000', reason: 'too_large' }, { folder: '2026-12-02_090000', reason: 'not_restorable' },
      { folder: '2026-12-03_090000', reason: 'unreadable' }] })
    renderPanel()
    expect(screen.queryByRole('list', { name: 'Sessions left out' })).toBeNull()                          // nothing is asked of the sessions yet
    expect(api.backupPlan).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Include the review of the recent sessions' }))
    const list = await screen.findByRole('list', { name: 'Sessions left out' })
    expect(list).toHaveTextContent('2026-12-01_090000: its review is larger than a backup holds')
    expect(list).toHaveTextContent('2026-12-02_090000: the application could not open it again')
    expect(list).toHaveTextContent('2026-12-03_090000: it could not be read')
    expect(screen.getByRole('alert')).toHaveTextContent('Left out of this backup: 3')
    expect(screen.getByRole('link', { name: 'Download backup' })).toBeInTheDocument()                    // the backup can still be made
  })

  it('says nothing about left-out sessions when none is, or when the plan cannot be read', async () => {
    renderPanel()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Include the review of the recent sessions' }))
    await waitFor(() => expect(api.backupPlan).toHaveBeenCalledTimes(1))
    expect(screen.queryByRole('alert')).toBeNull()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Include the review of the recent sessions' }))     // off: no plan, no warning
    api.backupPlan.mockRejectedValue(new Error('no backend'))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Include the review of the recent sessions' }))
    await waitFor(() => expect(api.backupPlan).toHaveBeenCalledTimes(2))
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
