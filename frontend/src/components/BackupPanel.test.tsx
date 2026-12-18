import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18n from '../i18n'

const api = vi.hoisted(() => ({
  readBackup: vi.fn(), restoreBackup: vi.fn(), backupUrl: (withSessions: boolean) => `/api/backup?sessions=${withSessions}`,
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
  settings: { new: 2, same: 1, different: 3, ignored: 1 },
  sessions: [{ folder: '2026-12-01_090000', session_name: 'Foxes', exists: true }, { folder: '2026-12-02_090000', session_name: '', exists: false }],
}
const restored = { settings: { added: 2, replaced: 0, kept: 4, ignored: 1 }, sessions: { added: 1, replaced: 0, kept: 1, failed: [] } }

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  api.readBackup.mockResolvedValue(contents)
  api.restoreBackup.mockResolvedValue(restored)
})

function renderPanel(disabled = false, onRestored = vi.fn().mockResolvedValue(undefined)) {
  render(<BackupPanel disabled={disabled} onRestored={onRestored} />)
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
    expect(screen.getByText(/1 that cannot be used are ignored/)).toBeInTheDocument()
    expect(screen.getByText(/Sessions \(2\)/)).toBeInTheDocument()
    expect(screen.getByText(/Foxes/).closest('li')).toHaveTextContent('already here')
    expect(screen.getByText('2026-12-02_090000').closest('li')).toHaveTextContent('not here')
    expect(api.restoreBackup).not.toHaveBeenCalled()
  })

  it('adds what is missing without asking, and tells the settings page to reload', async () => {
    const onRestored = renderPanel()
    await choose()
    await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
    await waitFor(() => expect(api.restoreBackup).toHaveBeenCalledWith('/a.zip', false))
    expect(await screen.findByText('Restored')).toBeInTheDocument()
    expect(screen.getByText('Settings: 2 added, 0 replaced, 4 left as they were')).toBeInTheDocument()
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
    expect(await screen.findByRole('alert')).toHaveTextContent(/Save or discard them first/)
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

  it('forgets the file when the user goes back to making a backup', async () => {
    renderPanel()
    await choose()
    await screen.findByText(/Made on/)
    await userEvent.click(screen.getByRole('radio', { name: /Make a backup/ }))
    await userEvent.click(screen.getByRole('radio', { name: /Restore a backup/ }))
    expect(screen.queryByText(/Made on/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Restore' })).toBeNull()
  })
})
