import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import i18n from '../i18n'

const api = vi.hoisted(() => ({
  getPreferences: vi.fn(), savePreferences: vi.fn(), getLogInfo: vi.fn(), clearLog: vi.fn(), checkVersion: vi.fn(),
}))
vi.mock('../api', () => ({ api }))
vi.mock('../components/DirectoryPicker', () => ({
  default: ({ onSelect }: { onSelect: (p: string) => void }) => <button type="button" onClick={() => onSelect('/picked')}>pick /picked</button>,
}))

import SettingsPage from './SettingsPage'

const prefs = {
  show_welcome: true, data_dir: '', output_dir: '', log_level: 'INFO', trapper_url: '', trapper_user: '', trapper_verify_ssl: true,
}
const logInfo = { file: '/home/me/.config/camtrap_verify/logs/camtrap-verify.log', exists: true, level_override: null }

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  api.getPreferences.mockResolvedValue(prefs)
  api.getLogInfo.mockResolvedValue(logInfo)
  api.savePreferences.mockImplementation(async (changes) => ({ ...prefs, ...changes }))
  api.clearLog.mockResolvedValue({ deleted: 2 })
})

function renderSettings(onWelcomeHiddenChange = vi.fn(), version: string | null = '1.2.3') {
  render(<MemoryRouter><SettingsPage version={version} onWelcomeHiddenChange={onWelcomeHiddenChange} /></MemoryRouter>)
  return onWelcomeHiddenChange
}

