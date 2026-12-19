import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import i18n from '../i18n'

const api = vi.hoisted(() => ({
  getPreferences: vi.fn(), savePreferences: vi.fn(), configs: vi.fn(), addConfig: vi.fn(), activateConfig: vi.fn(), getLogInfo: vi.fn(), clearLog: vi.fn(), checkVersion: vi.fn(),
  readBackup: vi.fn(), restoreBackup: vi.fn(), backupUrl: (withSessions: boolean) => `/api/backup?sessions=${withSessions}`,
}))
vi.mock('../api', () => ({ api }))
vi.mock('../components/DirectoryPicker', () => ({
  default: ({ onSelect, title, initialPath }: { onSelect: (p: string) => void; title?: string; initialPath?: string }) => (
    <button type="button" data-title={title} data-initial={initialPath ?? ''} onClick={() => onSelect('/picked')}>pick /picked</button>
  ),
}))

import SettingsPage from './SettingsPage'

const prefs = {
  show_welcome: true, expert: true, data_dir: '', output_dir: '', log_level: 'INFO', trapper_url: '', trapper_user: '', trapper_verify_ssl: true,
  occasion_days: 5, occasion_hours: 0, gap_seconds: 60, min_score: 0.5, review_order: 'score', include_burst_context: false,
  review_idle_seconds: 120, classified_by: 'expert_review', extended_confirmation: false, record_rejection_species: false,
}
const configs = [
  { id: 'default', name: 'default', path: '/app/preferences.json', active: true },
  { id: 'lab', name: 'lab', path: '/app/configs/lab.json', active: false },
]
const logInfo = { file: '/home/me/.config/camtrap_verify/logs/camtrap-verify.log', exists: true, level_override: null }

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  api.getPreferences.mockResolvedValue(prefs)
  api.getLogInfo.mockResolvedValue(logInfo)
  api.savePreferences.mockImplementation(async (changes) => ({ ...prefs, ...changes }))
  api.clearLog.mockResolvedValue({ deleted: 2 })
  api.configs.mockResolvedValue(configs)
})

function renderSettings(onWelcomeHiddenChange = vi.fn(), version: string | null = '1.2.3') {
  render(<MemoryRouter><SettingsPage version={version} onWelcomeHiddenChange={onWelcomeHiddenChange} /></MemoryRouter>)
  return onWelcomeHiddenChange
}

