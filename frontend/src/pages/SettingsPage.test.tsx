import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import i18n from '../i18n'

const api = vi.hoisted(() => ({ getPreferences: vi.fn(), savePreferences: vi.fn(), browse: vi.fn() }))
vi.mock('../api', () => ({ api }))
vi.mock('../components/DirectoryPicker', () => ({
  default: ({ onSelect }: { onSelect: (p: string) => void }) => <button type="button" onClick={() => onSelect('/picked')}>pick /picked</button>,
}))

import SettingsPage from './SettingsPage'

const prefs = { show_welcome: true, output_dir: '', trapper_url: '', trapper_user: '', trapper_verify_ssl: true }

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  api.getPreferences.mockResolvedValue(prefs)
  api.savePreferences.mockImplementation(async (changes) => ({ ...prefs, ...changes }))
})

function renderSettings(onWelcomeHiddenChange = vi.fn()) {
  render(<MemoryRouter><SettingsPage onWelcomeHiddenChange={onWelcomeHiddenChange} /></MemoryRouter>)
  return onWelcomeHiddenChange
}

describe('the settings page', () => {
  it('has a General and a Trapper section, General first', async () => {
    renderSettings()
    const nav = await screen.findByRole('navigation', { name: 'Sections' })
    expect(within(nav).getAllByRole('button').map((b) => b.textContent)).toEqual(['General', 'Trapper'])
    expect(within(nav).getByRole('button', { name: 'General' })).toHaveAttribute('aria-current', 'page')
  })

  it('saves nothing until something changes, and then only what changed', async () => {
    renderSettings()
    const save = await screen.findByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Folder for new sessions'), '/data/sessions')
    expect(save).toBeEnabled()
    await userEvent.click(save)
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ output_dir: '/data/sessions' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Settings saved.')
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('picks the folder of the new sessions', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: /Browse/ }))
    await userEvent.click(screen.getByRole('button', { name: 'pick /picked' }))
    expect(screen.getByLabelText('Folder for new sessions')).toHaveValue('/picked')
  })

  it('turns the welcome page off, and tells the app', async () => {
    const onChange = renderSettings()
    const toggle = await screen.findByRole('switch', { name: /Show the welcome page/ })
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(toggle)
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({ show_welcome: false }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(true))
  })

  it('changes the language at once, without saving', async () => {
    renderSettings()
    await userEvent.selectOptions(await screen.findByLabelText('Language'), 'es')
    await waitFor(() => expect(i18n.resolvedLanguage).toBe('es'))
    expect(api.savePreferences).not.toHaveBeenCalled()
  })

  it('keeps the Trapper server, the user and the certificate option, and says the password is not kept', async () => {
    renderSettings()
    await userEvent.click(await screen.findByRole('button', { name: 'Trapper' }))
    expect(screen.getByText(/password is never kept/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Password')).toBeNull()
    await userEvent.type(screen.getByLabelText('Trapper URL'), 'https://trapper.example')
    await userEvent.type(screen.getByLabelText('Username'), 'me')
    await userEvent.click(screen.getByRole('switch', { name: /self-signed certificate/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(api.savePreferences).toHaveBeenCalledWith({
      trapper_url: 'https://trapper.example', trapper_user: 'me', trapper_verify_ssl: false,
    }))
  })

  it('discards the changes', async () => {
    renderSettings()
    await userEvent.type(await screen.findByLabelText('Folder for new sessions'), '/x')
    await userEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(screen.getByLabelText('Folder for new sessions')).toHaveValue('')
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('shows why a save failed and keeps the form', async () => {
    api.savePreferences.mockRejectedValue(new Error('disk full'))
    renderSettings()
    await userEvent.type(await screen.findByLabelText('Folder for new sessions'), '/x')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('disk full')
    expect(screen.getByLabelText('Folder for new sessions')).toHaveValue('/x')
  })

  it('says it when the settings cannot be read', async () => {
    api.getPreferences.mockRejectedValue(new Error('no backend'))
    renderSettings()
    expect(await screen.findByRole('alert')).toHaveTextContent('no backend')
  })
})