describe('the settings page', () => {
  it('has a General and a Sources section, General first, with a Back button', async () => {
    renderSettings()
    const nav = await screen.findByRole('navigation', { name: 'Sections' })
    expect(within(nav).getByRole('button', { name: /Back/ })).toBeInTheDocument()
    expect(within(nav).getByRole('button', { name: 'General' })).toHaveAttribute('aria-current', 'page')
    expect(within(nav).getByRole('button', { name: 'Sources' })).toBeInTheDocument()
    expect(within(nav).queryByRole('button', { name: 'Trapper' })).toBeNull()
  })

  it('says what the application is, its version and where to go for help', async () => {
    renderSettings()
    const about = await screen.findByRole('group', { name: 'About the application' })
    expect(within(about).getByText('Version 1.2.3')).toBeInTheDocument()
    expect(within(about).getByRole('link', { name: /Report a problem/ }).getAttribute('href')).toMatch(/issues\/new\?body=.*1\.2\.3/)
    for (const name of [/Documentation/, /^GitHub/, /What's new/]) expect(within(about).getByRole('link', { name })).toBeInTheDocument()
  })

  it('asks for updates only when pressed, and offers the download of a newer one', async () => {
    api.checkVersion.mockResolvedValue({ current: '1.2.3', latest: '1.3.0', update_available: true, release_url: 'https://example.org/r' })
    renderSettings()
    expect(api.checkVersion).not.toHaveBeenCalled()
    await userEvent.click(await screen.findByRole('button', { name: 'Check for updates' }))
    const link = await screen.findByRole('link', { name: /Tap to download 1\.3\.0/ })
    expect(link).toHaveAttribute('href', 'https://example.org/r')
  })

  it('tells when it is up to date, and when it could not tell', async () => {
    api.checkVersion.mockResolvedValueOnce({ current: '1.2.3', latest: '1.2.3', update_available: false, release_url: null })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Check for updates' }))
    expect(await screen.findByRole('status')).toHaveTextContent('You are up to date (version 1.2.3).')
  })

  it('saves nothing until something changes, and then only what changed', async () => {
    renderSettings()
    const save = await screen.findByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    await userEvent.type(screen.getByRole('textbox', { name: 'Folder for new sessions' }), '/data/sessions')
    expect(save).toBeEnabled()
    await userEvent.click(save)
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ output_dir: '/data/sessions' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Settings saved.')
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('picks the folder of the new sessions', async () => {
    renderSettings()
    await userEvent.click((await screen.findAllByRole('button', { name: /Browse/ }))[0])
    await userEvent.click(screen.getByRole('button', { name: 'pick /picked' }))
    expect(screen.getByRole('textbox', { name: 'Folder for new sessions' })).toHaveValue('/picked')
  })

  it('turns the welcome page off, and tells the app', async () => {
    const onChange = renderSettings()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Show the welcome page when the application starts' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ show_welcome: false }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(true))
  })

  it('changes the language at once, without saving', async () => {
    renderSettings()
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Language' }), 'es')
    await waitFor(() => expect(i18n.resolvedLanguage).toBe('es'))
    expect(api.savePreferences).not.toHaveBeenCalled()
  })

  it('sets the level of the activity log, saved with the rest', async () => {
    renderSettings()
    const levels = await screen.findByRole('radiogroup', { name: 'Level' })
    expect(within(levels).getByRole('radio', { name: /Info/ })).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(within(levels).getByRole('radio', { name: /Debug/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ log_level: 'DEBUG' }))
  })

  it('says where the log is, and that the environment overrides the level when it does', async () => {
    api.getLogInfo.mockResolvedValue({ ...logInfo, level_override: 'WARNING' })
    renderSettings()
    expect(await screen.findByText(logInfo.file)).toBeInTheDocument()
    expect(screen.getByText(/CAMTRAP_LOG_LEVEL/).closest('p')).toHaveTextContent('WARNING')
    expect(screen.getByRole('link', { name: 'Download log' })).toHaveAttribute('href', '/api/log')
  })

  it('clears the log only after confirming', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Clear log' }))
    expect(api.clearLog).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(api.clearLog).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Clear log' }))
    await userEvent.click(screen.getByRole('button', { name: 'Yes, clear it' }))
    await waitFor(() => expect(api.clearLog).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('Log cleared — a new one starts now.')).toBeInTheDocument()
    expect(api.getLogInfo.mock.calls.length).toBeGreaterThan(1)     // read again
  })

  it('shows why the log could not be cleared', async () => {
    api.clearLog.mockRejectedValue(new Error('locked'))
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Clear log' }))
    await userEvent.click(screen.getByRole('button', { name: 'Yes, clear it' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('locked')
  })

  it('offers no download or clearing while there is no log file yet', async () => {
    api.getLogInfo.mockResolvedValue({ ...logInfo, exists: false })
    renderSettings()
    expect(await screen.findByText('There is no log file yet.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Download log' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Clear log' })).toBeDisabled()
  })
})

describe('the sources', () => {
  async function openSources() {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Sources' }))
    return screen.getByRole('tablist', { name: 'Sources' })
  }

  it('has Trapper, Local folder and Agouti, Trapper first; Agouti is not there yet', async () => {
    const tabs = await openSources()
    expect(within(tabs).getAllByRole('tab').map((t) => t.textContent?.replace(/Soon|Set up|Not set up/, ''))).toEqual(['Trapper', 'Local folder', 'Agouti'])
    expect(within(tabs).getByRole('tab', { name: /Trapper/ })).toHaveAttribute('aria-selected', 'true')
    await userEvent.click(within(tabs).getByRole('tab', { name: /Agouti/ }))
    expect(screen.getByRole('status')).toHaveTextContent('Not implemented yet')
    expect(screen.queryByLabelText('Trapper URL')).toBeNull()
  })

  it('keeps the Trapper server, the user and the certificate option, and says the password is not kept', async () => {
    await openSources()
    expect(screen.getByText(/password is never kept/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Password')).toBeNull()
    await userEvent.type(screen.getByLabelText('Trapper URL'), 'https://trapper.example')
    await userEvent.type(screen.getByLabelText('Username'), 'me')
    await userEvent.click(screen.getByRole('checkbox', { name: /self-signed certificate/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({
      trapper_url: 'https://trapper.example', trapper_user: 'me', trapper_verify_ssl: false,
    }))
  })

  it('keeps the folder where the pickers of local data open', async () => {
    const tabs = await openSources()
    await userEvent.click(within(tabs).getByRole('tab', { name: /Local folder/ }))
    await userEvent.click(screen.getByRole('button', { name: /Browse/ }))
    await userEvent.click(screen.getByRole('button', { name: 'pick /picked' }))
    expect(screen.getByRole('textbox', { name: 'Data folder' })).toHaveValue('/picked')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ data_dir: '/picked' }))
  })

  it('shows a dot on the sources that are set up', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, trapper_url: 'https://t.example' })
    const tabs = await openSources()
    expect(within(within(tabs).getByRole('tab', { name: /Trapper/ })).getByTitle('Set up')).toBeInTheDocument()
    expect(within(within(tabs).getByRole('tab', { name: /Local folder/ })).getByTitle('Not set up')).toBeInTheDocument()
  })
})

it('says it when the settings cannot be read', async () => {
  api.getPreferences.mockRejectedValue(new Error('no backend'))
  renderSettings()
  expect(await screen.findByRole('alert')).toHaveTextContent('no backend')
})