describe('the settings page', () => {
  it('has a General and a Sources section, General first, with a Back button', async () => {
    renderSettings()
    const nav = await screen.findByRole('navigation', { name: 'Sections' })
    expect(within(nav).getByRole('button', { name: 'Back' })).toBeInTheDocument()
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

  it('tells when it is up to date', async () => {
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

  it('has no language setting: the header has the language button', async () => {
    renderSettings()
    await screen.findByRole('group', { name: 'About the application' })
    expect(screen.queryByRole('combobox', { name: 'Language' })).toBeNull()
  })

  it('chooses Normal or Expert, saved with the rest', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, expert: false })
    renderSettings()
    const mode = await screen.findByRole('radiogroup', { name: 'Mode' })
    expect(within(mode).getByRole('radio', { name: /Normal/ })).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(within(mode).getByRole('radio', { name: /Expert/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ expert: true }))
  })

  it('shows the activity log only in Expert mode, once the mode is saved', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, expert: false })
    renderSettings()
    await screen.findByRole('radiogroup', { name: 'Mode' })
    expect(screen.queryByRole('group', { name: 'Activity log' }) ?? screen.queryByRole('region', { name: 'Activity log' })).toBeNull()
    await userEvent.click(screen.getByRole('radio', { name: /Expert/ }))
    expect(screen.queryByRole('region', { name: 'Activity log' })).toBeNull()      // it applies once saved
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('region', { name: 'Activity log' })).toBeInTheDocument()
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
    expect(within(tabs).getAllByRole('tab').map((t) => t.textContent?.replace(/Soon|Set up|Not set up/, '').trim())).toEqual(['Trapper', 'Local folder', 'Agouti'])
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

describe('what the reviews of round 1 found', () => {
  it('opens the pickers where the folder already is, and each with its own title', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, output_dir: '/data/sessions', data_dir: '/data/camera' })
    renderSettings()
    await userEvent.click((await screen.findAllByRole('button', { name: /Browse/ }))[0])
    let picker = screen.getByRole('button', { name: 'pick /picked' })
    expect(picker).toHaveAttribute('data-initial', '/data/sessions')
    expect(picker).toHaveAttribute('data-title', 'Select output directory')
    await userEvent.click(picker)
    await userEvent.click(screen.getByRole('button', { name: 'Sources' }))
    await userEvent.click(screen.getByRole('tab', { name: /Local folder/ }))
    await userEvent.click(screen.getByRole('button', { name: /Browse/ }))
    picker = screen.getByRole('button', { name: 'pick /picked' })
    expect(picker).toHaveAttribute('data-initial', '/data/camera')
    expect(picker).toHaveAttribute('data-title', 'Select the data folder')
  })

  it('edits nothing and switches no section while a save is in flight', async () => {
    let finish: (v: unknown) => void = () => {}
    api.savePreferences.mockImplementation(() => new Promise((resolve) => { finish = resolve }))
    renderSettings()
    await userEvent.type(await screen.findByRole('textbox', { name: 'Folder for new sessions' }), '/x')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('button', { name: 'Saving…' })).toBeDisabled()
    expect(screen.getByRole('textbox', { name: 'Folder for new sessions' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Config' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Sources' })).toBeDisabled()
    finish({ ...prefs, output_dir: '/x' })
    await waitFor(() => expect(screen.getByRole('textbox', { name: 'Folder for new sessions' })).toBeEnabled())
    expect(screen.getByRole('button', { name: 'Config' })).toBeEnabled()
  })

  it('has the headings in order: the section is the one h1', async () => {
    renderSettings()
    expect(await screen.findByRole('heading', { level: 1, name: 'General' })).toBeInTheDocument()
    expect(screen.queryAllByRole('heading', { level: 4 })).toHaveLength(0)
    expect(screen.getAllByRole('heading', { level: 2 }).length).toBeGreaterThan(2)
  })

  it('moves among the tabs of the sources with the arrows, and links each tab to its panel', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Sources' }))
    const trapper = screen.getByRole('tab', { name: /Trapper/ })
    expect(trapper).toHaveAttribute('tabindex', '0')
    expect(screen.getByRole('tab', { name: /Local folder/ })).toHaveAttribute('tabindex', '-1')
    expect(screen.getByRole('tabpanel')).toHaveAttribute('aria-labelledby', trapper.id)
    expect(trapper).toHaveAttribute('aria-controls', screen.getByRole('tabpanel').id)
    trapper.focus()
    await userEvent.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: /Local folder/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: /Local folder/ })).toHaveFocus()
    await userEvent.keyboard('{End}')
    expect(screen.getByRole('tab', { name: /Agouti/ })).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{ArrowRight}')                                   // round to the first
    expect(screen.getByRole('tab', { name: /Trapper/ })).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{ArrowLeft}')
    expect(screen.getByRole('tab', { name: /Agouti/ })).toHaveAttribute('aria-selected', 'true')
  })

  it('says to assistive technology whether a source is set up, not only with a dot', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, trapper_url: 'https://t.example' })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Sources' }))
    expect(screen.getByRole('tab', { name: 'Trapper Set up' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Local folder Not set up' })).toBeInTheDocument()
  })

  it('marks the length of the occasion out of its limits, in days and in hours', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Defaults' }))
    const length = screen.getByRole('spinbutton', { name: /Duration of each sampling occasion/ })
    await userEvent.clear(length)
    await userEvent.type(length, '400')
    expect(await screen.findByText('A whole number between 1 and 365.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    await userEvent.clear(length)
    await userEvent.type(length, '7')
    expect(screen.queryByText('A whole number between 1 and 365.')).toBeNull()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: /Unit|unit/ }), 'hours')
    await userEvent.clear(length)
    await userEvent.type(length, '900')
    expect(await screen.findByText('A whole number between 1 and 720.')).toBeInTheDocument()
  })

  it('does not let Classified by pass the 120 characters the server accepts', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Defaults' }))
    expect(screen.getByRole('textbox', { name: 'Classified by' })).toHaveAttribute('maxlength', '120')
  })

  it('closes the dialog of a new config with Escape', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Config' }))
    await userEvent.click(await screen.findByRole('button', { name: /New config/ }))
    expect(screen.getByRole('dialog', { name: 'New config' })).toBeInTheDocument()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})

describe('what the reviews of round 2 found', () => {
  it('does not let a fraction be saved where the server wants a whole number', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Defaults' }))
    const gap = screen.getByRole('spinbutton', { name: /Gap between detection events/ })
    await userEvent.clear(gap)
    await userEvent.type(gap, '1.5')
    expect(await screen.findByText('A whole number between 1 and 86400.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    await userEvent.clear(gap)
    await userEvent.type(gap, '2')
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })

  it('takes the "saved" off when the length of the occasion changes after a save', async () => {
    api.savePreferences.mockResolvedValue({ ...prefs, gap_seconds: 30 })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Defaults' }))
    const gap = screen.getByRole('spinbutton', { name: /Gap between detection events/ })
    await userEvent.clear(gap)
    await userEvent.type(gap, '30')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Settings saved.')).toBeInTheDocument()
    const length = screen.getByRole('spinbutton', { name: /Duration of each sampling occasion/ })
    await userEvent.clear(length)
    await userEvent.type(length, '7')
    expect(screen.queryByText('Settings saved.')).toBeNull()
  })

  it('puts the focus on the answer of a save, so the keyboard does not lose its place', async () => {
    api.savePreferences.mockResolvedValue({ ...prefs, gap_seconds: 30 })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Defaults' }))
    const gap = screen.getByRole('spinbutton', { name: /Gap between detection events/ })
    await userEvent.clear(gap)
    await userEvent.type(gap, '30')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Settings saved.')).toHaveFocus()
  })

  it('keeps the focus in the dialog of a new config, and gives it back to its button when it closes', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Config' }))
    const opener = await screen.findByRole('button', { name: /New config/ })
    await userEvent.click(opener)
    const name = screen.getByRole('textbox', { name: 'Name' })
    const cancel = screen.getByRole('button', { name: 'Cancel' })
    const create = screen.getByRole('button', { name: 'Create' })
    expect(name).toHaveFocus()
    await userEvent.type(name, 'lab')
    create.focus()
    await userEvent.tab()
    expect(name).toHaveFocus()                        // after the last control, the first
    await userEvent.tab({ shift: true })
    expect(create).toHaveFocus()                      // and the other way
    cancel.focus()
    await userEvent.keyboard('{Enter}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(opener).toHaveFocus()
  })

  it('edits nothing while another config is being loaded, and starts no second switch on top of the first', async () => {
    let answer: (v: unknown) => void = () => {}
    api.configs.mockResolvedValue(configs)
    api.activateConfig.mockImplementation(() => new Promise((resolve) => { answer = resolve }))
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Config' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Use this one: lab' }))
    expect(screen.getByRole('button', { name: 'General' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Use this one: lab' })).toBeDisabled()
    answer([{ ...configs[0], active: false }, { ...configs[1], active: true }])
    await waitFor(() => expect(screen.getByRole('button', { name: 'General' })).toBeEnabled())
    expect(api.activateConfig).toHaveBeenCalledTimes(1)
  })
})

describe('what CodeRabbit found on the pull request (#160)', () => {
  it('says it could not tell, and offers to retry, when the server found no release to compare', async () => {
    api.checkVersion.mockResolvedValueOnce({ current: '1.2.3', latest: null, update_available: false, release_url: null })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Check for updates' }))
    expect(await screen.findByText(/Could not check for updates/)).toBeInTheDocument()
    expect(screen.queryByText(/up to date/)).toBeNull()
  })

  it('says it could not tell when the server says why it could not look at the releases (#185)', async () => {
    api.checkVersion.mockResolvedValueOnce({ current: '1.2.3', latest: null, update_available: false, release_url: null, error: 'Could not check for updates: offline' })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Check for updates' }))
    expect(await screen.findByText(/Could not check for updates/)).toBeInTheDocument()
    expect(screen.queryByText(/up to date/)).toBeNull()
  })

  it('does not call a development build out of date or broken for having no release to compare', async () => {
    api.checkVersion.mockResolvedValueOnce({ current: 'dev', latest: null, update_available: false, release_url: null })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Check for updates' }))
    expect(screen.queryByText(/Could not check for updates/)).toBeNull()
  })

  it('creates a config once, however many times Enter and the button are pressed', async () => {
    let answer: (v: unknown) => void = () => {}
    api.configs.mockResolvedValue(configs)
    api.addConfig.mockImplementation(() => new Promise((resolve) => { answer = resolve }))
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Config' }))
    await userEvent.click(await screen.findByRole('button', { name: /New config/ }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Name' }), 'field{Enter}{Enter}')
    await userEvent.click(screen.getByRole('button', { name: 'Create' }))
    answer([...configs, { id: 'field', name: 'field', path: '/app/configs/field.json', active: false }])
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(api.addConfig).toHaveBeenCalledTimes(1)
  })

  it('leaves nothing to save when the settings of the config switched to cannot be read', async () => {
    api.configs.mockResolvedValue(configs)
    api.activateConfig.mockResolvedValue([{ ...configs[0], active: false }, { ...configs[1], active: true }])
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Config' }))
    api.getPreferences.mockRejectedValue(new Error('Cannot read the settings.'))
    await userEvent.click(await screen.findByRole('button', { name: 'Use this one: lab' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot read the settings.')
    await userEvent.click(screen.getByRole('button', { name: 'General' }))
    expect(screen.queryByRole('textbox', { name: 'Folder for new sessions' })).toBeNull()      // the old form is gone
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  })
})

describe('what the third round found', () => {
  it('moves the choice of a group of cards with the arrows, and has one stop of the Tab in the group', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Defaults' }))
    const group = screen.getByRole('radiogroup', { name: /Order of the detection events/ })
    const [byScore, byTime] = within(group).getAllByRole('radio')
    expect(byScore).toHaveAttribute('tabindex', '0')
    expect(byTime).toHaveAttribute('tabindex', '-1')
    byScore.focus()
    await userEvent.keyboard('{ArrowRight}')
    expect(byTime).toHaveAttribute('aria-checked', 'true')
    expect(byTime).toHaveFocus()
    await userEvent.keyboard('{ArrowRight}')                       // round to the first
    expect(byScore).toHaveAttribute('aria-checked', 'true')
    await userEvent.keyboard('{ArrowLeft}')
    expect(byTime).toHaveAttribute('aria-checked', 'true')
  })

  it('says it could not tell for a pre-release too, when there is no release to compare', async () => {
    api.checkVersion.mockResolvedValueOnce({ current: '1.3.0-rc1', latest: null, update_available: false, release_url: null })
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Check for updates' }))
    expect(await screen.findByText(/Could not check for updates/)).toBeInTheDocument()
  })
})

describe('the defaults', () => {
  async function openDefaults() {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Defaults' }))
  }

  it('groups the parameters in Sampling, Review and Confirmation, and is there in Normal mode too', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, expert: false })
    await openDefaults()
    const sampling = screen.getByRole('region', { name: 'Sampling' })
    expect(within(sampling).getByRole('spinbutton', { name: 'Gap between detection events (seconds)' })).toHaveValue(60)
    expect(within(sampling).getByRole('spinbutton', { name: /Duration of each sampling occasion/ })).toHaveValue(5)
    const review = screen.getByRole('region', { name: 'Review' })
    expect(within(review).getByRole('spinbutton', { name: 'Minimum detection confidence' })).toHaveValue(0.5)
    expect(within(review).getByRole('radiogroup', { name: 'Order of the detection events' })).toBeInTheDocument()
    expect(within(review).getByRole('checkbox', { name: 'Show all event frames' })).not.toBeChecked()
    expect(within(review).getByRole('spinbutton', { name: /Idle threshold/ })).toHaveValue(120)
    const confirmation = screen.getByRole('region', { name: 'Confirmation' })
    expect(within(confirmation).getByRole('textbox', { name: 'Classified by' })).toHaveValue('expert_review')
    expect(within(confirmation).getByRole('checkbox', { name: 'Extended confirmation' })).not.toBeChecked()
    expect(within(confirmation).getByRole('checkbox', { name: /Record the actual species/ })).not.toBeChecked()
  })

  it('saves only what changed', async () => {
    await openDefaults()
    const gap = screen.getByRole('spinbutton', { name: 'Gap between detection events (seconds)' })
    await userEvent.clear(gap)
    await userEvent.type(gap, '30')
    await userEvent.click(screen.getByRole('radio', { name: /By time/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Extended confirmation' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ gap_seconds: 30, review_order: 'time', extended_confirmation: true }))
  })

  it('counts the length of the occasion in hours when the unit is hours', async () => {
    await openDefaults()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: /Unit|unit/ }), 'hours')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ occasion_hours: 1 }))
  })

  it('marks a number out of its limits and cannot be saved until it is fixed', async () => {
    await openDefaults()
    const score = screen.getByRole('spinbutton', { name: 'Minimum detection confidence' })
    await userEvent.clear(score)
    await userEvent.type(score, '3')
    expect(score).toHaveAttribute('aria-invalid', 'true')
    expect(await screen.findByText('Between 0 and 1.')).toBeInTheDocument()
    expect(screen.getByText('Fix the values marked in red first.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    await userEvent.clear(score)
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()          // an empty box is no number
    await userEvent.type(score, '0.8')
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })

  it('cannot be saved with nothing in Classified by', async () => {
    await openDefaults()
    await userEvent.clear(screen.getByRole('textbox', { name: 'Classified by' }))
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  })
})

describe('the configs', () => {
  async function openConfig(onChange = vi.fn()) {
    renderSettings(onChange)
    await userEvent.click(await screen.findByRole('button', { name: 'Config' }))
    return onChange
  }

  it('is a section of Expert mode only', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, expert: false })
    renderSettings()
    const nav = await screen.findByRole('navigation', { name: 'Sections' })
    expect(within(nav).queryByRole('button', { name: 'Config' })).toBeNull()
  })

  it('lists the configs with the one in use flagged, where each file is, and a download', async () => {
    await openConfig()
    expect(await screen.findByText('In use')).toBeInTheDocument()
    expect(screen.getByText('/app/configs/lab.json')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download lab' })).toHaveAttribute('href', '/api/preferences/configs/lab/download')
    expect(screen.queryByRole('button', { name: 'Use default' })).toBeNull()         // it is the one in use
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()                // nothing to save here
  })

  it('makes a new config from a name, and keeps the dialog open with the reason when it is refused', async () => {
    api.addConfig.mockRejectedValueOnce(new Error('There is already a config called lab.'))
    await openConfig()
    await userEvent.click(await screen.findByRole('button', { name: /New config/ }))
    const dialog = screen.getByRole('dialog', { name: 'New config' })
    expect(within(dialog).getByRole('button', { name: 'Create' })).toBeDisabled()
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'lab')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('already a config called lab')
    api.addConfig.mockResolvedValueOnce([...configs, { id: 'field', name: 'field', path: '/app/configs/field.json', active: false }])
    await userEvent.clear(within(dialog).getByRole('textbox', { name: 'Name' }))
    await userEvent.type(within(dialog).getByRole('textbox', { name: 'Name' }), 'field')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(api.addConfig).toHaveBeenLastCalledWith('field')
    expect(screen.getByText('field')).toBeInTheDocument()
  })

  it('switches config: the settings are read again, and the app is told about the welcome page', async () => {
    api.activateConfig.mockResolvedValue([{ ...configs[0], active: false }, { ...configs[1], active: true }])
    const onChange = await openConfig()
    api.getPreferences.mockResolvedValue({ ...prefs, show_welcome: false })
    await userEvent.click(await screen.findByRole('button', { name: 'Use this one: lab' }))
    await waitFor(() => expect(api.activateConfig).toHaveBeenCalledWith('lab'))
    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith(true))
    expect(api.getPreferences).toHaveBeenCalledTimes(2)
  })

  it('goes back to General when the config switched to is in Normal mode, which has no Config section', async () => {
    api.activateConfig.mockResolvedValue([{ ...configs[0], active: false }, { ...configs[1], active: true }])
    await openConfig()
    api.getPreferences.mockResolvedValue({ ...prefs, expert: false })
    await userEvent.click(await screen.findByRole('button', { name: 'Use this one: lab' }))
    expect(await screen.findByRole('radiogroup', { name: 'Mode' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Config' })).toBeNull()
  })

  it('says why it could not switch', async () => {
    api.activateConfig.mockRejectedValue(new Error('There is no config lab.'))
    await openConfig()
    await userEvent.click(await screen.findByRole('button', { name: 'Use this one: lab' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('There is no config lab.')
  })
})

it('says it when the settings cannot be read', async () => {
  api.getPreferences.mockRejectedValue(new Error('no backend'))
  renderSettings()
  expect(await screen.findByRole('alert')).toHaveTextContent('no backend')
})

describe('the backup', () => {
  it('has a Backup section in Normal mode too, with no Save bar of its own', async () => {
    api.getPreferences.mockResolvedValue({ ...prefs, expert: false })
    renderSettings()
    const nav = await screen.findByRole('navigation', { name: 'Sections' })
    expect(within(nav).queryByRole('button', { name: 'Config' })).toBeNull()
    await userEvent.click(within(nav).getByRole('button', { name: 'Backup' }))
    expect(await screen.findByRole('heading', { name: 'Backup' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download backup' })).toHaveAttribute('href', '/api/backup?sessions=false')
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  })

  it('does not restore a backup over changes that are not saved, and reloads the settings after one is restored', async () => {
    api.readBackup.mockResolvedValue({ manifest: { app: 'camtrap-verify', app_version: '1.0', created_at: '2026-12-18T10:00:00', version: 1 },
                                       settings: { new: 1, same: 0, different: 0, ignored: 0, items: [{ key: 'trapper_user', value: 'me', state: 'new' }] }, sessions: [] })
    api.restoreBackup.mockResolvedValue({ settings: { added: 1, replaced: 0, kept: 0, ignored: 0 }, sessions: { added: 0, replaced: 0, kept: 0, failed: [] } })
    renderSettings()
    const nav = await screen.findByRole('navigation', { name: 'Sections' })
    const trapperUser = async () => {
      await userEvent.click(within(nav).getByRole('button', { name: 'Sources' }))
      return screen.findByLabelText('Username')
    }
    await userEvent.type(await trapperUser(), 'me')                                      // a change that is not saved
    await userEvent.click(within(nav).getByRole('button', { name: 'Backup' }))
    await userEvent.click(screen.getByRole('radio', { name: /Restore a backup/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Choose the backup…' }))
    await userEvent.click(screen.getByRole('button', { name: 'pick /picked' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/not saved/)
    expect(screen.getByRole('button', { name: 'Restore' })).toBeDisabled()
    await userEvent.click(within(nav).getByRole('button', { name: 'Sources' }))          // saved: the page has nothing pending
    await userEvent.click(await screen.findByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalled())
    await userEvent.click(within(nav).getByRole('button', { name: 'Backup' }))
    await userEvent.click(screen.getByRole('radio', { name: /Restore a backup/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Choose the backup…' }))
    await userEvent.click(screen.getByRole('button', { name: 'pick /picked' }))
    const before = api.getPreferences.mock.calls.length
    await userEvent.click(await screen.findByRole('button', { name: 'Restore' }))
    await waitFor(() => expect(api.restoreBackup).toHaveBeenCalledWith('/picked', false))
    await waitFor(() => expect(api.getPreferences.mock.calls.length).toBeGreaterThan(before))
  })

  it('offers no restore while the settings could not be read, because it could not tell what a restore would drop', async () => {
    api.getPreferences.mockRejectedValue(new Error('no backend'))
    renderSettings()
    const nav = await screen.findByRole('navigation', { name: 'Sections' })
    await userEvent.click(within(nav).getByRole('button', { name: 'Backup' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('no backend')
    expect(screen.queryByRole('radio', { name: /Restore a backup/ })).toBeNull()
  })
})
